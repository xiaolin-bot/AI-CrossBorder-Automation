"""检查当前数据库状态"""
import sys; sys.path.insert(0, ".")
from core.database.db import Database
db = Database(); db.init()
c = db.connect()
print("scanned_products:", c.execute("SELECT COUNT(*) FROM scanned_products").fetchone()[0])
print("  scored:", c.execute("SELECT COUNT(*) FROM scanned_products WHERE score>0").fetchone()[0])
print("  pending:", c.execute("SELECT COUNT(*) FROM scanned_products WHERE score=0").fetchone()[0])
print("  pending_review:", c.execute("SELECT COUNT(*) FROM scanned_products WHERE status='pending'").fetchone()[0])
print("published:", c.execute("SELECT COUNT(*) FROM published_products").fetchone()[0])
print("task_logs running:", c.execute("SELECT COUNT(*) FROM task_logs WHERE status='running'").fetchone()[0])
print("task_logs completed:", c.execute("SELECT COUNT(*) FROM task_logs WHERE status='completed'").fetchone()[0])
# Show recent scored products
rows = c.execute("SELECT id, source_title, score, lifecycle_stage FROM scanned_products WHERE score>0 ORDER BY id DESC LIMIT 5").fetchall()
for r in rows:
    print(f"  #{r['id']} score={r['score']} stage={r['lifecycle_stage']} {str(r['source_title'])[:40]}")
