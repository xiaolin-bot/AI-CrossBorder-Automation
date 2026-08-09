"""
CLI 仪表盘 — 终端内查看系统状态

python scripts/start_assistant.py dashboard
"""

from datetime import datetime, timedelta
from core.database.db import Database


def render_cli_dashboard(db: Database = None):
    """在终端打印仪表盘"""
    if db is None:
        db = Database()
        db.init()

    conn = db.connect()

    # === 统计概览 ===
    today = datetime.now().strftime("%Y-%m-%d")
    week_ago = (datetime.now() - timedelta(days=7)).strftime("%Y-%m-%d")

    stats = {
        "total_tasks": conn.execute("SELECT COUNT(*) FROM task_logs").fetchone()[0],
        "today_tasks": conn.execute("SELECT COUNT(*) FROM task_logs WHERE started_at LIKE ?", (f"{today}%",)).fetchone()[0],
        "total_scanned": conn.execute("SELECT COALESCE(SUM(products_scanned),0) FROM task_logs").fetchone()[0],
        "total_selected": conn.execute("SELECT COALESCE(SUM(products_selected),0) FROM task_logs").fetchone()[0],
        "pending_review": conn.execute("SELECT COUNT(*) FROM scanned_products WHERE status='pending'").fetchone()[0],
        "listing_generated": conn.execute("SELECT COUNT(*) FROM scanned_products WHERE status='listing_generated'").fetchone()[0],
        "published": conn.execute("SELECT COUNT(*) FROM published_products").fetchone()[0],
        "failed_tasks": conn.execute("SELECT COUNT(*) FROM task_logs WHERE status='failed'").fetchone()[0],
    }

    # === 评分分布 ===
    score_dist = conn.execute("""
        SELECT 
            CASE 
                WHEN score >= 80 THEN '80-100'
                WHEN score >= 60 THEN '60-79'
                WHEN score >= 40 THEN '40-59'
                WHEN score >= 20 THEN '20-39'
                ELSE '0-19'
            END as range,
            COUNT(*) as cnt
        FROM scanned_products 
        WHERE score > 0
        GROUP BY range
        ORDER BY range DESC
    """).fetchall()

    # === 本周趋势 ===
    weekly = conn.execute("""
        SELECT DATE(started_at) as day, 
               SUM(products_scanned) as scanned,
               SUM(products_selected) as selected
        FROM task_logs 
        WHERE DATE(started_at) >= ?
        GROUP BY DATE(started_at)
        ORDER BY day
    """, (week_ago,)).fetchall()

    # === Top 商品 ===
    top_products = conn.execute("""
        SELECT source_title, score, verdict, status
        FROM scanned_products 
        WHERE score > 0
        ORDER BY score DESC 
        LIMIT 10
    """).fetchall()

    # === 最近任务 ===
    recent = conn.execute("""
        SELECT id, task_name, status, products_scanned, products_selected, started_at
        FROM task_logs 
        ORDER BY id DESC 
        LIMIT 5
    """).fetchall()

    # ========== 渲染 ==========
    W = 60
    print(f"\n{'='*W}")
    print(f"  AI 跨境电商助手 — 仪表盘")
    print(f"  {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print(f"{'='*W}")

    # 概要卡片
    print(f"\n  📊 数据概览")
    print(f"  {'─' * (W-2)}")
    print(f"    总任务数      {stats['total_tasks']:>4} 次")
    print(f"    今日任务      {stats['today_tasks']:>4} 次")
    print(f"    累计扫描      {stats['total_scanned']:>4} 个商品")
    print(f"    AI 筛选      {stats['total_selected']:>4} 个")
    print(f"    待人工审核    {stats['pending_review']:>4} 个")
    print(f"    Listing 就绪  {stats['listing_generated']:>4} 个")
    print(f"    已发布        {stats['published']:>4} 个")
    print(f"    失败任务      {stats['failed_tasks']:>4} 次")

    # 评分分布
    if score_dist:
        print(f"\n  📈 评分分布")
        print(f"  {'─' * (W-2)}")
        for row in score_dist:
            bar_len = max(1, row["cnt"] * 2)
            bar = "█" * bar_len
            print(f"    {row['range']:<8} {bar} {row['cnt']}")

    # 本周趋势
    if weekly:
        print(f"\n  📅 本周趋势")
        print(f"  {'─' * (W-2)}")
        for row in weekly:
            print(f"    {row['day'][5:]:>5}  扫描 {row['scanned']:>3}  |  筛选 {row['selected']:>3}")

    # Top 10
    if top_products:
        print(f"\n  🏆 Top 商品")
        print(f"  {'─' * (W-2)}")
        for i, p in enumerate(top_products[:5], 1):
            title = (p["source_title"] or "未知")[:30]
            status_icon = "⏳" if p["status"] == "pending" else "✅"
            print(f"    {i}. [{p['score']:>2}/100] {status_icon} {title}")
        if len(top_products) > 5:
            print(f"    ... 还有 {len(top_products)-5} 个")

    # 最近任务
    if recent:
        print(f"\n  📋 最近任务")
        print(f"  {'─' * (W-2)}")
        for r in recent:
            icon = {"completed": "✅", "running": "🔄", "failed": "❌"}.get(r["status"], "⬜")
            print(f"    #{r['id']} {icon} {r['started_at'][:16]} 扫{r['products_scanned']} 选{r['products_selected']}")

    print(f"\n{'='*W}")
    print(f"  python scripts/start_assistant.py dashboard  — 刷新")
    print(f"  python scripts/publish_product.py list       — 查看待审")
    print(f"{'='*W}\n")
