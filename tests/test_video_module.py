"""单元测试: core/video 模块 (不依赖 GPU)"""
import sys, os, json, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.video.h3_client import H3Client


class TestH3Workflow(unittest.TestCase):
    def setUp(self):
        self.c = H3Client()

    def test_workflow_structure(self):
        """工作流节点数正确, 链路完整"""
        wf = self.c._t2v_workflow("test", 864, 480, 107, 0, steps=4, use_turbo=True, use_sage=True)
        self.assertGreaterEqual(len(wf), 15)
        # 关键节点存在
        classes = {v["class_type"] for v in wf.values()}
        self.assertIn("UNETLoader", classes)
        self.assertIn("MiniMaxH3ImageToVideo", classes)
        self.assertIn("SaveVideo", classes)
        self.assertIn("LoraLoader", classes)
        self.assertIn("MiniMaxH3MemoryEfficientSageAttentionPatch", classes)

    def test_sage_patch_chain(self):
        """Sage 补丁 → SigmaShift 链路正确"""
        wf = self.c._t2v_workflow("t", 864, 480, 107, 0, steps=4, use_turbo=False, use_sage=True)
        self.assertEqual(wf["2"]["inputs"]["model"], ["15", 0])  # SigmaShift 从 Sage 输出取
        self.assertEqual(wf["15"]["class_type"], "MiniMaxH3MemoryEfficientSageAttentionPatch")

    def test_no_sage(self):
        """关闭 Sage 时 SigmaShift 直接从 UNET 取"""
        wf = self.c._t2v_workflow("t", 864, 480, 107, 0, steps=4, use_turbo=False, use_sage=False)
        self.assertEqual(wf["2"]["inputs"]["model"], ["1", 0])
        self.assertNotIn("15", wf)

    def test_gguf_clip(self):
        """GGUF clip 用 CLIPLoaderGGUF 节点"""
        wf = self.c._t2v_workflow("t", 864, 480, 107, 0, steps=4, clip_name="test.gguf")
        self.assertEqual(wf["3"]["class_type"], "CLIPLoaderGGUF")

    def test_int8_clip(self):
        """int8 clip 用标准 CLIPLoader"""
        wf = self.c._t2v_workflow("t", 864, 480, 107, 0, steps=4, clip_name="test.safetensors")
        self.assertEqual(wf["3"]["class_type"], "CLIPLoader")

    def test_audio_chain(self):
        """音频解码链路存在: VAEDecodeAudio → CreateVideo.audio"""
        wf = self.c._t2v_workflow("t", 864, 480, 107, 0, steps=4)
        self.assertIn("17", wf)
        self.assertEqual(wf["17"]["class_type"], "VAEDecodeAudio")
        self.assertEqual(wf["12"]["inputs"].get("audio"), ["17", 0])

    def test_length_grid(self):
        """帧数对齐 17k+5 网格"""
        length = self.c._align_length(5)
        self.assertEqual((length - 5) % 17, 0)
        self.assertGreaterEqual(length, 22)

    def test_savevideo_params(self):
        """SaveVideo 完整参数"""
        wf = self.c._t2v_workflow("t", 864, 480, 107, 0, steps=4)
        sv = wf["13"]["inputs"]
        self.assertIn("codec", sv)
        self.assertIn("format", sv)


class TestMakeVideo(unittest.TestCase):
    def test_template_shots(self):
        """模板分镜可用, 无需 API"""
        import make_video
        shots = make_video._template_shots("手机支架", 20)
        self.assertGreaterEqual(len(shots), 2)
        for s in shots:
            self.assertIn("seconds", s)
            self.assertIn("prompt", s)

    def test_plan_shots_fallback(self):
        """plan_shots 无 API 时降级到模板"""
        import make_video
        # 临时清空环境变量确保走模板
        old = (os.environ.get("OLLAMA_BASE_URL"), os.environ.get("LLM_API_KEY"))
        os.environ.pop("OLLAMA_BASE_URL", None)
        os.environ.pop("LLM_API_KEY", None)
        shots = make_video.plan_shots("测试", 10)
        self.assertGreaterEqual(len(shots), 1)
        if old[0]: os.environ["OLLAMA_BASE_URL"] = old[0]
        if old[1]: os.environ["LLM_API_KEY"] = old[1]


if __name__ == "__main__":
    unittest.main(verbosity=2)