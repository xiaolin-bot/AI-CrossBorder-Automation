"""
HTML 可视化报表 — Apple 风格设计
使用 string.Template 避免 f-string 与 CSS/JS 花括号冲突
"""

import json
from string import Template
from datetime import datetime, timedelta
from pathlib import Path

from core.database.db import Database


def _js(val):
    return json.dumps(val if val else [])


def generate_html_report(output_path: str = None) -> str:
    if output_path is None:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_path = f"data/reports/dashboard_{ts}.html"

    Path(output_path).parent.mkdir(parents=True, exist_ok=True)

    db = Database()
    db.init()
    conn = db.connect()
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")

    # ─── 数据查询 ───

    pipeline = {}
    for stage in ["discovered", "analyzed", "candidate", "testing", "winner", "loser"]:
        pipeline[stage] = conn.execute(
            "SELECT COUNT(*) FROM scanned_products WHERE lifecycle_stage=?", (stage,)
        ).fetchone()[0]

    pool_rows = conn.execute("SELECT pool_type, COUNT(*) as cnt FROM product_pool GROUP BY pool_type").fetchall()
    pool_data = {r["pool_type"]: r["cnt"] for r in pool_rows}

    total_scanned = conn.execute("SELECT COALESCE(SUM(products_scanned),0) FROM task_logs").fetchone()[0]
    total_selected = conn.execute("SELECT COALESCE(SUM(products_selected),0) FROM task_logs").fetchone()[0]
    pending_review = conn.execute("SELECT COUNT(*) FROM scanned_products WHERE status='pending'").fetchone()[0]
    total_published = conn.execute("SELECT COUNT(*) FROM published_products").fetchone()[0]
    total_tasks = conn.execute("SELECT COUNT(*) FROM task_logs").fetchone()[0]
    failed_tasks = conn.execute("SELECT COUNT(*) FROM task_logs WHERE status='failed'").fetchone()[0]
    success_rate = round((total_tasks - failed_tasks) / max(total_tasks, 1) * 100, 1)
    pass_rate = round(total_selected / max(total_scanned, 1) * 100, 1)

    w_count = pipeline.get("winner", 0)
    l_count = pipeline.get("loser", 0)
    wr = round(w_count / max(w_count + l_count, 1) * 100, 1)

    daily = conn.execute("""
        SELECT DATE(started_at) as day, SUM(products_scanned) as scanned, SUM(products_selected) as selected
        FROM task_logs GROUP BY DATE(started_at) ORDER BY day
    """).fetchall()
    daily_lbl = _js([r["day"][5:] or "?" for r in daily])
    daily_scanned = _js([r["scanned"] or 0 for r in daily])
    daily_selected = _js([r["selected"] or 0 for r in daily])

    top = conn.execute("""
        SELECT source_title, score, lifecycle_stage
        FROM scanned_products WHERE score > 0 ORDER BY score DESC LIMIT 20
    """).fetchall()

    sd = conn.execute("""
        SELECT CASE WHEN score>=80 THEN '80-100' WHEN score>=60 THEN '60-79' WHEN score>=40 THEN '40-59' WHEN score>=20 THEN '20-39' ELSE '0-19' END as rng, COUNT(*) as cnt
        FROM scanned_products WHERE score > 0 GROUP BY rng ORDER BY rng DESC
    """).fetchall()
    sd_map = {"0-19": 0, "20-39": 0, "40-59": 0, "60-79": 0, "80-100": 0}
    for r in sd:
        sd_map[r["rng"]] = r["cnt"]
    sd_labels = _js(list(sd_map.keys()))
    sd_values = _js(list(sd_map.values()))

    cat = conn.execute("SELECT categories, COUNT(*) as cnt FROM task_logs GROUP BY categories").fetchall()
    cat_lbl = _js([r["categories"][:15] for r in cat])
    cat_val = _js([r["cnt"] for r in cat])

    lc = conn.execute("""
        SELECT lifecycle_stage, COUNT(*) as cnt FROM scanned_products
        WHERE lifecycle_stage != '' GROUP BY lifecycle_stage
    """).fetchall()
    lc_stage_cn = {"discovered":"已发现","analyzed":"已分析","candidate":"候选","testing":"测试中","winner":"赢家","loser":"输家"}
    lc_lbl = _js([lc_stage_cn.get(r["lifecycle_stage"], r["lifecycle_stage"]) for r in lc])
    lc_val = _js([r["cnt"] for r in lc])

    recent = conn.execute("""
        SELECT id, task_name, status, products_scanned, products_selected, started_at
        FROM task_logs ORDER BY id DESC LIMIT 5
    """).fetchall()

    dim_rows = conn.execute("""
        SELECT source_title, analysis_json FROM scanned_products
        WHERE analysis_json IS NOT NULL AND analysis_json != ''
        ORDER BY id DESC LIMIT 5
    """).fetchall()
    dim_data = []
    dim_lbl = []
    for r in dim_rows:
        try:
            aj = json.loads(r["analysis_json"])
            dim_data.append([
                aj.get("market_demand", {}).get("score", 0),
                aj.get("competition", {}).get("score", 0),
                aj.get("profit_margin", {}).get("score", 0),
                aj.get("overseas_fit", {}).get("score", 0),
                aj.get("visual_appeal", {}).get("score", 0),
            ])
            dim_lbl.append((r["source_title"] or "?")[:18])
        except Exception:
            continue

    pool_cn = {"candidate":"候选","testing":"测试中","winner":"赢家","loser":"输家"}
    pool_keys = _js([pool_cn.get(k, k) for k in pool_data.keys()])
    pool_vals = _js(list(pool_data.values()))

    # ─── 准备变量字典（供 Template 替换） ───
    
    VARS = {
        "now_str": now_str,
        "total_scanned": str(total_scanned),
        "total_selected": str(total_selected),
        "pending_review": str(pending_review),
        "total_published": str(total_published),
        "total_tasks": str(total_tasks),
        "success_rate": str(success_rate),
        "pass_rate": str(pass_rate),
        "w_count": str(w_count),
        "l_count": str(l_count),
        "wr": str(wr),
        "testing_count": str(pool_data.get("testing", 0)),
        "candidate_count": str(pipeline.get("candidate", 0)),
        "pool_keys": pool_keys,
        "pool_vals": pool_vals,
        "sd_labels": sd_labels,
        "sd_values": sd_values,
        "daily_lbl": daily_lbl,
        "daily_scanned": daily_scanned,
        "daily_selected": daily_selected,
        "lc_lbl": lc_lbl,
        "lc_val": lc_val,
        "cat_lbl": cat_lbl,
        "cat_val": cat_val,
        "w_ratio": wr,
        "pipeline_discovered": str(pipeline.get("discovered", 0)),
        "pipeline_analyzed": str(pipeline.get("analyzed", 0)),
        "pipeline_candidate": str(pipeline.get("candidate", 0)),
        "pipeline_testing": str(pipeline.get("testing", 0)),
        "pipeline_winner": str(pipeline.get("winner", 0)),
        "pipeline_loser": str(pipeline.get("loser", 0)),
    }

    # ─── 顶部表格行 ───
    top_rows = ""
    stage_cn = {"winner":"赢家","loser":"输家","testing":"测试中","candidate":"候选","analyzed":"已分析","discovered":"已发现"}
    for i, p in enumerate(top, 1):
        score = p["score"]
        tc = "tag-h" if score >= 70 else "tag-m" if score >= 40 else "tag-l"
        st = p["lifecycle_stage"] or "discovered"
        stage_tag = {"winner":"tag-w","loser":"tag-ls","testing":"tag-t","candidate":"tag-c"}.get(st, "tag-m")
        sl = stage_cn.get(st, st)
        title = (p["source_title"] or "未知")[:48]
        top_rows += f'<tr><td style="color:#aeaeb2">{i}</td><td>{title}</td><td><span class="tag {tc}">{score}</span></td><td><span class="tag {stage_tag}">{sl}</span></td></tr>\n'

    # ─── 任务行 ───
    task_rows = ""
    if recent:
        status_cn = {"completed":"成功","failed":"失败","running":"运行中","paused":"已暂停"}
        for r in recent:
            s = r["status"]
            sc = {"completed":"st-ok","failed":"st-fail","running":"st-run","paused":"st-run"}.get(s, "st-ok")
            task_rows += (
                f'<div class="trow">'
                f'<span class="tm">{r["started_at"][5:16] if r["started_at"] else "-"}</span>'
                f'<span class="st {sc}">{status_cn.get(s,s)}</span>'
                f'<span style="flex:1">#{r["id"]} {r["task_name"]}</span>'
                f'<span style="color:#aeaeb2;font-size:11px">扫{r["products_scanned"]} · 选{r["products_selected"]}</span>'
                f'</div>\n'
            )
    else:
        task_rows = '<div class="empty">暂无任务记录</div>'

    # ─── 雷达图 ───
    radar_js = ""
    if dim_data:
        colors = ["#0071e3", "#30d158", "#ff9f0a", "#bf5af2", "#ff453a"]
        ds = []
        for i, (d, lbl) in enumerate(zip(dim_data[:3], dim_lbl[:3])):
            c = colors[i % len(colors)]
            ds.append(f"{{ data: {_js(d)}, label: '{lbl}', borderColor: '{c}', backgroundColor: '{c}22', pointRadius: 3, borderWidth: 1.5 }}")
        radar_js = f"new Chart(document.getElementById('radarChart'), {{ type: 'radar', data: {{ labels: ['市场需求','竞争程度','利润空间','海外适配','视觉传播'], datasets: [{','.join(ds)}] }}, options: {{ responsive: true, maintainAspectRatio: false, scales: {{ r: {{ min: 0, max: 100, ticks: {{ stepSize: 20, backdropColor: 'transparent' }} }} }}, plugins: {{ legend: {{ position: 'bottom', labels: {{ usePointStyle: true, boxWidth: 10, padding: 8 }} }} }} }} }});"
    else:
        radar_js = "document.getElementById('radarChart').parentElement.innerHTML = '<div class=\"empty\">暂无评分数据，AI 分析后自动显示</div>';"

    # ─── Template ───
    TPL = Template(open(Path(__file__).resolve().parent / "dashboard_template.html", encoding="utf-8").read())
    html = TPL.substitute(VARS)

    # 替换动态生成的内容
    html = html.replace("<!--TOP_ROWS-->", top_rows)
    html = html.replace("<!--TASK_ROWS-->", task_rows)
    html = html.replace("<!--RADAR_JS-->", radar_js)

    Path(output_path).write_text(html, encoding="utf-8")
    print(f"Dashboard generated: {output_path}")
    return output_path
