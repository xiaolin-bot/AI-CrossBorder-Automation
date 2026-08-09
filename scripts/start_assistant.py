"""
AI 跨境电商助手 — 启动入口

用法:
  python scripts/start_assistant.py              # 启动调度器 (每天 6:00 自动执行)
  python scripts/start_assistant.py now          # 立即执行一次每日任务
  python scripts/start_assistant.py once         # 执行一次后退出
  python scripts/start_assistant.py status       # 查看任务历史
  python scripts/start_assistant.py top          # 查看当前 Top 待审商品
  python scripts/start_assistant.py resume       # 恢复中断的任务
"""

import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.database.db import Database
from core.tasks.scheduler import TaskScheduler
from core.tasks.daily_runner import load_categories


def cmd_run_once():
    """立即执行一次（前台，执行完退出）"""
    scheduler = TaskScheduler()
    scheduler.run_now()


def cmd_start():
    """启动调度器（持续运行）"""
    scheduler = TaskScheduler()
    try:
        scheduler.start()
    except KeyboardInterrupt:
        scheduler.stop()
        print("\n助手已停止")


def cmd_status():
    """查看任务历史"""
    db = Database()
    db.init()
    tasks = db.get_recent_tasks(10)

    if not tasks:
        print("暂无任务记录")
        return

    print(f"\n{'='*60}")
    print(f"  任务历史 (最近 {len(tasks)} 条)")
    print(f"{'='*60}")
    print(f"{'ID':<5} {'任务':<16} {'状态':<10} {'扫描':<6} {'选择':<6} {'时间'}")
    print("-" * 60)
    for t in tasks:
        print(f"{t['id']:<5} {t['task_name']:<16} {t['status']:<10} "
              f"{t['products_scanned']:<6} {t['products_selected']:<6} {t['started_at'][:16]}")
    print("=" * 60)

    # 待审商品
    pending = db.get_pending_products()
    print(f"\n待审商品: {len(pending)} 个")
    if pending:
        for p in pending[:5]:
            print(f"  [{p['score']}/100] {p['source_title'][:40]}")
        if len(pending) > 5:
            print(f"  ... 还有 {len(pending)-5} 个")
    print()


def cmd_top():
    """查看待审 Top 商品"""
    db = Database()
    db.init()
    pending = db.get_pending_products()

    if not pending:
        print("暂无待审商品")
        return

    print(f"\n{'='*60}")
    print(f"  待审商品 Top {len(pending)}")
    print(f"{'='*60}")
    print(f"{'#'}\t{'评分':<6}\t{'状态':<16}\t{'商品'}")
    print("-" * 60)
    for i, p in enumerate(pending, 1):
        title = p["source_title"][:35]
        verdict = (p["verdict"] or "")[:14]
        print(f"{i}\t{p['score']}/100\t{verdict:<16}\t{title}")
    print(f"\n  查看详情: python scripts/publish_product.py view <id>")
    print(f"  确认发布: python scripts/publish_product.py publish <id> --price X --quantity Y")
    print()


def cmd_resume():
    """恢复中断的任务"""
    db = Database()
    db.init()
    unfinished = db.get_unfinished_tasks()
    if not unfinished:
        print("没有需要恢复的中断任务")
        return

    print(f"\n未完成任务 ({len(unfinished)}):")
    for t in unfinished:
        print(f"  #{t['id']} {t['status']:>8} {t['started_at'][:16]} {t['task_name']}")

    task_id = input("\n输入要恢复的任务 ID: ").strip()
    if not task_id.isdigit():
        print("无效 ID")
        return

    from core.tasks.daily_runner import DailyTaskRunner
    runner = DailyTaskRunner(db=db)
    runner.resume(int(task_id))


def cmd_categories():
    """查看已配置的类别"""
    cats = load_categories()
    print(f"\n已启用类别 ({len(cats)}):")
    for c in cats:
        print(f"  ✅ {c['keyword']} → {c.get('market','US')} / {c.get('platform','Amazon')}")
    print(f"\n配置路径: config/categories.json")
    print()


def cmd_dashboard():
    """CLI 仪表盘"""
    os.environ.setdefault("CREWAI_DISABLE_TRACING", "true")
    from core.dashboard.cli import render_cli_dashboard
    render_cli_dashboard()


def cmd_report():
    """生成 HTML 仪表盘"""
    os.environ.setdefault("CREWAI_DISABLE_TRACING", "true")
    from core.dashboard.html_report import generate_html_report
    path = generate_html_report()
    # 尝试自动打开
    try:
        os.startfile(path)
    except Exception:
        pass


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""

    if cmd == "now" or cmd == "once":
        cmd_run_once()
    elif cmd == "status":
        cmd_status()
    elif cmd == "top":
        cmd_top()
    elif cmd == "categories":
        cmd_categories()
    elif cmd == "dashboard" or cmd == "dash":
        cmd_dashboard()
    elif cmd == "report":
        cmd_report()
    elif cmd == "resume":
        cmd_resume()
    else:
        cmd_start()
