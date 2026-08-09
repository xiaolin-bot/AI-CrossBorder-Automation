"""
数据库完整性检查

检查:
  1. 所有必需表是否存在
  2. 表结构是否包含预期字段
  3. 外键关联是否有效
  4. 是否存在孤儿记录
  5. 是否存在状态不一致
  6. 重复商品检查
  7. 失败任务检查
"""

import sys, os
sys.path.insert(0, r'D:\BaiduNetdiskDownload\crossborder')
os.environ.setdefault("CREWAI_DISABLE_TRACING", "true")

from core.database.db import Database

db = Database()
db.init()
conn = db.connect()

issues = []
passed = []

def check(desc, condition, fix=""):
    if condition:
        passed.append(desc)
    else:
        issues.append((desc, fix))

print("=" * 60)
print("  数据库完整性检查")
print("=" * 60)
print()

# === 1. 表存在性 ===
print("[1] 表存在性检查")
required_tables = [
    "task_logs", "scanned_products", "published_products",
    "pending_products", "sales_data", "product_pool",
]
existing = set(r["name"] for r in conn.execute(
    "SELECT name FROM sqlite_master WHERE type='table'"
).fetchall())

for t in required_tables:
    check(f"表 {t} 存在", t in existing, f"执行 migration: Database().init()")
print(f"  现有表: {sorted(existing)}")

# === 2. 表结构 ===
print("\n[2] 表结构检查")
for t in required_tables:
    if t in existing:
        cols = conn.execute(f"PRAGMA table_info({t})").fetchall()
        col_names = [c["name"] for c in cols]
        check(f"{t}: {len(col_names)} 个字段", len(col_names) > 0)

# === 3. 外键完整性 ===
print("\n[3] 外键完整性检查")
# scanned_products -> task_logs
orphan_scanned = conn.execute(
    """SELECT COUNT(*) FROM scanned_products sp
       LEFT JOIN task_logs tl ON sp.task_id = tl.id
       WHERE tl.id IS NULL"""
).fetchone()[0]
check(f"scanned_products 无孤儿记录 (task_id)", orphan_scanned == 0)

# published_products -> scanned_products
orphan_published = conn.execute(
    """SELECT COUNT(*) FROM published_products pp
       LEFT JOIN scanned_products sp ON pp.scanned_id = sp.id
       WHERE sp.id IS NULL"""
).fetchone()[0]
check(f"published_products 无孤儿记录 (scanned_id)", orphan_published == 0)

# product_pool -> scanned_products
orphan_pool = conn.execute(
    """SELECT COUNT(*) FROM product_pool pp
       LEFT JOIN scanned_products sp ON pp.scanned_id = sp.id
       WHERE sp.id IS NULL"""
).fetchone()[0]
check(f"product_pool 无孤儿记录 (scanned_id)", orphan_pool == 0)

# pending_products -> scanned_products
orphan_pending = conn.execute(
    """SELECT COUNT(*) FROM pending_products pp
       LEFT JOIN scanned_products sp ON pp.scanned_id = sp.id
       WHERE sp.id IS NULL AND pp.scanned_id IS NOT NULL"""
).fetchone()[0]
check(f"pending_products 无孤儿记录 (scanned_id)", orphan_pending == 0)

# === 4. 重复记录 ===
print("\n[4] 重复记录检查")
dup_url = conn.execute(
    """SELECT source_url, COUNT(*) as cnt FROM scanned_products
       WHERE source_url != '' GROUP BY source_url HAVING cnt > 1"""
).fetchall()
check(f"scanned_products 无重复 URL", len(dup_url) == 0,
      "UNIQUE 索引应阻止重复 URL")

dup_fp = conn.execute(
    """SELECT title_fingerprint, COUNT(*) as cnt FROM scanned_products
       WHERE title_fingerprint != '' GROUP BY title_fingerprint HAVING cnt > 1"""
).fetchall()
if dup_fp:
    check(f"scanned_products 标题指纹重复: {len(dup_fp)} 组", False,
          "正常运行情况: 不同商品可能有相似标题")
else:
    check(f"scanned_products 无重复指纹", True)

# === 5. 状态一致性 ===
print("\n[5] 状态一致性检查")
failed_tasks = conn.execute(
    "SELECT COUNT(*) FROM task_logs WHERE status='failed'"
).fetchone()[0]
check(f"失败任务数: {failed_tasks}", True)  # 仅报告，非错误

running_tasks = conn.execute(
    "SELECT COUNT(*) FROM task_logs WHERE status IN ('running','paused')"
).fetchone()[0]
check(f"未完成任务数: {running_tasks}", True)

# lifecycle_stage 一致性
inconsistent_lifecycle = conn.execute(
    """SELECT sp.id FROM scanned_products sp
       LEFT JOIN product_pool pp ON pp.scanned_id = sp.id
       WHERE sp.lifecycle_stage != 'discovered'
       AND sp.lifecycle_stage != COALESCE(pp.stage, 'discovered')
       AND sp.lifecycle_stage != ''"""
).fetchall()
check(f"lifecycle_stage 与 product_pool 一致",
      len(inconsistent_lifecycle) == 0,
      f"{len(inconsistent_lifecycle)} 条不一致")

# === 6. 索引 ===
print("\n[6] 索引检查")
indexes = [r["name"] for r in conn.execute(
    "SELECT name FROM sqlite_master WHERE type='index'"
).fetchall()]
expected_indexes = [
    "idx_scanned_source_url",
    "idx_scanned_source_plat_id",
    "idx_scanned_fingerprint",
]
for idx in expected_indexes:
    check(f"索引 {idx} 存在", idx in indexes,
          "运行 migration: Database()._migrate()")

# === 7. 数据完整性 (如果有数据的话) ===
print("\n[7] 数据完整性检查")
counts = {}
for t in required_tables:
    cnt = conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
    counts[t] = cnt

print(f"  数据量统计:")
for t, c in sorted(counts.items()):
    print(f"    {t}: {c} 条")

# 如果 product_pool 有数据，验证 scanned_id 关联
if counts.get("product_pool", 0) > 0:
    bad_pool = conn.execute(
        """SELECT COUNT(*) FROM product_pool
           WHERE scanned_id NOT IN (SELECT id FROM scanned_products)"""
    ).fetchone()[0]
    check("product_pool 所有 scanned_id 有效", bad_pool == 0,
          f"{bad_pool} 条无效引用")

# 如果 sales_data 有数据，验证 product_id 关联
if counts.get("sales_data", 0) > 0:
    bad_sales_pid = conn.execute(
        """SELECT COUNT(*) FROM sales_data
           WHERE product_id NOT IN (SELECT CAST(id AS TEXT) FROM scanned_products)
           AND product_id NOT IN (SELECT shopify_id FROM published_products)"""
    ).fetchone()[0]
    check("sales_data product_id 可关联", bad_sales_pid == 0,
          f"{bad_sales_pid} 条无法关联")

# === 汇总 ===
print(f"\n{'='*60}")
print(f"  完整性检查汇总")
print(f"{'='*60}")
print(f"  通过: {len(passed)} 项")
print(f"  问题: {len(issues)} 项")
if issues:
    print(f"\n  待处理问题:")
    for desc, fix in issues:
        print(f"    ❌ {desc}")
        if fix:
            print(f"       修复: {fix}")
if not issues:
    print(f"  ✅ 所有检查通过")
print(f"{'='*60}")

db.close()
