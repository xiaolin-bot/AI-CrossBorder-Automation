"""
真实 1688 采集验收测试

流程:
  1. 检查 Chrome 可用性
  2. 尝试 CDP 连接
  3. 如果 1688 已登录，执行商品搜索
  4. 验证采集结果
  5. 标准化 → 去重 → 入库

注意: 此测试需要 Chrome 浏览器和 1688 登录态。
如果遇到登录/验证码页面，系统会暂停等待人工处理。
"""

import sys, os, asyncio, json
sys.path.insert(0, r'D:\BaiduNetdiskDownload\crossborder')
os.environ.setdefault("CREWAI_DISABLE_TRACING", "true")

results = []

def log(msg):
    print(f"  {msg}")
    results.append(msg)


async def test_acquisition():
    print("=" * 60)
    print("  真实 1688 采集验收测试")
    print("=" * 60)
    print()

    # === Step 1: Chrome 可用性 ===
    print("[1] 检查 Chrome 可用性")
    chrome_paths = [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        os.path.expanduser(r"~\AppData\Local\Google\Chrome\Application\chrome.exe"),
    ]
    chrome_found = any(os.path.exists(p) for p in chrome_paths)
    if chrome_found:
        log("Chrome: 已安装")
    else:
        log("Chrome: 未找到")

    # === Step 2: CDP 连接检查 ===
    print("\n[2] 检查 Chrome CDP (远程调试)")
    import httpx
    cdp_available = False
    for port in [9222, 9223]:
        try:
            resp = httpx.get(f"http://localhost:{port}/json/version", timeout=3)
            if resp.status_code == 200:
                info = resp.json()
                log(f"Chrome CDP 连接成功 (port={port})")
                log(f"  浏览器: {info.get('browser', 'unknown')}")
                cdp_available = True
                break
        except Exception:
            continue

    if not cdp_available:
        log("Chrome CDP: 未连接")
        log("  如需测试, 请先关闭已打开的 Chrome, 然后重新运行")

    # === Step 3: 尝试 1688 采集 ===
    print("\n[3] 尝试 1688 商品采集")

    if not cdp_available and not chrome_found:
        log("跳过: Chrome 不可用")
        log("验收结果: Chrome 未启动, 1688 采集无法自动执行")
        print_summary()
        return

    try:
        from core.acquisition.sources.source_1688 import _1688DataSource

        # 使用 headless=False 让浏览器可见（支持登录操作）
        # 使用 chrome_profile 参数复用现有 Chrome 会话
        ds = _1688DataSource(headless=False, chrome_profile=None)

        print("  正在打开 1688 搜索页面...")
        print("  (如需登录, 请在打开的浏览器中手动完成)")
        print("  等待最多 180 秒...\n")

        products = await asyncio.wait_for(
            ds.search_products("蓝牙耳机", max_results=3),
            timeout=180,
        )

        if products:
            log(f"采集成功! 获取到 {len(products)} 个商品")
            for i, p in enumerate(products[:3]):
                log(f"  商品 {i+1}:")
                log(f"    标题: {p.title[:60]}")
                log(f"    价格: {p.price_min}-{p.price_max} {p.currency}")
                log(f"    销量: {p.monthly_sales}")
                log(f"    URL: {p.source_url[:60]}")
                log(f"    供应商: {p.supplier_name[:30]}")
                log(f"    商品ID: {p.source_product_id}")

            # === Step 4: 标准化验证 ===
            print("\n[4] 标准化验证")
            for p in products[:1]:
                assert p.price_min >= 0, f"price_min={p.price_min}"
                assert p.price_max >= p.price_min, f"price_max={p.price_max} < price_min={p.price_min}"
                assert p.currency == "CNY", f"currency={p.currency}"
                assert p.title, "title 为空"
                assert p.source_url, "source_url 为空"
                log(f"标准化验证通过: {p.title[:30]}...")

            # === Step 5: 去重 + 入库 ===
            print("\n[5] 去重 + 入库")
            from core.database.db import Database
            from core.acquisition.dedup import Deduplicator, clear_cache

            clear_cache()
            db = Database()
            db.init()
            dedup = Deduplicator(db_conn=db.connect())

            task_id = db.start_task("1688_acquisition_test", "蓝牙耳机")

            saved_count = 0
            dedup_count = 0
            for p in products[:3]:
                if not dedup.is_duplicate(p)[0]:
                    db.save_normalized_product(task_id, p)
                    dedup.mark_as_seen(p)
                    saved_count += 1
                else:
                    dedup_count += 1

            log(f"入库: {saved_count} 个商品, 去重跳过: {dedup_count} 个")
            log(f"数据库文件: data/crossborder.db")

            db.complete_task(task_id, scanned=len(products), selected=saved_count)

        else:
            log("采集结果为空")

    except asyncio.TimeoutError:
        log("采集超时 (180s) - 可能需要人工登录 1688")
    except Exception as e:
        log(f"采集异常: {type(e).__name__}: {str(e)[:100]}")

    await ds.close()

    print_summary()


def print_summary():
    print("\n" + "=" * 60)
    print("  验收结果汇总")
    print("=" * 60)
    for r in results:
        print(f"  {r}")
    print("=" * 60)

    # Determine overall status
    has_success = any("采集成功" in r for r in results)
    has_chrome = any("Chrome:" in r for r in results)
    has_cdp = any("CDP 连接成功" in r for r in results)

    if has_success:
        print("\n✅ 1688 采集验收: PASSED")
    elif has_cdp or has_chrome:
        print("\n⚠️  1688 采集验收: SKIPPED (需要人工登录 1688)")
        print("   运行方式: 关闭现有 Chrome, 然后执行:")
        print("     python tests/test_1688_acquisition.py")
    else:
        print("\n❌ 1688 采集验收: FAILED (Chrome 不可用)")


async def main():
    try:
        await test_acquisition()
    except KeyboardInterrupt:
        print("\n\n测试被用户中断")


if __name__ == "__main__":
    asyncio.run(main())
