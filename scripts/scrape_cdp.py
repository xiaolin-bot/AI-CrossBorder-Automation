"""通过 CDP 连接真实 Chrome 采集 1688"""
import sys, asyncio, json, os, re
sys.path.insert(0, ".")
os.environ.setdefault("CREWAI_DISABLE_TRACING", "true")

from playwright.async_api import async_playwright
from core.acquisition.normalizer import parse_price_range, parse_sales
from core.acquisition.sources.base import NormalizedProduct
from core.database.db import Database
from core.acquisition.dedup import Deduplicator, clear_cache
from urllib.parse import quote

KEYWORD = sys.argv[1] if len(sys.argv) > 1 else "蓝牙耳机"

async def main():
    async with async_playwright() as p:
        # 连到你的真实 Chrome
        print("连接你的 Chrome...")
        browser = await p.chromium.connect_over_cdp("http://localhost:9222")
        
        # 用默认页面
        context = browser.contexts[0]
        page = context.pages[0]

        print(f"当前页面: {await page.title()}")
        
        # 打开 1688 搜索页
        search_url = f"https://s.1688.com/selloffer/offer_search.htm?keywords={quote(KEYWORD)}"
        print(f"搜索: {KEYWORD}")
        await page.goto(search_url, wait_until="domcontentloaded", timeout=30000)
        await asyncio.sleep(3)

        # 检查是否有验证码
        if "captcha" in page.url.lower():
            print("遇到验证码，请在浏览器中完成验证")
            await asyncio.sleep(30)

        # 提取数据
        print("提取商品数据...")
        data = await page.evaluate("""() => {
            const items = [];
            const seen = new Set();
            // 找所有商品链接
            document.querySelectorAll('a[href*="/offer/"]').forEach(a => {
                const card = a.closest('div,li') || a.parentElement;
                const titleEl = a.querySelector('[class*="title"],[class*="name"]') || a;
                const priceEl = card ? card.querySelector('[class*="price"]') : null;
                const salesEl = card ? card.querySelector('[class*="sale"],[class*="deal"],[class*="order"],[class*="sold"]') : null;
                const title = (titleEl.textContent || titleEl.innerText || '').trim();
                if (title && title.length > 4 && !seen.has(a.href)) {
                    seen.add(a.href);
                    items.push({
                        title: title.substring(0,120),
                        price: priceEl ? (priceEl.textContent||priceEl.innerText||'').trim().replace(/\\s+/g,' ') : '',
                        sales: salesEl ? (salesEl.textContent||salesEl.innerText||'').trim() : '',
                        url: a.href || '',
                    });
                }
            });
            return items;
        }""")

        if not data:
            print("未提取到商品")
            print(f"URL: {page.url}")
            return

        print(f"提取到 {len(data)} 个商品\n")

        # 入库
        clear_cache()
        db = Database(); db.init()
        dedup = Deduplicator(db_conn=db.connect())
        tid = db.start_task("1688_cdp", KEYWORD)

        for i, item in enumerate(data[:5]):
            title = item.get("title","").strip()
            if not title or len(title)<4: continue
            price_raw = item.get("price","").replace(" ","")
            pmn, pmx, cur = parse_price_range(price_raw)
            url = item.get("url","")
            pid = re.search(r'/offer/(\d+)',url).group(1) if re.search(r'/offer/(\d+)',url) else ""
            p = NormalizedProduct(source_platform="1688",source_product_id=pid,source_url=url,title=title,price_min=pmn,price_max=pmx,currency=cur,monthly_sales=parse_sales(item.get("sales","")),raw_data=item)
            print(f"  [{i+1}] {title[:50]}")
            print(f"       价格: {pmn}-{pmx} {cur}  销量: {p.monthly_sales}")
            if not dedup.is_duplicate(p)[0]:
                sid = db.save_normalized_product(tid, p); dedup.mark_as_seen(p)
                print(f"       -> 入库 ID={sid}")
            else:
                print(f"       -> 重复跳过")
        db.complete_task(tid, scanned=len(data[:5]), selected=len(data[:5]))
        print(f"\n入库完成! 下一步: python scripts/start_assistant.py now")

asyncio.run(main())
