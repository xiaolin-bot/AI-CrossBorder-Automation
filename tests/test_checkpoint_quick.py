"""Quick test for checkpoint mechanism"""
import sys
sys.path.insert(0, r'D:\BaiduNetdiskDownload\crossborder')

from core.database.db import Database

db = Database()
db.init()

# Create test task
task_id = db.start_task("test_checkpoint", "test")

# Save checkpoint
db.save_checkpoint(task_id, {"step": "scanned", "scanned": 5})

# Load checkpoint
cp = db.load_checkpoint(task_id)
print(f"Checkpoint: {cp}")
assert cp is not None
assert cp["step"] == "scanned"
assert cp["scanned"] == 5

# Pause task
db.pause_task(task_id)
t = db.get_task_by_id(task_id)
print(f"Task status: {t['status']}")
assert t["status"] == "paused"

# Unfinished tasks
unfinished = db.get_unfinished_tasks()
print(f"Unfinished count: {len(unfinished)}")
assert len(unfinished) >= 1

# Complete
db.complete_task(task_id, 5, 0)
print("P1.6: All checkpoint tests passed")
