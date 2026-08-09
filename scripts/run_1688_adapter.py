"""
用 browser-use 的浏览器 + Playwright 直接采集（不走 AI Agent）
"""
import sys, asyncio, json, os, re
sys.path.insert(0, ".")
os.environ.setdefault("CREWAI_DISABLE_TRACING", "true")

from urllib.parse import quote
from browser_use import Browser
from core.acquisition.normalizer import parse_price_range, parse_sales
from core.acquisition.sources.base import NormalizedProduct
from core.database.db import Database
from core.acquisition.dedup import Deduplicator, clear_cache

KEYWORD = sys.argv[1] if len(sys.argv) > 1 else "蓝牙耳机"


async def extract_1688(browser: Browser, keyword: str, max_results: int = 5):
    """用 Playwright 直接在后台提取 1688 数据"""
    # 获取 browser-use 底层的 Playwright 页面
    session = browser.session
    if hasattr(session, 'current_page'):
        cp = session.current_page
        page = await cp() if asyncio.iscoroutinefunction(cp) else cp
    else:
        page = await session.page() if hasattr(session, 'page') else None
    
    if page is None:
        raise RuntimeError("无法获取浏览器页面")

    # 先打开 1688
    await page.goto("https://www.1688.com", wait_until="domcontentloaded", timeout=30000)
    await asyncio.sleep(2)

    # 输入搜索关键词
    search_input = page.locator("input[name=keywords], input[id=alisearch-input]")
    await search_input.wait_for(timeout=10000)
    await search_input.fill("")
    await asyncio.sleep(0.5)
    await search_input.fill(keyword)
    await asyncio.sleep(1)

    # 按回车搜索
    await page.keyboard.press("Enter")
    await asyncio.sleep(4)

    # 切换到新开的标签页
    try:
        pages = page.context.pages
        if len(pages) > 1:
            page = pages[-1]
            await asyncio.sleep(2)
    except:
        pass

    # 用 JS 提取数据
    data = await page.evaluate("""() => {
        const items = []; const seen = new Set();
        var links = document.querySelectorAll('a[href*="/offer/"]');
        links.forEach(function(a) {
            var card = a.closest('div,li') || a.parentElement;
            var titleEl = a.querySelector('[class*="title"],[class*="name"]') || a;
            var priceEl = card ? card.querySelector('[class*="price"]') : null;
            var salesEl = card ? card.querySelector('[class*="sale"],[class*="deal"],[class*="order"]') : null;
            var imgEl = card ? card.querySelector('img') : null;
            var title = (titleEl.textContent || titleEl.innerText || '').trim();
            if (title && title.length > 4 && !seen.has(a.href)) {
                seen.add(a.href);
                items.push({
                    title: title.substring(0,120),
                    price: priceEl ? (priceEl.textContent||priceEl.innerText||'').trim().replace(/\\s+/g,' ') : '',
                    sales: salesEl ? (salesEl.textContent||salesEl.innerText||'').trim() : '',
                    url: a.href || '',
                    image_url: imgEl ? imgEl.src : '',
                });
            }
        });
        return items;
    }""")

    return data[:max_results]


async def main():
    print(f"启动浏览器（后台无头模式）...")

    browser = Browser(
        headless=True,
        user_data_dir="data/browser_profile",
    )

    # 等浏览器初始化
    await asyncio.sleep(2)

    print(f"搜索 1688: {KEYWORD}")
    products = await extract_1688(browser, KEYWORD, max_results=5)
    await browser.close()

    if not products:
        print("未采集到商品数据")
        return

    print(f"\n采集成功! {len(products)} 个商品\n")

    # 入库
    clear_cache()
    db = Database()
    db.init()
    dedup = Deduplicator(db_conn=db.connect())
    tid = db.start_task("1688_direct", KEYWORD)

    for i, item in enumerate(products):
        title = item.get("title", "").strip()
        if not title or len(title) < 4:
            continue
        price_raw = item.get("price", "").replace("¥", "").replace("￥", "").replace(" ", "")
        pmn, pmx, cur = parse_price_range(price_raw)
        url = item.get("url", "")
        pid = re.search(r'/offer/(\d+)', url).group(1) if re.search(r'/offer/(\d+)', url) else ""

        p = NormalizedProduct(
            source_platform="1688",
            source_product_id=pid,
            source_url=url,
            title=title,
            price_min=pmn, price_max=pmx, currency=cur,
            monthly_sales=parse_sales(item.get("sales", "")),
            raw_data=item,
        )
        print(f"  [{i+1}] {title[:50]}")
        print(f"       价格: {pmn}-{pmx} {cur}  销量: {p.monthly_sales}")

        if not dedup.is_duplicate(p)[0]:
            sid = db.save_normalized_product(tid, p)
            dedup.mark_as_seen(p)
            print(f"       -> 入库 ID={sid}")
        else:
            print(f"       -> 重复跳过")

    db.complete_task(tid, scanned=len(products), selected=len(products))
    print(f"\n入库完成! 下一步: python scripts/start_assistant.py now")


if __name__ == "__main__":
    asyncio.run(main())
