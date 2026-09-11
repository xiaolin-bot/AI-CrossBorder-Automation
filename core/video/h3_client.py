"""
MiniMax H3 视频生成客户端 — 通过 ComfyUI API 调用本地 H3 模型

支持: 文生视频(T2V) / 图生视频(I2V)
链路: UNETLoader→SigmaShift→CLIPLoader→H3ImageToVideo→SamplerCustom→VAEDecode→CreateVideo→SaveVideo
"""
import os, sys, json, time, urllib.request, urllib.parse

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

DEFAULT_SERVER = os.environ.get("COMFYUI_SERVER_URL", "http://127.0.0.1:8188")

# 模型文件名
UNET_H3 = "minimax_h3_fl2va_pruned_int8_convrot.safetensors"
CLIP_H3 = "qwen3vl_32b_minimax_h3_int8_convrot.safetensors"  # int8 (默认, 已验证稳定)
CLIP_H3_GGUF = "Qwen3-VL-32B-Instruct-MiniMax-H3-L0-49-Q4_K_M.gguf"  # GGUF Q4 (15GB, 待ComfyUI-GGUF修复tokenizer)
CLIP_TYPE = "minimax"
VAE_VIDEO = "minimax_h3_video_vae_fp16.safetensors"
LORA_TURBO = "minimax_h3_fl2v_turbo_4step_v1.0_768p_comfyui_bf16.safetensors"


