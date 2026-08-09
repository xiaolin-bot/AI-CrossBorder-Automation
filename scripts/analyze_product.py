"""
1688 商品爆款评分工具

用法:
  python scripts/analyze_product.py <1688_url>
  python scripts/analyze_product.py --url https://detail.1688.com/...

流程:
  1. browser-use 打开 1688 商品页，提取数据
  2. crewAI ScoringCrew 五维度评分
  3. 输出爆款评分报告
"""

import asyncio
import json
import sys
import os

# 确保能找到 core 模块
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.acquisition.browser_agent import ProductBrowserAgent
from core.analysis.scorer import ScoringCrew


def print_report(report):
    """打印格式化的评分报告"""
    verdict_icon = "✅" if "测试" in report.verdict else "⛔"
    
    print("\n" + "=" * 60)
    print(f"  1688 商品爆款评分报告")
    print("=" * 60)
    print(f"\n商品: {report.product_name}")
    print(f"\n评分: {report.total_score}")
    print(f"建议: {verdict_icon} {report.verdict} — {report.verdict_reason}")
    
    print(f"\n{'─' * 40}")
    print("  五维度评分")
    print(f"{'─' * 40}")
    
    dims = [
        ("📈 市场需求", report.market_demand),
        ("⚔️ 竞争程度", report.competition),
        ("💰 利润空间", report.profit_margin),
        ("🌍 海外适配度", report.overseas_fit),
        ("🎨 视觉传播能力", report.visual_appeal),
    ]
    
    for name, dim in dims:
        bar = "█" * (dim.score // 10) + "░" * (10 - dim.score // 10)
        print(f"\n{name}")
        print(f"   {bar}  {dim.score}/100")
        print(f"   └ {dim.reason}")
    
    print(f"\n{'─' * 40}")
    print("  优势")
    print(f"{'─' * 40}")
    for i, adv in enumerate(report.advantages, 1):
        print(f"  {i}. {adv}")
    
    print(f"\n{'─' * 40}")
    print("  风险")
    print(f"{'─' * 40}")
    for i, risk in enumerate(report.risks, 1):
        print(f"  {i}. {risk}")
    
    print("\n" + "=" * 60 + "\n")


async def analyze(url: str):
    """完整分析流程"""
    print(f"\n正在打开商品页: {url}")
    
    # Step 1: browser-use 采集
    browser = ProductBrowserAgent()
    try:
        raw_data = await browser.get_product_detail(url)
        print(f"✅ 商品数据采集完成")
        # 打印采集到的关键信息
        if isinstance(raw_data, list) and len(raw_data) > 0:
            item = raw_data[0]
            title = item.get("title", item.get("商品标题", "未知"))
            print(f"   标题: {title}")
        elif isinstance(raw_data, dict):
            print(f"   标题: {raw_data.get('title', '未知')}")
    except Exception as e:
        print(f"❌ 采集失败: {e}")
        print("   使用模拟数据进行评分演示...")
        raw_data = [{"title": "示例商品", "raw": f"URL: {url}"}]
    
    # Step 2: crewAI 评分
    print(f"\nAI 爆款评分分析中...")
    scorer = ScoringCrew(verbose=False)
    product_text = json.dumps(raw_data, ensure_ascii=False, indent=2)
    report = scorer.run(product_text)
    
    # Step 3: 输出报告
    print_report(report)
    
    await browser.close()
    return report


def main():
    import argparse
    parser = argparse.ArgumentParser(description="1688 商品爆款评分工具")
    parser.add_argument("--url", "-u", help="1688 商品链接")
    parser.add_argument("--file", "-f", help="从 JSON 文件读取商品数据")
    args = parser.parse_args()
    
    if args.url:
        asyncio.run(analyze(args.url))
    elif args.file:
        with open(args.file, "r", encoding="utf-8") as f:
            data = f.read()
        print(f"从文件加载数据: {args.file}")
        scorer = ScoringCrew(verbose=True)
        report = scorer.run(data)
        print_report(report)
    else:
        # 交互模式
        url = input("请输入 1688 商品链接: ").strip()
        if url:
            asyncio.run(analyze(url))
        else:
            print("请提供 --url 参数或输入商品链接")
            sys.exit(1)


if __name__ == "__main__":
    main()
