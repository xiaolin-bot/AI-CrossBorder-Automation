"""
一句话生成产品视频 - 统一入口 (多模式分镜)
用法:
  python scripts/make_video.py "一分钟苹果风格手机支架商业广告" [--seconds 60] [--out video.mp4] [--shots file.json]
流程:
  1. 分镜: 支持 4 种模式 (模板/本地LLM/API/手动JSON)
  2. 批量调用 ComfyUI H3 生成 (T2V, Turbo LoRA + Sage Attention)
  3. FFmpeg 拼接所有片段

分镜模式优先级:
  --shots file.json  >  本地 LLM (OLLAMA_BASE_URL 配置)  >  外部 API (LLM_API_KEY)  >  内置模板
"""
import os, sys, json, re, time, subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "core"))

from dotenv import load_dotenv
load_dotenv(os.path.join(ROOT, ".env"))

VIDEO_DIR = os.path.join(ROOT, "data", "videos")
os.makedirs(VIDEO_DIR, exist_ok=True)


def log(m): print(f"[{time.strftime('%H:%M:%S')}] {m}", flush=True)


# ═══════════════════════════════════════════════════════
# 分镜生成 - 多模式
# ═══════════════════════════════════════════════════════

# 内置模板: 按品类匹配，无需任何 API
DEFAULT_SHOT_TEMPLATES = {
    "default": [
        {"seconds": 5, "prompt": "Cinematic close-up of the product on a clean white background, slow camera push-in, studio lighting, premium commercial feel, photorealistic, film grain"},
        {"seconds": 5, "prompt": "Medium shot of the product in a lifestyle desk scene, soft natural window light, shallow depth of field, professional product photography, warm tones"},
        {"seconds": 5, "prompt": "Macro detail shot of the product's craftsmanship, precise engineering visible, dramatic rim lighting, dark elegant background, luxury aesthetic"},
        {"seconds": 5, "prompt": "Wide shot of the product on a minimalist white desk with subtle shadow play, bright airy atmosphere, high-end minimalism, clean composition"},
        {"seconds": 5, "prompt": "Hero shot of the product at a dynamic three-quarter angle, dramatic spotlight, deep contrast, cinematic color grade, bold and premium"},
    ],
    "phone-stand": [
        {"seconds": 5, "prompt": "Extreme close-up of a sleek minimalist phone stand on a white surface, product emerging from soft focus, premium commercial intro, studio lighting"},
        {"seconds": 5, "prompt": "A modern smartphone gently slides into the magnetic phone stand, satisfying alignment, crisp detail, bright clean studio, product showcase"},
        {"seconds": 5, "prompt": "Macro shot of the hinge mechanism and precision-machined aluminum, shallow depth of field, dramatic side lighting, craftsmanship detail"},
        {"seconds": 5, "prompt": "Wide shot of the phone stand on a clean white desk in a bright modern workspace, subtle shadow, minimalist aesthetic, natural light"},
        {"seconds": 5, "prompt": "Low angle hero shot of the phone stand holding a phone, dramatic rim light, dark elegant background, premium product commercial finale"},
    ],
}

