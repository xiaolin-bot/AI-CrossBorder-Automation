"""
快速 1688 采集 - 直接用 Playwright，不走 browser-use LLM
登录态保存到 data/1688_cookies.json，下次自动复用
"""
import sys, asyncio, json, os, re
sys.path.insert(0, ".")
os.environ.setdefault("CREWAI_DISABLE_TRACING", "true")

from playwright.async_api import async_playwright
from core.acquisition.normalizer import parse_price_range, parse_sales
from core.acquisition.sources.base import NormalizedProduct
from core.database.db import Database
from core.acquisition.dedup import Deduplicator, clear_cache

COOKIE_FILE = "data/1688_cookies.json"
KEYWORD = sys.argv[1] if len(sys.argv) > 1 else "蓝牙耳机"

async def main():
    async with async_playwright() as p:
        # 连接到用户真实的 Chrome（而非启动新的 Chromium）
        browser = await p.chromium.connect_over_cdp("http://localhost:9222")
        print("已连接到你的 Chrome 浏览器")

        # 使用默认的 context（已有你的所有登录态）
        context = browser.contexts[0] if browser.contexts else await browser.new_context()
        page = context.pages[0] if context.pages else await context.new_page()

        # 检查 1688 是否已登录
        page_title = await page.title()
        page_url = page.url
        print(f"当前页面: {page_title[:50]}")
        
        if "login" in page_url.lower() or "login" in page_title.lower():
            print("=" * 50)
            print("1688 未登录，请在浏览器中登录")
            print("登录后按 Enter 继续...")
            print("=" * 50)
            await asyncio.sleep(120)
        
        print("开始采集...")

        # 直接跳到搜索结果页
        from urllib.parse import quote
        search_url = f"https://s.1688.com/selloffer/offer_search.htm?keywords={quote(KEYWORD)}"
        print(f"搜索: {KEYWORD}")
        await page.goto(search_url, wait_until="domcontentloaded", timeout=30000)
        await asyncio.sleep(4)

        # 用 JS 提取商品数据
        print("提取商品数据...")
        data = await page.evaluate("""() => {
            const items = [];
            const cards = document.querySelectorAll(
                'div[class*="offer-list-item"], div[class*="item-main"], ' +
                'div[class*="sm-offer"], div[class*="offer-card"], ' +
                'div[class*="Card"], li[class*="offer"]'
            );
            if (cards.length === 0) {
                const seen = new Set();
                document.querySelectorAll('a[href*="/offer/"]').forEach(a => {
                    const card = a.closest('div[class], li') || a.parentElement;
                    const titleEl = a.querySelector('[class*="title"], [class*="name"]') || a;
                    const priceEl = card ? card.querySelector('[class*="price"]') : null;
                    const salesEl = card ? card.querySelector('[class*="sale"], [class*="deal"], [class*="order"]') : null;
                    const title = (titleEl.textContent || titleEl.innerText || '').trim();
                    if (title && title.length > 4 && !seen.has(a.href)) {
                        seen.add(a.href);
                        items.push({
                            title: title.substring(0, 120),
                            price: priceEl ? (priceEl.textContent || priceEl.innerText || '').trim().replace(/\\s+/g, ' ') : '',
                            sales: salesEl ? (salesEl.textContent || salesEl.innerText || '').trim() : '',
                            url: a.href || '',
                        });
                    }
                });
                return items;
            }
            cards.forEach(card => {
                const titleEl = card.querySelector('[class*="title"], [class*="name"], a[href*="/offer/"]');
                const priceEl = card.querySelector('[class*="price"]');
                const salesEl = card.querySelector('[class*="sale"], [class*="deal"], [class*="order"], [class*="sold"]');
                const linkEl = card.querySelector('a[href*="/offer/"]');
                const title = titleEl ? (titleEl.textContent || titleEl.innerText || '').trim() : '';
                if (title && title.length > 4) {
                    items.push({
                        title: title.substring(0, 120),
                        price: priceEl ? (priceEl.textContent || priceEl.innerText || '').trim().replace(/\\s+/g, ' ') : '',
                        sales: salesEl ? (salesEl.textContent || salesEl.innerText || '').trim() : '',
                        url: linkEl ? linkEl.href : '',
                    });
                }
            });
            return items;
        }""")

        print("提取完成")
        # 不关闭用户浏览器

    # 处理数据
    if not data:
        print("未提取到商品")
        return

    print(f"\n提取到 {len(data)} 个商品:\n")

    # 入库
    clear_cache()
    db = Database()
    db.init()
    dedup = Deduplicator(db_conn=db.connect())
    task_id = db.start_task("1688_playwright", KEYWORD)

    for i, item in enumerate(data[:5]):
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
            sid = db.save_normalized_product(task_id, p)
            dedup.mark_as_seen(p)
            print(f"       -> 入库 ID={sid}")
        else:
            print(f"       -> 重复跳过")

    db.complete_task(task_id, scanned=len(data[:5]), selected=len(data[:5]))
    print(f"\n入库完成! 运行 AI 分析: python scripts/start_assistant.py now")

asyncio.run(main())
