"""检查仪表盘 HTML 质量问题"""
import sys, re

path = sys.argv[1] if len(sys.argv) > 1 else "data/reports/dashboard_20260721_204240.html"

with open(path, "rb") as f:
    raw = f.read()

html = raw.decode("utf-8")
issues = []

# 1. Check for replacement characters
if "\ufffd" in html:
    idx = html.index("\ufffd")
    issues.append(f"Replacement char at {idx}: ...{html[max(0,idx-30):idx+30]}...")

# 2. Check for double-braces in CSS/JS output
# These would appear if template escaping was wrong
for pattern in ["{{", "}}"]:
    if pattern in html:
        # Check if it's inside <style> or <script>
        style_idx = html.find(pattern)
        before = html[max(0,style_idx-50):style_idx]
        if "style" in before or "script" in before:
            issues.append(f"Double braces in style/script block at {style_idx}: ...{before[-20]}{pattern}...")

# 3. Check missing Chinese translations
english_leaks = []
for eng in ["Scanned", "Product", "Score", "Winner", "Loser", "Trend", "Pool", "Lifecycle", "Category", "Task", "Recent"]:
    if re.search(rf'\b{eng}\b', html):
        english_leaks.append(eng)
if english_leaks:
    issues.append(f"English text found: {english_leaks}")

# 4. Check Chart.js labels
for eng_label in ["Demand", "Competition", "Profit", "Overseas", "Visual"]:
    if eng_label in html:
        issues.append(f"Chart label still English: {eng_label}")

# 5. Check CSS syntax
if "body {" not in html and "body{{" not in html:
    issues.append("CSS body style missing")
    
# 6. Check meta charset
if 'charset="UTF-8"' not in html and 'charset="utf-8"' not in html:
    issues.append("Missing or wrong charset declaration")

# Print results
print(f"File size: {len(raw)} bytes")
print(f"中文汉字数: {len(re.findall(r'[\u4e00-\u9fff]', html))}")
print()
if issues:
    print(f"发现 {len(issues)} 个问题:")
    for i, issue in enumerate(issues, 1):
        print(f"  {i}. {issue}")
else:
    print("✅ 未发现问题，HTML 正确生成")
