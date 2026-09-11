"""
纯 FFmpeg 增强 Pipeline (无 AI 依赖，避开环境冲突):
1. Lanczos 超分 2x (FFmpeg 内置)
2. face_enhance 多层 preset (smartblur + unsharp + colorbalance + denoise + sharpen_light)
3. color_grade cinematic_warm (电影感调色)
4. 最终编码优化
"""
import sys, subprocess
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def run_om_tool(tool_name: str, inputs: dict) -> dict:
    import json
    class_map = {
        "face_enhance": "FaceEnhance",
        "color_grade": "ColorGrade",
    }
    class_name = class_map[tool_name]
    OM_DIR = Path(r"D:\AI\OpenMontage")
    OM_VENV = OM_DIR / ".venv" / "Scripts" / "python.exe"

    inputs_py = json.dumps(inputs, ensure_ascii=False).replace("true", "True").replace("false", "False")
    script = f'''
import sys, json
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, r"{OM_DIR}")
from tools.enhancement.{tool_name} import {class_name}

tool = {class_name}()
inputs = {inputs_py}
result = tool.execute(inputs)
print(json.dumps({{"success": result.success, "data": result.data if hasattr(result, "data") else None, "error": result.error}}, ensure_ascii=False))
'''
    r = subprocess.run([str(OM_VENV), "-c", script], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=600)
    if r.returncode != 0:
        raise RuntimeError(f"{tool_name} 进程失败: {r.stderr[-500:]}")
    try:
        out = json.loads(r.stdout.strip().split("\n")[-1])
    except Exception:
        out = {"success": False, "error": f"解析失败: {r.stdout[-300:]}"}
    if not out.get("success"):
        raise RuntimeError(f"{tool_name} 失败: {out.get('error', 'unknown')}")
    return out.get("data", {})


def ffmpeg_lanczos_upscale(input_path: Path, output_path: Path, scale=2):
    """FFmpeg Lanczos 超分"""
    print(f"  [FFmpeg] Lanczos x{scale} 超分...")
    w = f"iw*{scale}"
    h = f"ih*{scale}"
    cmd = [
        "ffmpeg", "-y",
        "-i", str(input_path),
        "-vf", f"scale={w}:{h}:flags=lanczos",
        "-c:v", "libx264", "-crf", "17", "-preset", "slow",
        "-pix_fmt", "yuv420p",
        "-c:a", "copy",
        str(output_path),
    ]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"Lanczos 超分失败: {r.stderr[-300:]}")
    print(f"  超分完成: {output_path}")


def main():
    input_video = Path(r"D:\BaiduNetdiskDownload\crossborder\data\videos\h3_video_00013_.mp4")
    if not input_video.exists():
        print(f"❌ 输入不存在: {input_video}")
        return

    print(f"=== 纯 FFmpeg 增强 Pipeline: {input_video.name} ===")

    v1 = input_video.with_stem(input_video.stem + "_step1_2x")
    v2 = input_video.with_stem(input_video.stem + "_step2_face")
    v3 = input_video.with_stem(input_video.stem + "_step3_grade")
    final = input_video.with_stem(input_video.stem + "_enhanced_final")

    # 1. Lanczos 2x 超分
    print("\n[1/4] FFmpeg Lanczos 2x 超分...")
    ffmpeg_lanczos_upscale(input_video, v1, scale=2)

    # 2. face_enhance 多层 preset
    print("\n[2/4] face_enhance 多层润色...")
    run_om_tool("face_enhance", {
        "input_path": str(v1),
        "output_path": str(v2),
        "presets": ["talking_head_standard", "denoise", "sharpen_light"],
        "crf": 17,
    })

    # 3. color_grade 电影感调色
    print("\n[3/4] color_grade cinematic_warm...")
    run_om_tool("color_grade", {
        "input_path": str(v2),
        "output_path": str(v3),
        "profile": "cinematic_warm",
        "intensity": 0.85,
        "crf": 17,
    })

    # 4. 最终优化编码
    print("\n[4/4] 最终优化编码...")
    cmd = [
        "ffmpeg", "-y",
        "-i", str(v3),
        "-c:v", "libx264", "-crf", "16", "-preset", "veryslow",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "128k",
        str(final),
    ]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"最终编码失败: {r.stderr[-300:]}")

    # 清理中间文件
    for v in [v1, v2, v3]:
        try: v.unlink()
        except: pass

    print(f"\n✅ 全部完成! 最终输出: {final}")
    print(f"   原始: {input_video.stat().st_size/1e6:.1f}MB, {input_video.stat().st_size/1e6:.0f}KB")
    print(f"   最终: {final.stat().st_size/1e6:.1f}MB")

    # 信息对比
    import json as _json
    for label, path in [("原始", input_video), ("最终", final)]:
        r = subprocess.run(["ffprobe", "-v", "quiet", "-print_format", "json",
                            "-show_streams", "-show_format", str(path)],
                           capture_output=True, text=True)
        info = _json.loads(r.stdout)
        v_stream = next(s for s in info["streams"] if s["codec_type"] == "video")
        dur = float(info["format"]["duration"])
        print(f"   {label}: {v_stream['width']}x{v_stream['height']} @ {dur:.2f}s, {v_stream['codec_name']}")


if __name__ == "__main__":
    from pathlib import Path
    main()