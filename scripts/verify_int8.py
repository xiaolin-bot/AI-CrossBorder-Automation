"""验证 int8 编码器结构"""
import struct, json, sys, os
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
path = r"D:\AI\ComfyUI\models\text_encoders\qwen3vl_32b_minimax_h3_int8_convrot.safetensors"
with open(path, "rb") as f:
    n = struct.unpack("<Q", f.read(8))[0]
    print(f"Header: {n} bytes")
    header = json.loads(f.read(n))
    print(f"Tensors: {len(header)}")
print(f"大小: {os.path.getsize(path)/1e9:.2f}GB")
print("✅ 结构完整" if len(header) > 100 else "❌ 异常")