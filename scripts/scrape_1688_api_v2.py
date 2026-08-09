"""
1688 采集 v2 - 基于 search1688api（无需浏览器）
"""
import sys, json, os, re
sys.path.insert(0, ".")

from search1688api import Sync1688Session
from core.acquisition.normalizer import parse_price_range, parse_sales
from core.acquisition.sources.base import NormalizedProduct
from core.database.db import Database
from core.acquisition.dedup import Deduplicator, clear_cache

KEYWORD = sys.argv[1] if len(sys.argv) > 1 else "蓝牙耳机"


def search_1688(keyword: str, max_results: int = 10):
    """用 search1688api 搜索商品，返回标准化列表"""
    session = Sync1688Session()
    session.start()
    raw_results = session.search_by_text(keyword)
    session.close()

    if not raw_results:
        return []

    products = []
    for item in raw_results[:max_results]:
        data = item.get("data", {})
        if not data or not data.get("title"):
            continue

        # 解析标题（去掉 HTML 标签）
        title = re.sub(r'<[^>]+>', '', data["title"]).strip()

        # 解析价格
        price_info = data.get("priceInfo", {})
        price_raw = price_info.get("price", "0") if isinstance(price_info, dict) else str(price_info)
        price_min, price_max, currency = parse_price_range(price_raw)

        # 解析销量
        sales_raw = data.get("bookedCount", 0) or data.get("saleQuantity", 0)

        # 链接
        link_url = data.get("linkUrl", "")
        offer_id = str(data.get("offerId", ""))

        # 图片
        image_url = data.get("offerPicUrl", "") or data.get("odPicUrl", "")

        # 供应商
        supplier = data.get("loginId", "") or data.get("memberId", "")
        city = data.get("city", "")

        p = NormalizedProduct(
            source_platform="1688",
            source_product_id=offer_id,
            source_url=link_url if link_url.startswith("http") else f"https://detail.1688.com/offer/{offer_id}.html",
            title=title,
            price_min=price_min,
            price_max=price_max,
            currency=currency,
            monthly_sales=int(sales_raw) if sales_raw else None,
            supplier_name=supplier,
            image_urls=[image_url] if image_url else [],
            raw_data=data,
        )
        products.append(p)

    return products


def main():
    print(f"1688 搜索: {KEYWORD}")
    print()

    products = search_1688(KEYWORD, max_results=10)

    if not products:
        print("未搜索到商品")
        return

    print(f"搜索到 {len(products)} 个商品\n")

    # 入库
    clear_cache()
    db = Database()
    db.init()
    dedup = Deduplicator(db_conn=db.connect())
    task_id = db.start_task("1688_api_v2", KEYWORD)

    for i, p in enumerate(products[:5]):
        print(f"[{i+1}] {p.title[:50]}")
        print(f"    价格: {p.price_min}-{p.price_max} {p.currency}")
        print(f"    销量: {p.monthly_sales}")
        print(f"    供应商: {p.supplier_name[:20]}")
        print(f"    URL: {p.source_url[:60]}")

        if not dedup.is_duplicate(p)[0]:
            sid = db.save_normalized_product(task_id, p)
            dedup.mark_as_seen(p)
            print(f"    -> 入库 ID={sid}")
        else:
            print(f"    -> 重复跳过")

    db.complete_task(task_id, scanned=len(products[:5]), selected=len(products[:5]))
    print(f"\n入库完成! 下一步: python scripts/start_assistant.py now")


if __name__ == "__main__":
    main()