class H3Client:
    def __init__(self, server_url: str = DEFAULT_SERVER, timeout: int = 30):
        self.server_url = server_url.rstrip("/")
        self.timeout = timeout

    def _post(self, path, data, retries=3):
        last_err = None
        for attempt in range(retries):
            try:
                req = urllib.request.Request(
                    f"{self.server_url}{path}", data=json.dumps(data).encode(),
                    headers={"Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    return json.loads(resp.read())
            except Exception as e:
                last_err = e
                if attempt < retries - 1:
                    time.sleep(2 * (attempt + 1))
        raise last_err

    def _get(self, path, retries=3):
        last_err = None
        for attempt in range(retries):
            try:
                with urllib.request.urlopen(f"{self.server_url}{path}", timeout=self.timeout) as resp:
                    return json.loads(resp.read())
            except Exception as e:
                last_err = e
                if attempt < retries - 1:
                    time.sleep(1 * (attempt + 1))
        raise last_err

    def health(self) -> bool:
        try:
            self._get("/system_stats")
            return True
        except Exception:
            return False

    def _t2v_workflow(self, prompt, width, height, length, seed, steps=10, cfg=4.0, use_turbo=True, use_sage=True, clip_name=None):
        """完整 T2V 工作流 (支持 Turbo LoRA + Sage Attention + GGUF CLIP)"""
        clip_name = clip_name or CLIP_H3
        # 判断是否 GGUF (以 .gguf 结尾)
        is_gguf = clip_name.lower().endswith(".gguf")
        clip_loader = "CLIPLoaderGGUF" if is_gguf else "CLIPLoader"
        clip_loader_inputs = (
            {"clip_name": clip_name, "type": CLIP_TYPE}
            if is_gguf else {"clip_name": clip_name, "type": CLIP_TYPE}
        )
        wf = {
            "1": {"class_type": "UNETLoader", "inputs": {"unet_name": UNET_H3, "weight_dtype": "default"}},
            "3": {"class_type": clip_loader, "inputs": clip_loader_inputs},
            "4": {"class_type": "VAELoader", "inputs": {"vae_name": VAE_VIDEO}},
            "6": {"class_type": "MiniMaxH3ImageToVideo", "inputs": {
                "clip": ["3", 0], "vae": ["4", 0],
                "prompt": prompt, "width": width, "height": height, "length": length,
            }},
            "7": {"class_type": "BasicGuider", "inputs": {"model": ["2", 0], "conditioning": ["6", 0]}},
            "8": {"class_type": "KSamplerSelect", "inputs": {"sampler_name": "euler"}},
            "9": {"class_type": "BasicScheduler", "inputs": {"model": ["2", 0], "scheduler": "simple", "steps": steps, "denoise": 1.0}},
            "10": {"class_type": "SamplerCustom", "inputs": {
                "model": ["2", 0], "add_noise": True, "noise_seed": seed, "cfg": cfg,
                "positive": ["6", 0], "negative": ["6", 0],
                "sampler": ["8", 0], "sigmas": ["9", 0], "latent_image": ["6", 1],
            }},
            "11": {"class_type": "VAEDecode", "inputs": {"samples": ["10", 0], "vae": ["4", 0]}},
            "16": {"class_type": "VAELoader", "inputs": {"vae_name": "minimax_h3_audio_vae_fp32.safetensors"}},
            "17": {"class_type": "VAEDecodeAudio", "inputs": {"samples": ["10", 0], "vae": ["16", 0]}},
            "12": {"class_type": "CreateVideo", "inputs": {"images": ["11", 0], "fps": 24.0, "audio": ["17", 0]}},
            "13": {"class_type": "SaveVideo", "inputs": {"video": ["12", 0], "filename_prefix": "h3_video", "format": "auto", "codec": "auto"}},
        }

        # Sage Attention 补丁: UNETLoader → Patch → SigmaShift
        if use_sage:
            wf["15"] = {"class_type": "MiniMaxH3MemoryEfficientSageAttentionPatch", "inputs": {"model": ["1", 0]}}
            wf["2"] = {"class_type": "MiniMaxH3SigmaShift", "inputs": {"model": ["15", 0], "shift_video": 12.0, "shift_audio": 3.0}}
        else:
            wf["2"] = {"class_type": "MiniMaxH3SigmaShift", "inputs": {"model": ["1", 0], "shift_video": 12.0, "shift_audio": 3.0}}

        if use_turbo:
            # LoraLoader 接在 SigmaShift 输出后，同时修改 model 和 clip
            wf["14"] = {"class_type": "LoraLoader", "inputs": {
                "model": ["2", 0], "clip": ["3", 0],
                "lora_name": LORA_TURBO, "strength_model": 1.0, "strength_clip": 0.0,
            }}
            # SigmaShift 用 Lora 处理后的 model (已由 sage 补丁后的 model 输入)
            wf["2"] = {"class_type": "MiniMaxH3SigmaShift", "inputs": {"model": ["15" if use_sage else "1", 0], "shift_video": 12.0, "shift_audio": 3.0}}
            # H3 节点的 clip 用 Lora 处理后的 clip
            wf["6"]["inputs"]["clip"] = ["14", 1]
            # BasicGuider/SamplerCustom 用 Lora 处理后的 model
            wf["7"]["inputs"]["model"] = ["14", 0]
            wf["9"]["inputs"]["model"] = ["14", 0]
            wf["10"]["inputs"]["model"] = ["14", 0]
        else:
            wf["7"]["inputs"]["model"] = ["2", 0]
            wf["9"]["inputs"]["model"] = ["2", 0]
            wf["10"]["inputs"]["model"] = ["2", 0]

        return wf

    @staticmethod
    def _align_length(seconds):
        """帧数对齐 17k+5 网格 (H3 模型约束)"""
        length = int(seconds * 24)
        length = ((length - 5) // 17) * 17 + 5
        if length < 22:
            length = 22
        return length

    def generate(self, prompt, width=864, height=480, seconds=5, seed=0,
                 steps=10, cfg=4.0, poll_interval=10, max_wait=3600,
                 use_turbo=True, use_sage=True, clip_name=None) -> str:
        if not self.health():
            raise RuntimeError("ComfyUI 未运行! 请先启动 D:\\AI\\start_comfyui.bat")

        length = self._align_length(seconds)

        workflow = self._t2v_workflow(prompt, width, height, length, seed, steps, cfg,
                                              use_turbo=use_turbo, use_sage=use_sage,
                                              clip_name=clip_name)
        print(f"[H3] 提交: {seconds}s @ {width}x{height} ({length}帧), steps={steps}")
        resp = self._post("/prompt", {"prompt": workflow})
        prompt_id = resp.get("prompt_id")
        if not prompt_id:
            raise RuntimeError(f"提交失败: {resp.get('error', resp)}")
        print(f"[H3] 任务: {prompt_id}")

        start = time.time()
        while time.time() - start < max_wait:
            time.sleep(poll_interval)
            result = self._check_result(prompt_id)
            if result is not None:
                return result
        raise TimeoutError(f"生成超时 ({max_wait}s)")

    def _check_result(self, prompt_id):
        """检查任务结果，完成返回下载路径，否则 None"""
        hist = self._get(f"/history/{prompt_id}")
        if prompt_id not in hist:
            return None
        h = hist[prompt_id]
        st = h.get("status", {})
        if st.get("status_str") == "error":
            for m in st.get("messages", []):
                if m[0] == "execution_error":
                    raise RuntimeError(f"生成失败: {m[1].get('exception_message', '')[:200]}")
        outs = h.get("outputs", {})
        for nid, out in outs.items():
            # SaveVideo 输出可能是 gifs/images/video 键
            for key in ("gifs", "video", "images"):
                videos = out.get(key) or []
                if videos:
                    for v in videos:
                        fname = v.get("filename")
                        if fname and fname.lower().endswith((".mp4", ".webm", ".mov")):
                            return self._download(fname, v.get("subfolder", ""), v.get("type", "output"))
        # 扫描所有输出节点
        for nid, out in outs.items():
            if isinstance(out, dict):
                for key, val in out.items():
                    if isinstance(val, list) and val and isinstance(val[0], dict) and "filename" in val[0]:
                        fname = val[0]["filename"]
                        if fname.lower().endswith((".mp4", ".webm", ".mov")):
                            return self._download(fname, val[0].get("subfolder", ""), val[0].get("type", "output"))
        return None

    def generate_batch(self, prompts, width=864, height=480, seconds=5,
                       steps=4, cfg=4.0, poll_interval=30, max_wait=7200,
                       use_turbo=True, use_sage=True, clip_name=None,
                       state_file=None) -> list:
        """
        批量生成：一次性提交多个镜头到 ComfyUI 队列（模型常驻）。
        支持断点续传：state_file 记录每个镜头的 prompt_id 和完成状态。

        Args:
            prompts: 镜头 prompt 列表
            state_file: 状态文件路径（用于断点续传），None 则不持久化
        Returns:
            每个镜头下载后的本地路径列表（失败项为 None）
        """
        if not self.health():
            raise RuntimeError("ComfyUI 未运行! 请先启动 D:\\AI\\start_comfyui.bat")

        # 加载已有状态（断点续传）
        state = {"ids": [], "results": {}}
        if state_file and os.path.exists(state_file):
            try:
                state = json.load(open(state_file, encoding="utf-8"))
                log_state = f", 恢复 {len(state.get('results', {}))} 个已完成镜头"
            except Exception:
                log_state = ""
        else:
            log_state = ""

        print(f"[H3] 批量生成 {len(prompts)} 个镜头{log_state}")

        ids = state.get("ids", [])
        results = state.get("results", {})

        # 提交缺失的镜头
        for i, prompt in enumerate(prompts):
            if i in results or (i < len(ids) and ids[i] is None and str(i) in results):
                continue
            if i < len(ids) and ids[i]:
                continue  # 已提交
            length = self._align_length(seconds)
            wf = self._t2v_workflow(prompt, width, height, length, i, steps, cfg,
                                    use_turbo=use_turbo, use_sage=use_sage,
                                    clip_name=clip_name)
            resp = self._post("/prompt", {"prompt": wf})
            pid = resp.get("prompt_id")
            ids.append(pid if pid else None)
            if pid:
                print(f"[H3] 提交 {i+1}/{len(prompts)}: {pid}")
            else:
                print(f"[H3] 提交 {i+1} 失败: {resp.get('error', resp)}")
            if state_file:
                state["ids"] = ids
                state["results"] = results
                json.dump(state, open(state_file, "w", encoding="utf-8"), ensure_ascii=False)

        # 等待所有完成
        start = time.time()
        pending = {i: pid for i, pid in enumerate(ids) if pid and str(i) not in results}
        while pending and time.time() - start < max_wait:
            time.sleep(poll_interval)
            done = []
            for i, pid in pending.items():
                try:
                    r = self._check_result(pid)
                    if r is not None:
                        results[str(i)] = r
                        done.append(i)
                        print(f"[H3] 镜头 {i+1} 完成: {r}")
                        if state_file:
                            state["results"] = results
                            json.dump(state, open(state_file, "w", encoding="utf-8"), ensure_ascii=False)
                except Exception as e:
                    print(f"[H3] 镜头 {i+1} 失败: {e}")
                    results[str(i)] = None
                    done.append(i)
                    if state_file:
                        state["results"] = results
                        json.dump(state, open(state_file, "w", encoding="utf-8"), ensure_ascii=False)
            for i in done:
                del pending[i]
        for i in pending:
            print(f"[H3] 镜头 {i+1} 超时未完成")

        # 按顺序返回
        ordered = []
        for i in range(len(prompts)):
            r = results.get(str(i))
            ordered.append(r if r else None)
        return [r for r in ordered if r]

    def _download(self, filename, subfolder="", ftype="output"):
        params = urllib.parse.urlencode({"filename": filename, "subfolder": subfolder, "type": ftype})
        out_dir = os.path.join(ROOT, "data", "videos")
        os.makedirs(out_dir, exist_ok=True)
        dest = os.path.join(out_dir, filename)
        urllib.request.urlretrieve(f"{self.server_url}/view?{params}", dest)
        print(f"[H3] 视频保存: {dest}")
        return dest


if __name__ == "__main__":
    c = H3Client()
    print(f"ComfyUI: {c.health()}")