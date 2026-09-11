"""
简化版增强 Pipeline (避开依赖冲突):
1. upscale (Real-ESRGAN x2 + face_enhance=True) - 超分 2x + 内置 GFPGAN 面部增强
2. face_enhance (FFmpeg) - 最终润色 (skin smoothing + sharpen + warm tone)
"""
import sys, os, json, subprocess, tempfile
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
OM_DIR = Path(r"D:\AI\OpenMontage")
OM_VENV = OM_DIR / ".venv" / "Scripts" / "python.exe"


def run_om_tool(tool_name: str, inputs: dict) -> dict:
    class_map = {
        "face_enhance": "FaceEnhance",
        "upscale": "Upscale",
    }
    class_name = class_map[tool_name]
    # Convert Python bools to Python syntax for the inline script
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


def upscale_video(input_path: Path, output_path: Path, scale=2, face_enhance=True):
    """视频超分 + 面部增强 (Real-ESRGAN 内置 GFPGAN)"""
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

    print(f"=== 简化增强 Pipeline: {input_video.name} ===")

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)

        # 1. upscale x2 + 面部增强 (内置 GFPGAN)
        upscaled_video = tmp / "upscaled.mp4"
        upscale_video(input_video, upscaled_video, scale=2, face_enhance=True)

        # 2. 最终润色
        final_output = input_video.with_stem(input_video.stem + "_enhanced_final")
        face_enhance_final(upscaled_video, final_output, preset="talking_head_standard")

    print(f"\n✅ 全部完成! 最终输出: {final_output}")
    print(f"   原始: {input_video.stat().st_size/1e6:.1f}MB")
    print(f"   最终: {final_output.stat().st_size/1e6:.1f}MB")


if __name__ == "__main__":
    main()