"""检查仪表盘数据和文件"""
import os, sys, httpx
sys.path.insert(0, ".")

# 检查 API
try:
    r = httpx.get("http://localhost:8088/api/stats", timeout=5)
    print(f"API /api/stats: {r.status_code}")
    if r.status_code == 200:
        d = r.json()
        print(f"  OK: {d['stats']['pending_review']} pending")
    else:
        print(f"  FAIL: {r.text[:100]}")
except Exception as e:
    print(f"API ERROR: {e}")

# 检查 HTML 文件
html_path = "data/reports/dashboard_live.html"
print(f"\nHTML file: {html_path}")
print(f"  Exists: {os.path.exists(html_path)}")
if os.path.exists(html_path):
    print(f"  Size: {os.path.getsize(html_path)} bytes")
    with open(html_path, "r", encoding="utf-8") as f:
        content = f.read()
    # 检查关键元素
    for keyword in ["refresh()", "/api/stats", "/api/pending", "待人工审核", "reviewList"]:
        if keyword in content:
            print(f"  Contains '{keyword}': YES")
        else:
            print(f"  Contains '{keyword}': NO - 缺失!")
