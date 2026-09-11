"""
OpenMontage 集成层 - 视频后期制作

调用 OpenMontage 的工具链:
- video_stitch: 多片段拼接 (支持 crossfade/fade 转场)
- video_compose: 高级合成 (cuts + 音频 + 字幕 + overlay)
- comfyui_video: ComfyUI 视频生成 (已验证链路, 备用)

OpenMontage 路径: D:\\AI\\OpenMontage
"""
import os, sys, json, subprocess
from pathlib import Path

OM_DIR = Path(r"D:\AI\OpenMontage")
OM_VENV = OM_DIR / ".venv" / "Scripts" / "python.exe"


class OpenMontageError(Exception):
    pass


def _ensure_env():
    if not OM_DIR.exists():
        raise OpenMontageError(f"OpenMontage 不存在: {OM_DIR}")


def stitch_videos(clips: list[str], output_path: str,
                  transition: str = "crossfade",
                  transition_duration: float = 0.5,
                  validate: bool = True) -> str:
    """
    用 OpenMontage VideoStitch 拼接视频（支持转场）。

    Args:
        clips: 输入视频路径列表
        output_path: 输出路径
        transition: cut / crossfade / fade
        transition_duration: 转场时长（秒）
    Returns:
        输出视频路径
    """
    _ensure_env()
    if len(clips) == 1:
        subprocess.run(["ffmpeg", "-y", "-i", clips[0], "-c", "copy", output_path], check=True)
        return output_path

    script = f'''
import sys, json
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, r"{OM_DIR}")
from tools.video.video_stitch import VideoStitch

tool = VideoStitch()
inputs = {{
    "operation": "stitch",
    "clips": {json.dumps(clips)},
    "transition": "{transition}",
    "transition_duration": {transition_duration},
    "output_path": {json.dumps(output_path)},
    "auto_normalize": True,
}}
result = tool.execute(inputs)
print(json.dumps({{"success": result.success, "data": result.data if hasattr(result, "data") else None, "error": result.error}}, ensure_ascii=False))
'''
    r = subprocess.run([str(OM_VENV), "-c", script], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=600)
    if r.returncode != 0:
        raise OpenMontageError(f"OpenMontage stitch 失败: {r.stderr[-500:]}")

    # 解析结果
    try:
        import json as _json
        out = _json.loads(r.stdout.strip().split("\n")[-1])
    except Exception:
        out = {}
    if not out.get("success"):
        raise OpenMontageError(f"OpenMontage stitch: {out.get('error', r.stdout[-300:])}")

    # 确认输出存在
    out_path = out.get("data", {}).get("output_path", output_path) if isinstance(out.get("data"), dict) else output_path
    if not os.path.exists(out_path):
        raise OpenMontageError(f"OpenMontage stitch 未生成输出: {out_path}")
    return out_path


def compose_with_subtitles(clips: list[str], output_path: str,
                           subtitle_file: str = None,
                           bg_music: str = None) -> str:
    """
    用 OpenMontage VideoCompose 合成（cuts + 字幕 + 背景音乐）。

    Args:
        clips: 输入视频列表
        output_path: 输出路径
        subtitle_file: SRT 字幕文件（可选）
        bg_music: 背景音乐文件（可选）
    """
    _ensure_env()
    edit_decisions = {
        "clips": [{"path": c, "start": 0} for c in clips],
        "output_path": output_path,
    }
    if subtitle_file:
        edit_decisions["subtitles"] = subtitle_file
    if bg_music:
        edit_decisions["bg_music"] = bg_music

    script = f'''
import sys, json
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, r"{OM_DIR}")
from tools.video.video_compose import VideoCompose

tool = VideoCompose()
inputs = {{
    "operation": "compose",
    "edit_decisions": {json.dumps(edit_decisions, ensure_ascii=False)},
}}
result = tool.execute(inputs)
print(json.dumps({{"success": result.success, "data": result.data if hasattr(result, "data") else None, "error": result.error}}, ensure_ascii=False))
'''
    r = subprocess.run([str(OM_VENV), "-c", script], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=600)
    if r.returncode != 0:
        raise OpenMontageError(f"OpenMontage compose 失败: {r.stderr[-500:]}")
    try:
        import json as _json
        out = _json.loads(r.stdout.strip().split("\n")[-1])
    except Exception:
        out = {}
    if not out.get("success"):
        raise OpenMontageError(f"OpenMontage compose: {out.get('error', r.stdout[-300:])}")
    if not os.path.exists(output_path):
        raise OpenMontageError(f"OpenMontage compose 未生成输出: {output_path}")
    return output_path


def list_pipelines() -> list[str]:
    """列出 OpenMontage 可用流水线"""
    _ensure_env()
    pd = OM_DIR / "pipeline_defs"
    return [f.stem for f in pd.glob("*.yaml")] if pd.exists() else []


if __name__ == "__main__":
    print("OpenMontage 流水线:", list_pipelines())