"""
混合方案：browser-use 启动浏览器（带反检测、持久化配置）
Playwright 直接操作页面（不用 AI Agent，秒级完成）
"""
import sys, asyncio, json, os, re
sys.path.insert(0, ".")
os.environ.setdefault("CREWAI_DISABLE_TRACING", "true")

from browser_use import Browser
from core.acquisition.normalizer import parse_price_range, parse_sales
from core.acquisition.sources.base import NormalizedProduct
from core.database.db import Database
from core.acquisition.dedup import Deduplicator, clear_cache
from urllib.parse import quote

KEYWORD = sys.argv[1] if len(sys.argv) > 1 else "蓝牙耳机"

async def main():
    print("启动浏览器（带反检测扩展 + 持久化配置）...")
    
    # 使用 browser-use 启动浏览器（带 uBlock 等反检测扩展）
    browser = Browser(
        headless=False,
        user_data_dir="data/browser_profile",
    )
    
    # 获取浏览器页面
    page = await browser.get_current_page()
    print(f"页面已就绪")
    
    # 访问 1688
    print("打开 1688...")
    await page.goto("https://www.1688.com", wait_until="domcontentloaded", timeout=30000)
    await asyncio.sleep(2)
    
    # 检查是否需要登录
    current_url = page.url
    if "login" in current_url.lower():
        print("=" * 50)
        print("1688 未登录，请在浏览器中登录")
        print("登录后脚本自动继续（等 60 秒）")
        print("=" * 50)
        await asyncio.sleep(60)
    
    # 直接跳转到搜索结果页
    print(f"搜索: {KEYWORD}")
    search_url = f"https://s.1688.com/selloffer/offer_search.htm?keywords={quote(KEYWORD)}"
    await page.goto(search_url, wait_until="domcontentloaded", timeout=30000)
    await asyncio.sleep(4)
    
    # 检查是否被拦截
    if "captcha" in page.url.lower() or "login" in page.url.lower():
        print(f"被拦截: {page.url[:60]}")
        print("正在使用真实 Chrome 浏览器，尝试等待...")
        await asyncio.sleep(5)
        # 再次尝试
        await page.goto(search_url, wait_until="domcontentloaded", timeout=30000)
        await asyncio.sleep(4)
    
    # 用 JS 提取数据
    print("提取商品数据...")
    data = await page.evaluate("""() => {
        const items = [];
        const seen = new Set();
        // 找商品卡片
        const selectors = [
            'div[class*="offer-list"]',
            'div[class*="sm-offer"]',
            'div[class*="item-main"]',
            'div[class*="offer-item"]',
            'div[class*="card"]',
            'li[class*="offer"]',
        ];
        let cards = [];
        for (const sel of selectors) {
            const found = document.querySelectorAll(sel);
            if (found.length > 0) { cards = found; break; }
        }
        if (cards.length === 0) {
            // 兜底：所有含 offer 链接的 a 标签
            document.querySelectorAll('a[href*="/offer/"]').forEach(a => {
                const card = a.closest('div, li') || a.parentElement;
                const titleEl = a.querySelector('[class*="title"], [class*="name"]') || a;
                const priceEl = card ? card.querySelector('[class*="price"]') : null;
                const salesEl = card ? card.querySelector('[class*="sale"], [class*="deal"], [class*="order"], [class*="sold"]') : null;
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
            if (title && title.length > 4 && !seen.has(linkEl ? linkEl.href : '')) {
                if (linkEl) seen.add(linkEl.href);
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
    
    print(f"提取到 {len(data)} 个商品\n")
    
    if not data:
        # 打印页面信息帮助调试
        print(f"当前URL: {page.url}")
        print(f"页面标题: {await page.title()}")
        body_text = await page.evaluate("document.body ? document.body.innerText.substring(0, 200) : 'no body'")
        print(f"页面内容: {body_text[:200]}")
        await browser.close()
        return
    
    # 入库
    clear_cache()
    db = Database()
    db.init()
    dedup = Deduplicator(db_conn=db.connect())
    task_id = db.start_task("1688_hybrid", KEYWORD)
    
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
    print(f"\n入库完成! 下一步: python scripts/start_assistant.py now")
    
    await browser.close()

asyncio.run(main())
