"""调试 1688 页面状态"""
import sys, asyncio
sys.path.insert(0, ".")
from playwright.async_api import async_playwright
from pathlib import Path

async def run():
    state_file = Path("data/1688_login_state.json")
    
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False)
        
        if state_file.exists():
            context = await browser.new_context(storage_state=str(state_file))
        else:
            context = await browser.new_context()
        
        page = await context.new_page()
        
        # 先打开 1688 首页
        await page.goto("https://www.1688.com", wait_until="domcontentloaded", timeout=30000)
        await asyncio.sleep(3)
        
        print(f"当前 URL: {page.url}")
        print(f"页面标题: {await page.title()}")
        
        # 检查是否登录
        has_login = await page.locator('[class*="user"], a:has-text("我的阿里")').count()
        print(f"登录元素: {has_login}")
        
        # 跳转到搜索页
        await page.goto("https://s.1688.com/selloffer/offer_search.htm?keywords=蓝牙耳机", wait_until="domcontentloaded", timeout=30000)
        await asyncio.sleep(5)
        
        print(f"\n搜索页 URL: {page.url}")
        print(f"搜索页标题: {await page.title()}")
        
        # 检查页面内容长度
        body = await page.content()
        print(f"页面 HTML 长度: {len(body)}")
        
        # 检查是否有商品
        result_count = await page.locator('.sm-offer-item, .offer-item-row, [class*="offer-card"]').count()
        print(f"商品卡片数: {result_count}")
        
        # 检查是否有 offer 链接
        offer_links = await page.locator('a[href*="detail.1688.com/offer"]').count()
        print(f"offer 链接数: {offer_links}")
        
        # 尝试用 JS 提取
        data = await page.evaluate("""() => {
            return {
                url: location.href,
                title: document.title,
                bodyLength: document.body ? document.body.innerText.length : 0,
                offerLinks: document.querySelectorAll('a[href*=\"offer\"]').length,
                sampleLinks: Array.from(document.querySelectorAll('a[href*=\"offer\"]')).slice(0,3).map(a => ({href: a.href.substring(0,80), text: (a.textContent||'').trim().substring(0,50)})),
            };
        }""")
        print(f"\nJS 诊断:")
        for k, v in data.items():
            print(f"  {k}: {v}")
        
        if not state_file.exists():
            await context.storage_state(path=str(state_file))
            print("\n登录状态已保存")
        
        input("\n检查完毕，按 Enter 关闭浏览器...")
        await browser.close()

asyncio.run(run())
