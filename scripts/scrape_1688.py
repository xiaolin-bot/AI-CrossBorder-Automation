"""
直接用 Playwright 采集 1688 商品（不依赖 browser-use LLM 点按钮）
浏览器会弹出，如果需要登录请扫码
"""
import sys, asyncio, json, re
sys.path.insert(0, ".")
def log(msg): print(msg, flush=True)
from pathlib import Path

from playwright.async_api import async_playwright
from core.acquisition.normalizer import parse_price_range, parse_sales
from core.acquisition.sources.base import NormalizedProduct
from core.database.db import Database
from core.acquisition.dedup import Deduplicator, generate_title_fingerprint, clear_cache


async def scrape_1688(keyword: str, max_results: int = 5):
    """用 Playwright 直接打开 1688 搜索并提取商品"""
    products = []

    state_file = Path("data/1688_login_state.json")

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=False,
            args=["--disable-blink-features=AutomationControlled"],
        )

        # 如果有保存的登录状态，直接复用
        if state_file.exists():
            log("发现已保存的登录状态，尝试复用...")
            context = await browser.new_context(
                storage_state=str(state_file),
                viewport={"width": 1400, "height": 900},
                locale="zh-CN",
            )
        else:
            context = await browser.new_context(
                viewport={"width": 1400, "height": 900},
                locale="zh-CN",
            )

        page = await context.new_page()

        log(f"正在打开 1688.com...")
        try:
            await page.goto("https://www.1688.com", wait_until="domcontentloaded", timeout=45000)
        except Exception as e:
            log(f"  加载警告: {e}")
        await asyncio.sleep(3)

        # 等待用户登录
        if not state_file.exists():
            log("=" * 50)
            log("浏览器已打开，请在浏览器中登录 1688")
            log("有 120 秒时间登录，登录后脚本自动继续")
            log("=" * 50)
            for i in range(120):
                await asyncio.sleep(1)
                try:
                    logged_in = await page.locator('[class*="user"], a:has-text("我的阿里")').count()
                    if logged_in > 0 and i > 10:
                        log(f"检测到已登录! (等待 {i+1} 秒)")
                        break
                except:
                    pass
            await context.storage_state(path=str(state_file))
            log("登录状态已保存，下次无需重复登录")
        else:
            log("已恢复上次的登录状态")
        
        # 直接跳转到 1688 搜索结果页
        log("继续执行...")
        from urllib.parse import quote
        search_url = f"https://s.1688.com/selloffer/offer_search.htm?keywords={quote(keyword)}"
        log(f"跳转到搜索结果页...")
        await page.goto(search_url, wait_until="domcontentloaded", timeout=30000)
        await asyncio.sleep(4)

        # 提取商品数据
        log("提取商品数据...")
        data = await page.evaluate("""
            () => {
                const results = [];
                // 1688 搜索结果页的商品列表结构
                const items = document.querySelectorAll('.sm-offer-item, .offer-item-row, [class*="offer-card"], [class*="offerList"] [class*="item"], .list-item');
                if (items.length === 0) {
                    // 兜底：找所有包含 offer 详情链接的卡片
                    document.querySelectorAll('a[href*="detail.1688.com/offer"]').forEach(a => {
                        const card = a.closest('div[class]') || a.parentElement;
                        const titleEl = a.querySelector('[class*="title"], [class*="name"]') || a;
                        const priceEl = card ? card.querySelector('[class*="price"]') : null;
                        const salesEl = card ? card.querySelector('[class*="deal"], [class*="sale"], [class*="order"]') : null;
                        const title = (titleEl.textContent || titleEl.innerText || '').trim();
                        if (title && title.length > 4 && !results.find(r => r.url === a.href)) {
                            results.push({
                                title: title.substring(0, 120),
                                price: priceEl ? (priceEl.textContent || priceEl.innerText || '').trim().replace(/\\s+/g, ' ') : '',
                                sales: salesEl ? (salesEl.textContent || salesEl.innerText || '').trim() : '',
                                url: a.href,
                            });
                        }
                    });
                } else {
                    items.forEach(item => {
                        const titleEl = item.querySelector('[class*="title"], [class*="name"], a[href*="offer"]');
                        const priceEl = item.querySelector('[class*="price"]');
                        const salesEl = item.querySelector('[class*="deal"], [class*="sale"], [class*="order"]');
                        const linkEl = item.querySelector('a[href*="offer"]');
                        const title = titleEl ? (titleEl.textContent || titleEl.innerText || '').trim() : '';
                        if (title && title.length > 4) {
                            results.push({
                                title: title.substring(0, 120),
                                price: priceEl ? (priceEl.textContent || priceEl.innerText || '').trim().replace(/\\s+/g, ' ') : '',
                                sales: salesEl ? (salesEl.textContent || salesEl.innerText || '').trim() : '',
                                url: linkEl ? linkEl.href : '',
                            });
                        }
                    });
                }
                return results;
            }
        """)

        if data and len(data) > 0:
            for item in data[:max_results]:
                title = item.get("title", "").strip()
                if not title or len(title) < 4:
                    continue
                price_raw = item.get("price", "").replace("¥", "").replace("￥", "").replace(" ", "")
                price_min, price_max, currency = parse_price_range(price_raw)
                sales_raw = item.get("sales", "")
                url = item.get("url", "")
                pid = ""
                if url:
                    m = re.search(r'/offer/(\d+)', url)
                    if m:
                        pid = m.group(1)
                products.append(NormalizedProduct(
                    source_platform="1688",
                    source_product_id=pid,
                    source_url=url,
                    title=title,
                    price_min=price_min,
                    price_max=price_max,
                    currency=currency,
                    monthly_sales=parse_sales(sales_raw),
                    raw_data=item,
                ))
            log(f"  JS提取到 {len(products)} 个商品")
        else:
            log("  JS提取为空，从页面源码正则提取...")
            html = await page.content()
            # 寻找 JSON 数据块
            offer_pattern = re.compile(r'"offerId"\s*:\s*"(\d+)"')
            title_pattern = re.compile(r'"subject"\s*:\s*"([^"]+)"')
            price_pattern = re.compile(r'"price"\s*:\s*"?([\d.]+)"?')
            
            offer_ids = offer_pattern.findall(html)
            titles = title_pattern.findall(html)
            prices = price_pattern.findall(html)
            
            log(f"  找到 offerId: {len(offer_ids)}, 标题: {len(titles)}, 价格: {len(prices)}")
            
            for i in range(min(max_results, len(offer_ids))):
                p = NormalizedProduct(
                    source_platform="1688",
                    source_product_id=offer_ids[i] if i < len(offer_ids) else "",
                    source_url=f"https://detail.1688.com/offer/{offer_ids[i]}.html" if i < len(offer_ids) else "",
                    title=titles[i] if i < len(titles) else "",
                    price_min=float(prices[i]) if i < len(prices) else 0,
                    price_max=float(prices[i]) if i < len(prices) else 0,
                    currency="CNY",
                    raw_data={"source": "regex"},
                )
                if p.title and len(p.title) > 3:
                    products.append(p)
            log(f"  正则提取到 {len(products)} 个")

        await browser.close()

    return products[:max_results]


