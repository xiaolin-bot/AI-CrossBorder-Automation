"""
完整视频增强 Pipeline:
1. face_restore (CodeFormer) - 逐帧修复面部细节
2. upscale (Real-ESRGAN x2 + face_enhance) - 超分 2x + 面部增强
3. face_enhance (FFmpeg) - 最终润色 (skin smoothing + sharpen + warm tone)
"""
import sys, os, json, subprocess, tempfile, shutil
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
OM_DIR = Path(r"D:\AI\OpenMontage")
OM_VENV = OM_DIR / ".venv" / "Scripts" / "python.exe"


def run_om_tool(tool_name: str, inputs: dict) -> dict:
    """调用 OpenMontage 工具"""
    class_map = {
        "face_enhance": "FaceEnhance",
        "face_restore": "FaceRestore",
        "upscale": "Upscale",
    }
    class_name = class_map[tool_name]
    script = f'''
import sys, json
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, r"{OM_DIR}")
from tools.enhancement.{tool_name} import {class_name}

tool = {class_name}()
inputs = {json.dumps(inputs, ensure_ascii=False)}
result = tool.execute(inputs)
print(json.dumps({{"success": result.success, "data": result.data if hasattr(result, "data") else None, "error": result.error}}, ensure_ascii=False))
'''
    r = subprocess.run([str(OM_VENV), "-c", script], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=1800)
    if r.returncode != 0:
        raise RuntimeError(f"{tool_name} 进程失败: {r.stderr[-500:]}")
    try:
        out = json.loads(r.stdout.strip().split("\n")[-1])
    except Exception:
        out = {"success": False, "error": f"解析失败: {r.stdout[-300:]}"}
    if not out.get("success"):
        raise RuntimeError(f"{tool_name} 失败: {out.get('error', 'unknown')}")
    return out.get("data", {})


def extract_frames(video_path: Path, out_dir: Path) -> float:
    """提取所有帧 + 获取 FPS"""
    out_dir.mkdir(parents=True, exist_ok=True)
    r = subprocess.run(["ffmpeg", "-y", "-i", str(video_path),
                        str(out_dir / "frame_%06d.png")],
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"提取帧失败: {r.stderr[-300:]}")

    # 获取 FPS
    import json as _json
    r2 = subprocess.run(["ffprobe", "-v", "quiet", "-print_format", "json",
                         "-show_streams", str(video_path)],
                        capture_output=True, text=True)
    probe = _json.loads(r2.stdout)
    for s in probe.get("streams", []):
        if s.get("codec_type") == "video":
            num, den = s.get("r_frame_rate", "30/1").split("/")
            return round(int(num) / int(den), 3)
    return 30.0


def restore_faces_batch(frames_dir: Path, out_dir: Path, model="CodeFormer", fidelity=0.5):
    """批量处理帧: face_restore"""
    out_dir.mkdir(parents=True, exist_ok=True)
    frames = sorted(frames_dir.glob("*.png"))
    total = len(frames)
    print(f"  共 {total} 帧，逐帧 face_restore...")

    for i, f in enumerate(frames):
        if i % 10 == 0:
            print(f"    [{i+1}/{total}]")
        res = run_om_tool("face_restore", {
            "input_path": str(f),
            "output_path": str(out_dir / f.name),
            "model": model,
            "fidelity": fidelity,
            "upscale": 1,  # 只修复不放大
        })
    print(f"  face_restore 完成")


def upscale_video(input_path: Path, output_path: Path, scale=2, face_enhance=True):
    """视频超分 + 面部增强 (Real-ESRGAN)"""
    print(f"  开始 upscale x{scale} + face_enhance...")
    res = run_om_tool("upscale", {
        "input_path": str(input_path),
        "output_path": str(output_path),
        "scale": scale,
        "model": "RealESRGAN_x4plus",
        "face_enhance": face_enhance,
        "denoise_strength": 0.5,
    })
    print(f"  upscale 完成: {output_path}")


def face_enhance_final(input_path: Path, output_path: Path, preset="talking_head_standard"):
    """最终润色: FFmpeg 滤镜链"""
    print(f"  最终润色 preset={preset}...")
    res = run_om_tool("face_enhance", {
        "input_path": str(input_path),
        "output_path": str(output_path),
        "preset": preset,
        "crf": 18,
    })
    print(f"  润色完成: {output_path}")


def main():
    input_video = Path(r"D:\BaiduNetdiskDownload\crossborder\data\videos\h3_video_00013_.mp4")
    if not input_video.exists():
        print(f"❌ 输入不存在: {input_video}")
        return

    print(f"=== 增强 Pipeline: {input_video.name} ===")

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        frames_raw = tmp / "frames_raw"
        frames_restored = tmp / "frames_restored"

        # 1. 提取帧
        print("\n[1/4] 提取帧...")
        fps = extract_frames(input_video, frames_raw)
        print(f"  FPS: {fps}, 帧数: {len(list(frames_raw.glob('*.png')))}")

        # 2. face_restore 逐帧修复
        print("\n[2/4] CodeFormer 面部修复...")
        restore_faces_batch(frames_raw, frames_restored, model="CodeFormer", fidelity=0.5)

        # 3. 重组修复后的帧为临时视频
        print("\n[3/4] 重组修复后视频...")
        restored_video = tmp / "restored.mp4"
        subprocess.run(["ffmpeg", "-y", "-framerate", str(fps),
                        "-i", str(frames_restored / "frame_%06d.png"),
                        "-i", str(input_video),
                        "-map", "0:v", "-map", "1:a?",
                        "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p",
                        "-c:a", "copy", str(restored_video)],
                       check=True, capture_output=True)

        # 4. upscale x2 + face_enhance
        upscaled_video = tmp / "upscaled.mp4"
        upscale_video(restored_video, upscaled_video, scale=2, face_enhance=True)

        # 5. 最终润色
        final_output = input_video.with_stem(input_video.stem + "_enhanced_final")
        face_enhance_final(upscaled_video, final_output, preset="talking_head_standard")

    print(f"\n✅ 全部完成! 最终输出: {final_output}")
    print(f"   原始: {input_video.stat().st_size/1e6:.1f}MB")
    print(f"   最终: {final_output.stat().st_size/1e6:.1f}MB")


if __name__ == "__main__":
    main()