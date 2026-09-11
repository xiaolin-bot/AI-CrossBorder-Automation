# 🎬 AI Video Generation Pipeline

> **一句话描述需求，自动拆解分镜、生成多镜头、带音频的完整视频。**  
> 基于 ComfyUI + MiniMax H3 本地部署 + OpenMontage 工业化后期管线，  
> 支持 Sage Attention 加速、Turbo LoRA 4步极快生成、批量断点续传、OpenCode 一键调用。

![Python](https://img.shields.io/badge/Python-3.11+-blue)
![License](https://img.shields.io/badge/License-MIT-green)
![Platform](https://img.shields.io/badge/Platform-Windows-blue)
![Model](https://img.shields.io/badge/Model-MiniMax--H3-purple)

---

## ✨ 核心能力

| 能力 | 说明 |
|------|------|
| 🗣️ **一句话生成视频** | 输入需求描述，自动拆解分镜 → 生成多镜头 → 音频同步 → 拼接成片 |
| ⚡ **4步极快生成** | Turbo LoRA 10步→4步，5秒视频约 8-12 分钟（8GB 显存） |
| 🎵 **原生音频同步** | H3 原生 VAEDecodeAudio 链路，32kHz AAC 音轨内置 |
| 🔧 **OpenCode 一键集成** | 导入项目后一句话调用 `make_video.py`，零配置生成 |
| 📦 **批量 + 断点续传** | `generate_batch()` 一次提交多镜头，崩溃后自动续跑 |
| 🎞️ **OpenMontage 后期** | crossfade 转场拼接、SRT 字幕、多层增强、电影感调色 |
| 🌐 **多语言分镜** | 支持中/英/阿拉伯语，LLM 自动拆解为英文 prompt |

---

## 🏗️ 系统架构

```
┌─────────────────────────────────────────────────────────┐
│                  OpenCode 一句话入口                      │
│  "帮我生成一个1分钟苹果风格手机支架商业广告"                  │
└─────────────┬───────────────────────────────────────────┘
              │
              ▼
┌─────────────────────────────────────────────────────────┐
│              make_video.py (分镜 + 调度)                  │
│  ┌─────────────┐  ┌─────────────┐  ┌──────────────┐    │
│  │ 内置模板     │  │ 本地 LLM    │  │ 外部 API     │    │
│  │ (零依赖)    │  │ (Ollama)   │  │ (任意兼容)   │    │
│  └──────┬──────┘  └──────┬──────┘  └──────┬───────┘    │
│         └────────────────┴────────────────┘             │
│                        ▼ 自动降级                        │
│              list[str]  (多镜头 prompt)                   │
└─────────────┬───────────────────────────────────────────┘
              │
              ▼
┌─────────────────────────────────────────────────────────┐
│              H3Client (ComfyUI 客户端)                   │
│  ┌──────────────────────────────────────────────┐       │
│  │  generate_batch()                             │       │
│  │  ┌──────────┐ ┌──────────┐ ┌──────────────┐ │       │
│  │  │ Sage     │ │ Turbo    │ │ GGUF/int8   │ │       │
│  │  │ Attention│ │ LoRA 4步 │ │ 编码器       │ │       │
│  │  └──────────┘ └──────────┘ └──────────────┘ │       │
│  │  state_file 断点续传                          │       │
│  └──────────────────────────────────────────────┘       │
└─────────────┬───────────────────────────────────────────┘
              │
              ▼
┌─────────────────────────────────────────────────────────┐
│           ComfyUI (http://127.0.0.1:8188)               │
│  UNETLoader → SagePatch → SigmaShift → TurboLoRA        │
│  CLIPLoader → MiniMaxH3ImageToVideo → Sampler            │
│  VAEDecode (video) + VAEDecodeAudio (audio)              │
│  CreateVideo → SaveVideo (MP4)                           │
└─────────────┬───────────────────────────────────────────┘
              │
              ▼
┌─────────────────────────────────────────────────────────┐
│         OpenMontage (后期制作管线)                        │
│  ┌──────────┐ ┌────────────┐ ┌──────────────┐          │
│  │ stitch   │ │ subtitle   │ │ enhance      │          │
│  │ crossfade│ │ SRT/VTT    │ │ face/color   │          │
│  └──────────┘ └────────────┘ └──────────────┘          │
└─────────────────────────────────────────────────────────┘
```

---

## 🚀 快速开始（OpenCode 一键生成）

### 前置条件

| 依赖 | 版本 | 说明 |
|------|------|------|
| ComfyUI | latest | 安装在 `D:\AI\ComfyUI` |
| MiniMax H3 | full | 扩散模型 + 编码器 + VAE×2 + Turbo LoRA |
| Python | 3.11+ | 项目 venv |

### 一句话生成

```bash
# 方式1：OpenCode 直接调用
# OpenCode 导入项目后，直接说：
# "帮我生成一个1分钟苹果风格手机支架商业广告"

# 方式2：命令行
python scripts/make_video.py "一分钟苹果风格手机支架商业广告" --seconds 60

# 方式3：自定义分镜
python scripts/make_video.py "电影感人物表情特写" --shots my_storyboard.json
```

### Python API 直接调用

```python
from core.video.h3_client import H3Client

c = H3Client()

# 单镜头：5秒，4步Turbo，Sage加速
clip = c.generate(
    "Cinematic close-up of a silver phone stand on white desk, "
    "slow rotation, studio lighting, soft ambient music",
    seconds=5, steps=4,
    use_turbo=True, use_sage=True
)
print(f"视频: {clip}")

# 批量多镜头：一次提交，模型常驻复用
clips = c.generate_batch(
    [
        "Wide establishing shot of modern office desk setup",
        "Close-up of hand adjusting phone stand angle",
        "Overhead shot of phone stand holding iPhone during live stream",
    ],
    seconds=5, steps=4,
    state_file="data/videos/batch_state.json"  # 崩溃后自动续跑
)

# OpenMontage 拼接（crossfade转场）
from core.video.openmontage import stitch_videos
stitch_videos(clips, "output/final_video.mp4", transition="crossfade")
```

---

## 📦 安装部署

### 1. 克隆项目

```bash
git clone https://github.com/xiaolin-bot/AI-CrossBorder-Automation.git
cd AI-CrossBorder-Automation
```

### 2. 安装 Python 依赖

```bash
pip install -r requirements.txt
```

### 3. ComfyUI 部署（视频生成内核）

```bash
# 安装 ComfyUI（如未安装）
# 参考: https://github.com/comfyanonymous/ComfyUI

# 安装 H3 模型
# 下载以下文件到 D:\AI\ComfyUI\models\
# - diffusion_models/minimax_h3_fl2va_pruned_int8_convrot.safetensors (20.9GB)
# - text_encoders/qwen3vl_32b_minimax_h3_int8_convrot.safetensors (27GB)
# - vae/minimax_h3_video_vae_fp16.safetensors + audio_vae
# - loras/minimax_h3_fl2v_turbo_4step_v1.0_768p_comfyui_bf16.safetensors

# 安装加速组件
pip install sageattention triton-windows
# 安装 ComfyUI-GGUF + KJNodes（可选）

# 启动 ComfyUI（带加速参数）
python D:\AI\ComfyUI\main.py --listen 127.0.0.1 --port 8188 \
    --use-sage-attention --reserve-vram 1.0
```

### 4. OpenMontage 安装（后期管线，可选）

```bash
# 下载 OpenMontage
git clone https://github.com/calesthio/OpenMontage.git D:\AI\OpenMontage
cd D:\AI\OpenMontage
pip install -r requirements.txt

# .env 配置
echo COMFYUI_SERVER_URL=http://127.0.0.1:8188 > .env
echo VIDEO_GEN_LOCAL_ENABLED=true >> .env
```

### 5. 启动服务

```bash
# 启动 ComfyUI（单独窗口）
D:\AI\start_comfyui.bat

# 或手动启动
python D:\AI\ComfyUI\main.py --listen 127.0.0.1 --port 8188 --use-sage-attention --reserve-vram 1.0
```

---

## 🔧 分镜模式（自动降级）

系统按优先级自动选择分镜方式，无需手动配置：

| 优先级 | 模式 | 配置 | 适用场景 |
|:---:|------|------|---------|
| 1 | 手动 JSON | `--shots file.json` | 精确控制每个镜头 |
| 2 | 本地 LLM | `OLLAMA_BASE_URL` + `OLLAMA_MODEL` | 免费离线 |
| 3 | 外部 API | `LLM_API_KEY` + `LLM_BASE_URL` | 任意 OpenAI 兼容 |
| 4 | 内置模板 | 无 | 零依赖兜底 |

```bash
# 示例：用 Ollama 本地 LLM 生成分镜
export OLLAMA_BASE_URL=http://localhost:11434
export OLLAMA_MODEL=qwen2.5:14b
python scripts/make_video.py "电影感咖啡广告" --seconds 30

# 示例：手动分镜 JSON
python scripts/make_video.py "人物特写" --shots my_shots.json
```

### 手动分镜 JSON 格式

```json
{
  "shots": [
    {
      "shot_number": 1,
      "duration_sec": 5,
      "prompt": "Wide establishing shot of modern minimalist desk, soft natural light",
      "shot_type": "wide"
    },
    {
      "shot_number": 2,
      "duration_sec": 5,
      "prompt": "Close-up of hand placing phone on magnetic stand, shallow depth of field",
      "shot_type": "closeup"
    }
  ]
}
```

---

## ⚡ 加速配置

| 优化项 | 效果 | 配置方式 |
|--------|------|---------|
| **Turbo LoRA** | 10步→4步，速度提升 2.5x | `steps=4, use_turbo=True` |
| **Sage Attention** | 注意力计算 ~2x 加速 | `use_sage=True` + `--use-sage-attention` |
| **GGUF Q4 编码器** | 27GB→15GB 显存占用 | `clip_name="*.gguf"` |
| **批量提交** | 模型常驻复用，避免重复加载 | `generate_batch()` |
| **断点续传** | 崩溃后从已完成镜头续跑 | `state_file="state.json"` |

### 8GB 显存优化配置

```bash
# ComfyUI 启动参数
python main.py --listen 127.0.0.1 --port 8188 \
    --use-sage-attention \
    --reserve-vram 1.0

# Python 调用参数
c = H3Client()
clip = c.generate(
    prompt,
    seconds=5,
    steps=4,           # Turbo 4步（必须）
    use_turbo=True,    # Turbo LoRA（必须）
    use_sage=True,     # Sage Attention（推荐）
    width=864, height=480  # 低分辨率（8GB 必须）
)
```

---

## 🎞️ OpenMontage 后期管线

### 视频拼接（crossfade 转场）

```python
from core.video.openmontage import stitch_videos

clips = ["shot1.mp4", "shot2.mp4", "shot3.mp4"]
stitch_videos(clips, "final.mp4", transition="crossfade", transition_duration=0.5)
```

### SRT 字幕生成

```python
from core.video.openmontage import run_om_tool

run_om_tool("subtitle_gen", {
    "input_path": "video.mp4",
    "output_path": "subtitles.srt",
    "format": "srt",
    "language": "en"
})
```

### 视频增强

```python
from core.video.openmontage import run_om_tool

# 多层增强：磨皮 + 降噪 + 锐化
run_om_tool("face_enhance", {
    "input_path": "raw_video.mp4",
    "output_path": "enhanced.mp4",
    "presets": ["talking_head_standard", "denoise", "sharpen_light"],
    "crf": 17
})

# 电影感调色
run_om_tool("color_grade", {
    "input_path": "enhanced.mp4",
    "output_path": "graded.mp4",
    "profile": "cinematic_warm",
    "intensity": 0.85
})
```

---

## 📊 性能基准

### 8GB VRAM (RTX 4060) 实测

| 配置 | 5秒视频耗时 | 说明 |
|------|:-----------:|------|
| 10步无加速 | ~88 分钟 | 基线（不推荐） |
| 4步 Turbo | ~20 分钟 | 仅 Turbo LoRA |
| 4步 + Sage | ~8-12 分钟 | **推荐配置** |
| 4步 + Sage + GGUF | ~10-15 分钟 | 更低显存占用 |

### 不同硬件参考

| 配置 | 5s 耗时 | 60s 短片（12镜头） |
|------|:-------:|:-----------------:|
| 8GB VRAM + 16GB RAM | ~10 分钟 | ~2 小时 |
| 16GB VRAM + 32GB RAM | ~3-4 分钟 | ~40 分钟 |
| 24GB+ VRAM | ~1-2 分钟 | ~15 分钟 |

> 💡 **工业量产建议**：使用云端 MiniMax API（2K + 完整精度），单镜头约 1-3 秒。

---

## 📁 项目结构

```
├── README.md                   # 本文档
├── .env                        # 配置文件（API Key 等）
├── requirements.txt            # Python 依赖
├── server.py                   # 本地仪表盘 (:8088)
│
├── core/
│   ├── video/
│   │   ├── h3_client.py        # 🎬 H3 视频生成客户端
│   │   │   ├── generate()      #   单镜头生成
│   │   │   ├── generate_batch()#   批量多镜头 + 断点续传
│   │   │   └── _build_workflow()#  ComfyUI 工作流构建
│   │   └── openmontage.py      # 🎞️ OpenMontage 集成
│   │       ├── stitch_videos() #   crossfade 拼接
│   │       └── compose_with_subtitles()# 字幕合成
│   ├── acquisition/            # 1688 采集
│   ├── analysis/               # 评分/利润/选品
│   ├── sync/                   # Shopify 发布
│   ├── database/               # SQLite 数据库
│   └── config/                 # .env 配置读取
│
├── scripts/
│   ├── make_video.py           # 🎬 一句话生成视频入口
│   ├── run_60s_ad.py           # 60秒广告批量生成
│   ├── enhance_ffmpeg_pipeline.py  # 视频增强管线
│   ├── shopify_exchange_token.py   # Token 刷新
│   └── ...
│
├── tests/
│   └── test_video_module.py    # 视频模块单元测试 (10/10 通过)
│
└── data/
    ├── crossborder.db          # SQLite 数据库
    ├── pending/                # 待发布产品 JSON
    ├── product_gallery/        # AI 生成产品图
    └── videos/                 # 生成的视频 + 状态文件
```

---

## 🧪 测试

```bash
# 运行视频模块测试
python -m pytest tests/test_video_module.py -v

# 输出示例
# test_h3_workflow_structure     PASSED
# test_sage_attention_patch      PASSED
# test_gguf_clip_config          PASSED
# test_audio_chain               PASSED
# test_length_grid               PASSED
# test_save_video_params         PASSED
# test_plan_shots_template       PASSED
# test_plan_shots_fallback       PASSED
# test_batch_state_resume        PASSED
# test_openmontage_import        PASSED
# ═══════════════════════════ 10 passed in 0.12s ═══════════════════════════
```

---

## 🔍 常见问题

| 问题 | 原因 | 解决方案 |
|------|------|---------|
| 视频无声音 | 工作流缺少 VAEDecodeAudio | 已内置，确认 `h3_client.py` 版本最新 |
| 视频生成慢 | 未用 Turbo/Sage 加速 | 启动 ComfyUI 加 `--use-sage-attention`，调用加 `use_turbo=True, use_sage=True` |
| OOM 崩溃 | 显存不足 | 降分辨率到 640×360，或加物理内存 |
| 分镜失败 | 未配置 LLM | 自动用内置模板；或配置 `OLLAMA_BASE_URL` |
| 模型不加载 | ComfyUI 未启动 | 先启动 ComfyUI：`D:\AI\start_comfyui.bat` |
| OpenMontage 工具报错 | 依赖未安装 | `cd D:\AI\OpenMontage && pip install -r requirements.txt` |

---

## 🛠️ 技术栈

| 层级 | 技术 |
|------|------|
| **视频生成** | ComfyUI + MiniMax H3 (33B) + Turbo LoRA |
| **加速** | Sage Attention 2.2.0 + triton-windows + DynamicVRAM |
| **后期制作** | OpenMontage (crossfade/SRT/enhance/color) + FFmpeg |
| **分镜调度** | Python 多模式降级（手动/本地LLM/API/模板） |
| **编排** | H3Client + generate_batch() + state_file |
| **数据** | SQLite + JSON 状态文件 |

---

## 📄 License

MIT License — 自由使用、修改、商用。

---

## 🙏 致谢

- [ComfyUI](https://github.com/comfyanonymous/ComfyUI) — 节点式推理引擎
- [MiniMax H3](https://github.com/MiniMaxAI/MiniMax-H3) — 33B 视频生成模型
- [OpenMontage](https://github.com/calesthio/OpenMontage) — Agentic 视频制作系统
- [Sage Attention](https://github.com/woct0rdho/SageAttention) — 注意力加速内核
- [ComfyUI-GGUF](https://github.com/city96/ComfyUI-GGUF) — GGUF 量化支持