async def main():
    keyword = "蓝牙耳机" if len(sys.argv) < 2 else sys.argv[1]
    log(f"目标: 1688 搜索 '{keyword}'")
    log("")

    products = await scrape_1688(keyword, max_results=5)

    if not products:
        log("未采集到商品，请检查浏览器中的页面状态")
        return

    log(f"\n采集成功! {len(products)} 个商品")
    log("")

    # 入库
    clear_cache()
    db = Database()
    db.init()
    dedup = Deduplicator(db_conn=db.connect())
    task_id = db.start_task("scrape_1688", keyword)

    for i, p in enumerate(products):
        log(f"[{i+1}] {p.title[:50]}")
        log(f"    价格: {p.price_min}-{p.price_max} {p.currency}")
        log(f"    销量: {p.monthly_sales}")
        log(f"    URL: {p.source_url[:60]}")
        log(f"    商品ID: {p.source_product_id}")

        if not dedup.is_duplicate(p)[0]:
            sid = db.save_normalized_product(task_id, p)
            dedup.mark_as_seen(p)
            log(f"    -> 已入库 (id={sid})")
        else:
            log(f"    -> 重复跳过")

    db.complete_task(task_id, scanned=len(products), selected=len(products))
    log(f"\n入库完成! 共 {len(products)} 件商品")
    log(f"\n下一步: 运行 AI 分析")
    log(f"  python scripts/start_assistant.py now")


if __name__ == "__main__":
    asyncio.run(main())
