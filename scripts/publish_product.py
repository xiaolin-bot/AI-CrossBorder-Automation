"""
商品发布工具 — AI 评分 → 人工确认 → 发布 Shopify

用法:
  python scripts/publish_product.py list             查看待审队列
  python scripts/publish_product.py view <id>        查看待审商品详情
  python scripts/publish_product.py publish <id>     发布到 Shopify
  python scripts/publish_product.py cancel <id>      取消发布
  python scripts/publish_product.py demo             用测试数据演示完整流程
"""

import sys, json, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.analysis.content_generator import ContentGenerationCrew
from core.analysis.scorer import ScoringCrew
from core.sync.shopify import PublishFlow, PendingQueue


def cmd_list():
    items = PublishFlow.list_pending()
    if not items:
        print("待审队列为空")
        return
    print(f"\n待审商品 ({len(items)}):")
    print(f"{'ID':<25} {'状态':<12} {'评分':<6} {'标题'}")
    print("-" * 80)
    for pid, p in items:
        title = p.title[:45] + "..." if len(p.title) > 45 else p.title
        print(f"{pid:<25} {p.status:<12} {p.score:<6} {title}")


def cmd_view(product_id: str):
    product = PublishFlow.review(product_id)
    if not product:
        print(f"未找到: {product_id}")
        return
    
    print(f"\n{'='*60}")
    print(f"  待审商品详情")
    print(f"{'='*60}")
    print(f"  ID:     {product_id}")
    print(f"  状态:   {product.status}")
    print(f"  来源:   {product.source_title or 'N/A'}")
    print(f"  评分:   {product.score}/100 ({product.verdict})")
    print(f"\n  Title:  {product.title}")
    print(f"\n  Bullet Points:")
    for i, bp in enumerate(product.bullet_points, 1):
        print(f"    {i}. {bp[:80]}...")
    print(f"\n  Tags:   {', '.join(product.tags[:5])}")
    print(f"  图片数: {len(product.image_urls)}")
    print(f"\n  待填字段:")
    print(f"    price=     # 售价 USD (必填)")
    print(f"    quantity=  # 初始库存 (必填)")
    print(f"    sku=       # SKU (可选)")
    print(f"{'='*60}\n")
    print(f"  确认发布: python scripts/publish_product.py publish {product_id} --price 29.99 --quantity 100")


def cmd_publish(product_id: str, price: float, quantity: int, **kwargs):
    # 安全检查
    if not price or price <= 0:
        print("错误: 必须填写售价 (--price)")
        return
    if quantity < 0:
        print("错误: 库存数量不能为负")
        return

    product = PublishFlow.review(product_id)
    if not product:
        print(f"错误: 待审商品不存在 {product_id}")
        return

    print(f"\n{'='*60}")
    print(f"  发布确认")
    print(f"{'='*60}")
    print(f"  商品: {product.title[:50]}")
    print(f"  售价: ${price:.2f}")
    print(f"  库存: {quantity}")
    if kwargs.get("sku"):
        print(f"  SKU:  {kwargs['sku']}")

    # 检查 Shopify 配置
    from core.config.settings import shopify
    if not shopify.SHOP_NAME or "your-store" in shopify.SHOP_NAME:
        print(f"\n  {'='*40}")
        print(f"  ⚠️  模拟模式: Shopify 未配置")
        print(f"  如需真实发布，请编辑 .env:")
        print(f"    SHOPIFY_SHOP_NAME=your-store.myshopify.com")
        print(f"    SHOPIFY_ACCESS_TOKEN=your_admin_api_token")
        print(f"  {'='*40}")
        print(f"\n  模拟发布成功 ✓")
        return

    # 真实发布
    try:
        result = PublishFlow.publish(
            product_id=product_id,
            price=price,
            inventory_quantity=quantity,
            sku=kwargs.get("sku", ""),
            category=kwargs.get("category", ""),
        )
        print(f"\n  发布成功! Shopify 商品 ID: {result['product']['id']}")
    except Exception as e:
        print(f"\n  发布失败: {e}")


def cmd_cancel(product_id: str):
    if PublishFlow.cancel(product_id):
        print(f"已取消发布: {product_id}")
    else:
        print(f"取消失败: {product_id}")


def cmd_demo():
    """完整流程演示：用测试数据跑 AI 分析 → 待审 → 人工确认"""
    import asyncio
    from core.analysis.models import ProductContent, ProductScoreReport, DimensionScore

    print("=" * 60)
    print("  完整流程演示")
    print("=" * 60)

    # Step 1: 加载测试数据
    test_file = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "test_product.json")
    if not os.path.exists(test_file):
        print("错误: 测试数据文件不存在")
        return
    data = json.load(open(test_file, "r", encoding="utf-8"))
    product_json = json.dumps(data, ensure_ascii=False, indent=2)

    print("\n[1/3] AI 爆款评分...")
    scorer = ScoringCrew(verbose=False)
    score_report = scorer.run(product_json)
    print(f"  评分: {score_report.total_score}/100 — {score_report.verdict}")

    print("\n[2/3] AI 生成英文商品内容...")
    gen = ContentGenerationCrew(verbose=False)
    content = gen.run(product_json)
    print(f"  标题: {content.product_title[:60]}...")

    print("\n[3/3] 存入待审队列...")
    product_id = PublishFlow.prepare(
        content=content,
        score_report=score_report,
        source_title=data.get("title", "测试商品"),
        image_urls=[],
    )
    print(f"  已保存: data/pending/{product_id}.json")

    # 打印预览
    cmd_view(product_id)

    print("\n  下一步:")
    print(f"    python scripts/publish_product.py view {product_id}")
    print(f"    python scripts/publish_product.py publish {product_id} --price 29.99 --quantity 100")


# ============================================================

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="商品发布工具")
    sub = parser.add_subparsers(dest="cmd")

    sub.add_parser("list", help="查看待审队列")
    sub.add_parser("demo", help="用测试数据演示完整流程")

    view_p = sub.add_parser("view", help="查看待审商品详情")
    view_p.add_argument("product_id")

    pub_p = sub.add_parser("publish", help="发布到 Shopify")
    pub_p.add_argument("product_id")
    pub_p.add_argument("--price", type=float, required=True)
    pub_p.add_argument("--quantity", type=int, default=0)
    pub_p.add_argument("--sku", default="")
    pub_p.add_argument("--category", default="")

    cancel_p = sub.add_parser("cancel", help="取消发布")
    cancel_p.add_argument("product_id")

    args = parser.parse_args()

    if args.cmd == "list":
        cmd_list()
    elif args.cmd == "view":
        cmd_view(args.product_id)
    elif args.cmd == "publish":
        cmd_publish(args.product_id, args.price, args.quantity, sku=args.sku, category=args.category)
    elif args.cmd == "cancel":
        cmd_cancel(args.product_id)
    elif args.cmd == "demo":
        cmd_demo()
    else:
        parser.print_help()
