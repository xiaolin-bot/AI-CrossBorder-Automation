"""为已评分的商品生成 Listing 并更新仪表盘"""
import sys; sys.path.insert(0, ".")
from core.database.db import Database
from core.tasks.daily_runner import DailyTaskRunner
from core.sync.shopify import PublishFlow
from core.dashboard.html_report import generate_html_report

db = Database(); db.init()
conn = db.connect()

task = conn.execute("SELECT id FROM task_logs ORDER BY id DESC LIMIT 1").fetchone()
if not task:
    print("无任务记录")
    sys.exit(1)

top = conn.execute(
    "SELECT * FROM scanned_products WHERE task_id=? AND score>0 ORDER BY score DESC LIMIT 10",
    (task["id"],),
).fetchall()

print(f"Top 10 商品:")
for r in top:
    print(f'  #{r["id"]} score={r["score"]} {str(r["source_title"])[:40]}')

print()
runner = DailyTaskRunner(db=db)
for product in top[:5]:
    runner._generate_listing(task["id"], dict(product))

# 查看待审
pending = PublishFlow.list_pending()
print(f"\n待审商品: {len(pending)} 个")
for pid, p in pending[:5]:
    print(f"  {pid}: {p.title[:50] if p.title else 'N/A'} | 评分 {p.score}")

# 生成仪表盘
print("\n生成仪表盘...")
p = generate_html_report()
print(f"仪表盘: {p}")
