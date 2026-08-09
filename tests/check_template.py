"""检查模板变量是否全部替换"""
import re, sys
path = sys.argv[1]
with open(path, "r", encoding="utf-8") as f:
    html = f.read()

unsub = re.findall(r'\$[a-zA-Z_]+', html)
if unsub:
    print(f"未替换的模板变量: {unsub}")
else:
    print("所有模板变量已正确替换 ✓")

# 检查数字是否正确渲染
for label in ["累计采集", "已发布", "待人工审核", "赢家"]:
    idx = html.find(label)
    if idx > 0:
        snippet = html[max(0,idx-60):idx]
        nums = re.findall(r'\d+', snippet)
        print(f"  {label}: ...{nums[-1] if nums else '?'}...")
    else:
        print(f"  {label}: 未找到")
