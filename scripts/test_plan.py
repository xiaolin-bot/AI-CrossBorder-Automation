"""测试 AI 分镜拆解"""
import sys, os, json
sys.path.insert(0, ".")
from dotenv import load_dotenv
load_dotenv(".env")
from scripts.make_video import plan_shots

shots = plan_shots("一分钟苹果风格手机支架商业广告，高端极简，白底产品展示，慢镜头旋转，专业打光", 60)
print(f"\n分镜数: {len(shots)}")
total = 0
for i, s in enumerate(shots):
    total += s["seconds"]
    print(f"\n[{i+1}] {s['seconds']}s")
    print(f"  {s['prompt'][:200]}")
print(f"\n总时长: {total}s")