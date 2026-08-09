"""
v2.0 最终验证：
  1. 所有核心模块可导入
  2. compileall 无语法错误
  3. 关键功能模块正常
"""
import sys, os, py_compile

sys.path.insert(0, r'D:\BaiduNetdiskDownload\crossborder')
root = r'D:\BaiduNetdiskDownload\crossborder\core'

# === 1. compileall ===
print("=== 1. Syntax check (compileall) ===")
errors = []
for dirpath, dirnames, filenames in os.walk(root):
    # skip pycache/venv
    dirnames[:] = [d for d in dirnames if not d.startswith('__pycache__')]
    for fn in filenames:
        if not fn.endswith('.py'):
            continue
        fpath = os.path.join(dirpath, fn)
        try:
            py_compile.compile(fpath, doraise=True)
        except py_compile.PyCompileError as e:
            errors.append(f"{fpath}: {e}")

if errors:
    for e in errors:
        print(f"  ❌ {e}")
    print(f"\n  FAILED: {len(errors)} errors")
    sys.exit(1)
else:
    print(f"  ✅ All Python files compile")

# === 2. Import all core modules ===
print("\n=== 2. Core module imports ===")
modules = [
    "core.config.settings",
    "core.stealth.behavior",
    "core.stealth.image_obfuscator",
    "core.stealth.title_obfuscator",
    "core.acquisition.browser_agent",
    "core.acquisition.normalizer",
    "core.acquisition.dedup",
    "core.acquisition.sources.base",
    "core.acquisition.sources.source_1688",
    "core.acquisition.sources",
    "core.analysis.models",
    "core.analysis.scorer",
    "core.analysis.crew",
    "core.analysis.content_generator",
    "core.analysis.profit_calculator",
    "core.analysis.pool_manager",
    "core.analysis.review_agent",
    "core.sync.shopify",
    "core.sync.sales_sync",
    "core.database.db",
    "core.tasks.daily_runner",
    "core.tasks.scheduler",
    "core.workflow.pipeline",
    "core.dashboard.cli",
    "core.dashboard.html_report",
]

all_ok = True
for mod_name in modules:
    try:
        __import__(mod_name)
        print(f"  ✅ {mod_name}")
    except Exception as e:
        print(f"  ❌ {mod_name}: {e}")
        all_ok = False

# === 3. Database init + migration ===
print("\n=== 3. Database init + migration ===")
try:
    from core.database.db import Database
    db = Database()
    db.init()
    print("  ✅ DB init + migration complete")
    # Verify new tables
    conn = db.connect()
    tables = [r["name"] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
    required = {"task_logs", "scanned_products", "published_products", "pending_products", "sales_data", "product_pool"}
    missing = required - set(tables)
    if missing:
        print(f"  ⚠️  Missing tables: {missing}")
    else:
        print(f"  ✅ All v2.0 tables present: {tables}")
except Exception as e:
    print(f"  ❌ DB: {e}")
    all_ok = False

# === Summary ===
print(f"\n{'='*50}")
if all_ok:
    print("  ✅ v2.0 最终验证通过")
else:
    print("  ❌ v2.0 验证存在失败项")
print(f"{'='*50}")
