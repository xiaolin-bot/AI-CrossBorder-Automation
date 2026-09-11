"""生成 5 秒欧美金发女孩表情变化 - 丰富 prompt"""
import sys, os, time
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ".")
from core.video.h3_client import H3Client

c = H3Client()

prompt = """Single continuous shot, 5 seconds, one take, no cuts. Cinematic close-up portrait of a young European woman with long golden blonde hair, realistic live-action, shot on 85mm lens with shallow depth of field, background softly blurred warm bokeh from string lights.

Scene: interior room at dusk, soft golden window light falling from the left side of frame, gentle warm tones, faint dust particles visible in the light beam, cozy intimate atmosphere. The woman stands slightly off-center, face filling most of the frame, golden hair falling naturally over her shoulders with a few loose strands framing her face.

Her facial expression evolves through a subtle emotional arc over the 5 seconds:
- Second 0-1: Calm neutral expression, relaxed eyebrows, lips gently closed, eyes soft and unfocused, slight head tilt as if lost in thought
- Second 1-2: A wave of emotion rises, her eyes slowly widen, pupils dilate slightly, the corners of her mouth begin to tremble almost imperceptibly, a faint glistening appears in her blue-green eyes
- Second 2-3.5: The emotion peaks, her lower lip quivers, a single tear slowly wells up and trails down her cheek catching the golden light, her brows draw together in a delicate sorrowful arch, breath becomes visible and slightly uneven
- Second 3.5-5: A fragile, bittersweet smile slowly forms through the tears, eyes glisten with restrained hope, she blinks once slowly as the camera pushes in very slightly on her eyes

Camera: static, extremely shallow depth of field (f/1.8), gentle handheld micro-movements for realism, subtle focus breathing on the eyes.

Lighting: golden hour window light as key light, soft fill from the right, warm color temperature 3200K, natural skin texture visible with realistic pores and fine hairs catching the light, no beauty filter, no makeup-smoothing.

Audio: quiet room tone with faint distant city hum, a soft melancholic piano note fades in during second 3, subtle breath sounds synchronized with her inhale, single piano chord resolves at second 4.5 as her smile forms.

No text, no subtitles, no logos, no watermark, no animation or cartoon rendering, no overly-CG look, keep the live-action texture and realistic human emotion."""

print(f"[{time.strftime('%H:%M:%S')}] 生成 5s 金发女孩表情变化 (详细 prompt)...")
start = time.time()
clip = c.generate(prompt, seconds=5, steps=4, cfg=4.0,
                  use_turbo=True, use_sage=True,
                  poll_interval=30, max_wait=3600)
elapsed = (time.time() - start) / 60
print(f"[{time.strftime('%H:%M:%S')}] 完成! 耗时 {elapsed:.1f} 分钟")
print(f"视频: {clip}")

# 验证音轨
import subprocess, json
r = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-of", "json", clip],
                   capture_output=True, text=True)
streams = json.loads(r.stdout).get("streams", [])
audio = [s for s in streams if s.get("codec_type") == "audio"]
print(f"音频: {'✅ ' + str(len(audio)) + ' 条' if audio else '❌ 无'}")