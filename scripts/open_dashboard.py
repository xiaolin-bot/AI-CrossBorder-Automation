"""生成并打开仪表盘 HTML"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core.dashboard.html_report import generate_html_report
p = generate_html_report()
# 转换为绝对路径，确保 os.startfile 能找到
abs_path = os.path.abspath(p)
os.startfile(abs_path)
