"""
生成测试数据，填充仪表盘
"""
import sys, json, random, hashlib
from datetime import datetime, timedelta
sys.path.insert(0, '.')
random.seed(42)

from core.database.db import Database
from core.analysis.pool_manager import PoolManager
from core.analysis.models import ProductContent, ProductScoreReport, DimensionScore
from core.sync.shopify import PublishFlow

db = Database()
db.init()
conn = db.connect()

# 清空旧数据
for t in ['sales_data', 'product_pool', 'pending_products', 'published_products', 'scanned_products', 'task_logs']:
    conn.execute(f"DELETE FROM {t}")
conn.commit()
print("旧数据已清空")

now = datetime.now()

# ─── 1. 任务日志 ───
print("[1/6] 任务日志...")
for i in range(7):
    day = now - timedelta(days=6-i)
    day_str = day.strftime("%Y-%m-%d %H:%M:%S")
    scanned = random.randint(15, 40)
    selected = random.randint(5, max(6, scanned-2))
    status = "failed" if i == 2 else "completed"
    err = "API timeout" if i == 2 else ""
    conn.execute(
        "INSERT INTO task_logs (task_name, status, started_at, completed_at, categories, products_scanned, products_selected, error_message) VALUES (?,?,?,?,?,?,?,?)",
        ("daily_scan", status, day_str, day_str, "蓝牙耳机,手机壳,充电宝", scanned, selected if status != "failed" else 0, err)
    )
print("  7 条")

# ─── 2. 商品数据 ───
print("[2/6] 商品数据...")
products_data = [
    ("ANC主动降噪蓝牙耳机 高音质长续航", 35, 68, 88),
    ("磁吸无线充电宝 20000mAh快充", 42, 78, 82),
    ("真无线蓝牙耳机 半入耳式运动", 28, 55, 79),
    ("三合一磁吸充电线 快充数据线", 8, 18, 76),
    ("车载手机支架 出风口导航支架", 12, 28, 74),
    ("便携蓝牙音箱 重低音户外防水", 55, 120, 71),
    ("智能手环 运动健康监测防水", 28, 65, 68),
    ("手机防水袋 触屏潜水袋", 6, 15, 65),
    ("Type-C快充充电头 20W PD快充", 9, 22, 63),
    ("大容量运动水壶 Tritan材质", 15, 35, 60),
    ("硅胶手机壳 透明防摔保护壳", 3, 8, 55),
    ("桌面收纳盒 多功能笔筒", 8, 18, 52),
    ("瑜伽垫 防滑加厚健身垫", 25, 58, 48),
    ("LED护眼台灯 无极调光", 30, 65, 45),
    ("电动牙刷 声波震动IPX7防水", 22, 50, 42),
    ("不锈钢保温杯 真空保温24h", 18, 40, 38),
    ("家用加湿器 大容量静音", 35, 80, 32),
    ("磁吸手机指环扣 支架", 2, 5, 28),
    ("笔记本电脑支架 铝合金折叠", 20, 48, 22),
    ("多功能厨具剪 不锈钢", 8, 15, 15),
    ("TWS蓝牙耳机 ANC主动降噪 蓝牙5.3", 38, 72, 91),
    ("无线充电板 15W快充 横竖可充", 18, 35, 85),
    ("真丝睡眠眼罩 遮光透气", 12, 28, 77),
    ("汽车遮阳挡 前档防晒隔热", 15, 35, 73),
]

task_ids = [r["id"] for r in conn.execute("SELECT id FROM task_logs ORDER BY id").fetchall()]
product_ids = []
stages = ["winner","winner","loser","testing","testing","testing","testing",
          "candidate","candidate","candidate","candidate","candidate",
          "analyzed","analyzed","analyzed","analyzed","analyzed",
          "discovered","discovered","discovered","discovered",
          "winner","candidate","candidate"]

for i, (title, pmin, pmax, score) in enumerate(products_data):
    tid = random.choice(task_ids)
    stage = stages[i]
    verdict = "worth_testing" if score >= 60 else "not_recommended"
    fp = hashlib.sha256(title.encode()).hexdigest()[:16]
    cur = conn.execute(
        "INSERT INTO scanned_products (task_id, source_url, source_title, price_raw, price_min, price_max, currency, score, verdict, status, source_platform, source_product_id, title_fingerprint, lifecycle_stage, winner_score) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (tid, f"https://detail.1688.com/offer/{1000000+i}.html", title, f"CNY{pmin}-CNY{pmax}",
         float(pmin), float(pmax), "CNY", score, verdict, "pending",
         "1688", str(1000000+i), fp, stage, random.randint(0, 85) if stage == "winner" else 0)
    )
    product_ids.append(cur.lastrowid)
print(f"  24 个商品")

# ─── 3. 已发布 ───
print("[3/6] 已发布...")
for pid in [product_ids[0], product_ids[1], product_ids[6], product_ids[20]]:
    sid = random.randint(10000, 99999)
    conn.execute(
        "INSERT INTO published_products (scanned_id, shopify_id, title, price, sku, status) VALUES (?,?,?,?,?,?)",
        (pid, str(sid), products_data[pid-1][0][:30], round(random.uniform(19.99, 49.99), 2), f"SKU-{sid}", "active")
    )
print("  4 件")

# ─── 4. 商品池 ───
print("[4/6] 商品池...")
pool = PoolManager(db=db)

