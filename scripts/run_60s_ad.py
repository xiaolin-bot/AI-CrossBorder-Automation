"""生成 60 秒广告 (批量模式: 一次提交全部镜头, 模型常驻)"""
import sys, os, json, time
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.stderr.reconfigure(encoding="utf-8", errors="replace")
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ".")
sys.path.insert(0, "scripts")
from dotenv import load_dotenv
load_dotenv(".env")

import make_video
from make_video import plan_shots, log

# 1. 分镜
log("=== 拆解分镜 ===")
shots_path = "data/videos/shots.json"
if os.path.exists(shots_path):
    shots = json.load(open(shots_path, encoding="utf-8"))
    log(f"读取已有分镜: {len(shots)} 个镜头")
else:
    shots = plan_shots("一分钟苹果风格手机支架商业广告，高端极简，白底产品展示，慢镜头旋转，专业打光", 50)
    if not shots:
        log("分镜失败")
        sys.exit(1)
    json.dump(shots, open(shots_path, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    log(f"分镜已保存: {len(shots)} 个镜头")

# 2. 批量生成 (一次提交全部, 模型常驻复用)
log("\n=== H3 批量生成 (模型常驻) ===")
from core.video.h3_client import H3Client
client = H3Client()

prompts = []
for shot in shots:
    seconds = min(shot["seconds"], 5)
    prompts.append(shot["prompt"])
    log(f"  镜头 {len(prompts)}: {seconds}s | {shot['prompt'][:50]}")

clips = client.generate_batch(prompts, width=864, height=480, seconds=5,
                              steps=4, cfg=4.0,
                              poll_interval=30, max_wait=7200,
                              use_turbo=True, use_sage=True,
                              state_file="data/videos/batch_state.json")
log(f"\n完成: {len(clips)}/{len(prompts)} 个镜头")

# 3. 拼接
log("\n=== FFmpeg 拼接 ===")
if clips:
    from make_video import merge_videos
    out_path = os.path.join("data/videos", "apple_style_60s.mp4")
    merge_videos(clips, out_path)
    log(f"\n[DONE] {out_path}")
    log(f"成功片段: {len(clips)}/{len(shots)}")
else:
    log("无成功片段")

log("=== 全部完成 ===")