def _template_shots(requirement: str, total_seconds: int) -> list[dict]:
    """内置模板分镜（无 API 依赖）"""
    req = requirement.lower()
    template = DEFAULT_SHOT_TEMPLATES["phone-stand"] if any(
        k in req for k in ["手机", "支架", "phone", "stand", "magsafe", "磁吸"]
    ) else DEFAULT_SHOT_TEMPLATES["default"]
    # 按总时长调整数量（每段 5 秒）
    n = max(1, min(len(template), total_seconds // 5))
    shots = [dict(s) for s in template[:n]]
    # 重新分配秒数使总和接近 total_seconds
    if total_seconds > n * 5:
        shots[-1]["seconds"] += total_seconds - n * 5
    return shots


def _llm_shots_local(requirement: str, total_seconds: int) -> list[dict]:
    """本地 LLM (Ollama/llama.cpp 兼容 OpenAI 接口)"""
    import httpx
    base = os.environ.get("OLLAMA_BASE_URL", "http://127.0.0.1:11434/v1")
    model = os.environ.get("OLLAMA_MODEL", "qwen2.5:7b")
    prompt = f"""你是视频导演。将需求拆解为分镜脚本 JSON 数组。
需求: {requirement}
总时长: {total_seconds}秒 (每段5-10秒)
返回: [{{"seconds": 8, "prompt": "英文镜头描述"}}]"""
    try:
        r = httpx.post(f"{base}/chat/completions", json={
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.4, "max_tokens": 2000,
        }, timeout=120)
        if r.status_code == 200:
            content = r.json()["choices"][0]["message"]["content"]
            m = re.search(r'\[[\s\S]*\]', content)
            if m:
                shots = json.loads(m.group())
                return [s for s in shots if s.get("prompt") and s.get("seconds")]
    except Exception as e:
        log(f"  本地 LLM 不可用: {e}")
    return []


def _llm_shots_api(requirement: str, total_seconds: int) -> list[dict]:
    """外部 LLM API (OpenAI 兼容)"""
    import httpx
    key = os.environ.get("LLM_API_KEY", "")
    base = os.environ.get("LLM_BASE_URL", "https://api.deepseek.com/v1")
    model = os.environ.get("LLM_MODEL", "deepseek-chat")
    if not key:
        return []
    prompt = f"""你是视频导演。将需求拆解为分镜脚本 JSON 数组。
需求: {requirement}
总时长: {total_seconds}秒 (每段5-10秒)
返回: [{{"seconds": 8, "prompt": "英文镜头描述"}}]"""
    try:
        r = httpx.post(f"{base}/chat/completions", json={
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.4, "max_tokens": 2000,
        }, headers={"Authorization": f"Bearer {key}"}, timeout=120)
        if r.status_code == 200:
            content = r.json()["choices"][0]["message"]["content"]
            m = re.search(r'\[[\s\S]*\]', content)
            if m:
                shots = json.loads(m.group())
                return [s for s in shots if s.get("prompt") and s.get("seconds")]
    except Exception as e:
        log(f"  API LLM 不可用: {e}")
    return []


def plan_shots(requirement: str, total_seconds: int) -> list[dict]:
    """
    分镜 - 多模式自动降级:
    1. 手动 JSON 文件 (--shots)
    2. 本地 LLM (OLLAMA)
    3. 外部 API (LLM_API_KEY)
    4. 内置模板 (兜底, 永不出错)
    """
    shots = _llm_shots_local(requirement, total_seconds)
    if shots:
        log(f"  使用本地 LLM 分镜: {len(shots)} 个")
        return shots
    shots = _llm_shots_api(requirement, total_seconds)
    if shots:
        log(f"  使用 API LLM 分镜: {len(shots)} 个")
        return shots
    shots = _template_shots(requirement, total_seconds)
    log(f"  使用内置模板分镜: {len(shots)} 个 (无外部依赖)")
    return shots


# ═══════════════════════════════════════════════════════
# 视频拼接
# ═══════════════════════════════════════════════════════

def merge_videos(clips: list[str], out_path: str, transition: str = "crossfade"):
    """拼接所有片段。优先用 OpenMontage (转场), 失败回退 FFmpeg concat"""
    if len(clips) == 1:
        subprocess.run(["ffmpeg", "-y", "-i", clips[0], "-c", "copy", out_path], check=True)
        return
    # 优先 OpenMontage (crossfade 转场)
    try:
        from core.video.openmontage import stitch_videos
        log(f"  使用 OpenMontage 拼接 ({transition} 转场)")
        stitch_videos(clips, out_path, transition=transition, transition_duration=0.5)
        return
    except Exception as e:
        log(f"  OpenMontage 不可用 ({e}), 回退 FFmpeg concat")
    # 回退: FFmpeg concat
    list_file = os.path.join(VIDEO_DIR, "concat.txt")
    with open(list_file, "w") as f:
        for c in clips:
            f.write(f"file '{c}'\n")
    subprocess.run([
        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", list_file,
        "-c", "copy", out_path,
    ], check=True, capture_output=True)


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    requirement = sys.argv[1]
    total_seconds = 60
    out_name = "product_video.mp4"
    shots_file = None

    for i, a in enumerate(sys.argv):
        if a == "--seconds" and i + 1 < len(sys.argv):
            total_seconds = int(sys.argv[i + 1])
        if a == "--out" and i + 1 < len(sys.argv):
            out_name = sys.argv[i + 1]
        if a == "--shots" and i + 1 < len(sys.argv):
            shots_file = sys.argv[i + 1]

    log(f"需求: {requirement}")
    log(f"总时长: {total_seconds}s")

    # 1. 分镜
    log("\n=== 1. 分镜 ===")
    if shots_file and os.path.exists(shots_file):
        shots = json.load(open(shots_file, encoding="utf-8"))
        log(f"读取手动分镜: {len(shots)} 个镜头")
    else:
        shots = plan_shots(requirement, total_seconds)
    if not shots:
        log("分镜失败")
        sys.exit(1)
    for i, s in enumerate(shots):
        log(f"  [{i+1}] {s['seconds']}s: {s['prompt'][:60]}")

    # 2. 批量生成
    log("\n=== 2. H3 批量生成 ===")
    from core.video.h3_client import H3Client
    client = H3Client()

    prompts = [s["prompt"] for s in shots]
    seconds = min(max(s["seconds"] for s in shots), 5)
    clips = client.generate_batch(prompts, width=864, height=480, seconds=seconds,
                                  steps=4, cfg=4.0,
                                  poll_interval=30, max_wait=7200,
                                  use_turbo=True, use_sage=True)
    log(f"\n完成: {len(clips)}/{len(prompts)} 个镜头")

    # 3. 拼接
    log("\n=== 3. FFmpeg 拼接 ===")
    if clips:
        out_path = os.path.join(VIDEO_DIR, out_name)
        merge_videos(clips, out_path)
        log(f"\n[DONE] {out_path}")
        log(f"成功片段: {len(clips)}/{len(shots)}")
    else:
        log("无成功片段")

    log("=== 全部完成 ===")


if __name__ == "__main__":
    main()