for pid in [product_ids[0], product_ids[1], product_ids[20]]:
    pool.add_to_pool(pid, "winner", products_data[pid-1][0][:30], products_data[pid-1][3], "worth_testing", f"https://detail.1688.com/offer/{1000000+pid-1}.html", "1688")
    pool.promote(pid, "winner", profit_net_margin=random.uniform(20, 45), profit_roi=random.uniform(80, 200))

loser_pid = product_ids[18]
pool.add_to_pool(loser_pid, "loser", products_data[loser_pid-1][0][:30], 22, "not_recommended", f"https://detail.1688.com/offer/{1000000+loser_pid-1}.html", "1688")
pool.promote(loser_pid, "loser", profit_net_margin=-5.2, profit_roi=-10)

for pid in [product_ids[3], product_ids[4], product_ids[5], product_ids[21]]:
    pool.add_to_pool(pid, "testing", products_data[pid-1][0][:30], products_data[pid-1][3], "worth_testing", f"https://detail.1688.com/offer/{1000000+pid-1}.html", "1688")
    pool.promote(pid, "testing")

for pid in [product_ids[7], product_ids[8], product_ids[9], product_ids[10], product_ids[11], product_ids[22], product_ids[23]]:
    pool.add_to_pool(pid, "candidate", products_data[pid-1][0][:30], products_data[pid-1][3], "worth_testing" if products_data[pid-1][3] >= 60 else "not_recommended", f"https://detail.1688.com/offer/{1000000+pid-1}.html", "1688")
    pool.promote(pid, "candidate")
print("  池: 3 赢家, 1 输家, 4 测试中, 7 候选")

# ─── 5. 销售数据 ───
print("[5/6] 销售数据...")
for pid, units, rev in [(product_ids[0], 47, 1899.50), (product_ids[1], 128, 3599.00), (product_ids[20], 23, 919.77)]:
    for j in range(5):
        conn.execute(
            "INSERT INTO sales_data (product_id, shopify_product_id, order_id, order_created_at, quantity, total_price, discount, refund) VALUES (?,?,?,?,?,?,?,?)",
            (str(pid), str(10000+pid), f"order_{pid}_{j}", (now - timedelta(days=j*2)).isoformat(),
             random.randint(1, 10), round(random.uniform(19.99, 49.99), 2), 0, 0)
        )
for pid in [product_ids[3], product_ids[4], product_ids[5]]:
    for j in range(2):
        conn.execute(
            "INSERT INTO sales_data (product_id, shopify_product_id, order_id, order_created_at, quantity, total_price, discount, refund) VALUES (?,?,?,?,?,?,?,?)",
            (str(pid), str(20000+pid), f"order_test_{pid}_{j}", (now - timedelta(days=j)).isoformat(),
             random.randint(1, 3), round(random.uniform(15.00, 35.00), 2), 0, 0)
        )
print("  OK")

# ─── 6. 待审商品 ───
print("[6/6] 待审商品...")
for pid in [product_ids[7], product_ids[8], product_ids[22]]:
    pdata = products_data[pid-1]
    content = ProductContent(
        product_title=pdata[0][:50],
        bullet_points=["优质材料，耐用环保", "多功能设计，一物多用", "精美包装，送礼首选", "售后无忧，放心购买", "限时优惠，性价比高"],
        product_description="这是一款精心设计的优质产品...",
        seo_keywords=["keyword1", "keyword2"],
        tiktok_selling_points=["卖点1"],
        ad_copy="立即购买！",
    )
    sreport = ProductScoreReport(
        product_name=pdata[0][:20],
        market_demand=DimensionScore(score=random.randint(60,90), reason=""),
        competition=DimensionScore(score=random.randint(40,70), reason=""),
        profit_margin=DimensionScore(score=random.randint(50,80), reason=""),
        overseas_fit=DimensionScore(score=random.randint(50,80), reason=""),
        visual_appeal=DimensionScore(score=random.randint(60,90), reason=""),
        total_score=pdata[3], advantages=["测试"], risks=["测试"],
        verdict="worth_testing", verdict_reason="测试",
    )
    PublishFlow.prepare(content=content, score_report=sreport,
        source_url=f"https://detail.1688.com/offer/{1000000+pid-1}.html",
        source_title=pdata[0], image_urls=[],
        product_id=f"demo_{pid}",
    )
conn.execute("UPDATE pending_products SET status='pending_review' WHERE status='draft'")
conn.commit()
print("  3 件")

# ─── 评分散点数据 ───
print("\n[+] 生成评分 JSON...")
for pid in product_ids[:10]:
    score = products_data[pid-1][3]
    conn.execute(
        "UPDATE scanned_products SET analysis_json=? WHERE id=?",
        (json.dumps({
            "market_demand": {"score": min(95, score + random.randint(-5, 10)), "reason": "市场需求旺盛"},
            "competition": {"score": max(20, score - random.randint(-10, 20)), "reason": "竞争中等"},
            "profit_margin": {"score": min(90, score + random.randint(-5, 5)), "reason": "利润空间合理"},
            "overseas_fit": {"score": min(90, score + random.randint(-10, 5)), "reason": "海外适配度良好"},
            "visual_appeal": {"score": min(95, score + random.randint(0, 10)), "reason": "视觉效果优秀"},
        }), pid)
    )
conn.commit()

# ─── 统计 ───
print("\n" + "="*50)
print("  测试数据已就绪")
print("="*50)
for t in ["task_logs", "scanned_products", "published_products", "pending_products", "sales_data", "product_pool"]:
    cnt = conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
    print(f"  {t}: {cnt}")
print("="*50)
print("运行仪表盘: python scripts/open_dashboard.py")
