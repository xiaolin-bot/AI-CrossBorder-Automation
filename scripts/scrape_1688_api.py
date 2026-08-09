"""
1688 搜索 API 直接调用（不走浏览器）
"""
import sys, json, re, os
sys.path.insert(0, ".")

import httpx
from core.acquisition.normalizer import parse_price_range, parse_sales
from core.acquisition.sources.base import NormalizedProduct
from core.database.db import Database
from core.acquisition.dedup import Deduplicator, clear_cache

KEYWORD = sys.argv[1] if len(sys.argv) > 1 else "蓝牙耳机"

def search_1688_api(keyword: str, page: int = 1):
    """调用 1688 搜索 API"""
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "zh-CN,zh;q=0.9",
        "Referer": "https://www.1688.com/",
    }
    
    # 用 1688 的公开搜索页
    url = f"https://s.1688.com/selloffer/offer_search.htm?keywords={keyword}&pageNum={page}"
    
    resp = httpx.get(url, headers=headers, follow_redirects=True, timeout=30)
    
    if resp.status_code != 200:
        print(f"HTTP {resp.status_code}")
        return []
    
    html = resp.text
    
    # 从 HTML 中提取商品数据
    products = []
    
    # 方法1: 找 JSON 数据块（1688 会在页面中嵌入 offerList）
    # 尝试匹配 window._data_ 或类似结构
    json_patterns = [
        r'window\._data_\s*=\s*({.*?});',
        r'"offerList"\s*:\s*\[(.*?)\]',
        r'offerId["\']?\s*[:=]\s*["\']?(\d+)["\']?',
        r'"subject"\s*:\s*"([^"]+)"',
        r'"price"\s*:\s*"?([\d.]+)"?',
    ]
    
    # 方法2: 从 HTML 结构中提取
    # 找 offerId
    offer_ids = re.findall(r'offerId["\':\s]+(\d+)', html)
    # 找标题
    titles = re.findall(r'subject["\':\s]+"([^"]+)"', html)
    # 找价格
    prices = re.findall(r'"price"["\':\s]+"?([\d.]+)"?', html)
    # 找销量
    sales = re.findall(r'"saleQuantity"["\':\s]+"?(\d+)"?', html)
    # 找供应商
    suppliers = re.findall(r'"companyName"["\':\s]+"([^"]+)"', html)
    
    print(f"  offerId: {len(offer_ids)}, 标题: {len(titles)}, 价格: {len(prices)}, 销量: {len(sales)}, 供应商: {len(suppliers)}")
    
    n = min(10, len(offer_ids), len(titles))
    for i in range(n):
        p = {
            "offer_id": offer_ids[i] if i < len(offer_ids) else "",
            "title": titles[i] if i < len(titles) else "",
            "price": prices[i] if i < len(prices) else "0",
            "sales": sales[i] if i < len(sales) else "0",
            "supplier": suppliers[i] if i < len(suppliers) else "",
        }
        if p["offer_id"] and p["title"]:
            products.append(p)
    
    return products


def main():
    print(f"1688 API 搜索: {KEYWORD}")
    
    products = search_1688_api(KEYWORD)
    
    if not products:
        print("未提取到商品，尝试替换搜索词...")
        products = search_1688_api("蓝牙")
    
    if not products:
        print("仍然未提取到")
        return
    
    print(f"\n提取到 {len(products)} 个商品\n")
    
    clear_cache()
    db = Database()
    db.init()
    dedup = Deduplicator(db_conn=db.connect())
    task_id = db.start_task("1688_api", KEYWORD)
    
    for i, p in enumerate(products[:5]):
        pmn, pmx, cur = parse_price_range(p["price"])
        
        np = NormalizedProduct(
            source_platform="1688",
            source_product_id=p["offer_id"],
            source_url=f"https://detail.1688.com/offer/{p['offer_id']}.html" if p["offer_id"] else "",
            title=p["title"],
            price_min=pmn, price_max=pmx, currency=cur,
            monthly_sales=int(p["sales"]) if p["sales"].isdigit() else None,
            supplier_name=p.get("supplier", ""),
            raw_data=p,
        )
        
        print(f"  [{i+1}] {np.title[:50]}")
        print(f"       价格: {pmn}-{pmx} {cur}  销量: {np.monthly_sales}  供应商: {np.supplier_name[:20]}")
        
        if not dedup.is_duplicate(np)[0]:
            sid = db.save_normalized_product(task_id, np)
            dedup.mark_as_seen(np)
            print(f"       -> 入库 ID={sid}")
        else:
            print(f"       -> 重复跳过")
    
    db.complete_task(task_id, scanned=len(products[:5]), selected=len(products[:5]))
    print(f"\n入库完成! 运行 AI 分析: python scripts/start_assistant.py now")

if __name__ == "__main__":
    main()
