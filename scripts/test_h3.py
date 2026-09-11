"""测试 H3 工作流构造"""
import sys
sys.path.insert(0, ".")
from core.video.h3_client import H3Client

c = H3Client()
print("ComfyUI:", c.health())
wf = c._t2v_workflow("test", 864, 480, 101)
print("节点数:", len(wf))
for k, v in wf.items():
    print(f"  {k}: {v['class_type']}")