"""
本地仪表盘服务器 - http://localhost:8088
"""
import sys, os, json, subprocess, urllib.parse, time, socket
from http.server import HTTPServer, SimpleHTTPRequestHandler

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("CREWAI_DISABLE_TRACING", "true")

PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))
PORT = 8088

# 1688 代发参考运费（USD/kg，含处理费）
# 数据来源：1688 跨境物流/菜鸟物流公开报价（估算）
SHIPPING_RATES = {
    "US":     {"name": "美国",     "rate": 8.5,  "note": "空运普货"},
    "CA":     {"name": "加拿大",   "rate": 9.0,  "note": "空运普货"},
    "GB":     {"name": "英国",     "rate": 8.0,  "note": "空运普货"},
    "DE":     {"name": "德国",     "rate": 8.5,  "note": "空运普货"},
    "FR":     {"name": "法国",     "rate": 8.5,  "note": "空运普货"},
    "IT":     {"name": "意大利",   "rate": 8.5,  "note": "空运普货"},
    "ES":     {"name": "西班牙",   "rate": 8.5,  "note": "空运普货"},
    "RU":     {"name": "俄罗斯",   "rate": 10.0, "note": "空运普货"},
    "AU":     {"name": "澳大利亚", "rate": 9.0,  "note": "空运普货"},
    "JP":     {"name": "日本",     "rate": 7.0,  "note": "空运普货"},
    "KR":     {"name": "韩国",     "rate": 7.0,  "note": "空运普货"},
    "SG":     {"name": "新加坡",   "rate": 6.0,  "note": "空运普货"},
    "MY":     {"name": "马来西亚", "rate": 5.5,  "note": "空运普货"},
    "TH":     {"name": "泰国",     "rate": 5.5,  "note": "空运普货"},
    "VN":     {"name": "越南",     "rate": 5.5,  "note": "空运普货"},
    "PH":     {"name": "菲律宾",   "rate": 5.5,  "note": "空运普货"},
    "ID":     {"name": "印尼",     "rate": 5.5,  "note": "空运普货"},
    "default": {"name": "其他",    "rate": 8.0,  "note": "按 0.5kg 估算"},
}

DEFAULT_WEIGHT_G = 150  # 默认商品重量（克）
DEFAULT_SHIPPING_USD = 8.0  # 统一运费，保证不亏
DEFAULT_PLATFORM_FEE = 0.15
DEFAULT_PAYMENT_FEE = 0.035


class DashboardHandler(SimpleHTTPRequestHandler):
    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        params = urllib.parse.parse_qs(parsed.query)

        if path == "/api/stats":
            self._send_json(self._get_stats())
        elif path == "/api/pending":
            country = params.get("country", [None])[0]
            limit = int(params.get("limit", ["50"])[0])
            offset = int(params.get("offset", ["0"])[0])
            self._send_json(self._get_pending(country, limit, offset))
        elif path == "/api/pending/all":
            country = params.get("country", [None])[0]
            self._send_json(self._get_pending(country, 999, 0))
        elif path == "/api/product":
            pid = params.get("id", [""])[0]
            country = params.get("country", ["MY"])[0]
            self._send_json(self._get_product(pid, country))
        elif path == "/api/shipping":
            self._send_json({"ok": True, "rates": SHIPPING_RATES})
        elif path == "/api/pools":
            self._send_json(self._get_pools())
        elif path == "/api/product-images":
            pid = params.get("id", [""])[0]
            self._send_json(self._get_product_images(pid))
        elif path == "/api/pending/delete":
            pid = params.get("id", [""])[0]
            self._send_json(self._delete_pending(pid))
        elif path == "/":
            self._serve_html("data/reports/dashboard_live.html")
        else:
            # 尝试静态文件
            file_path = os.path.join(PROJECT_DIR, path.lstrip("/"))
            if os.path.exists(file_path) and os.path.isfile(file_path):
                self._serve_static(path)
            else:
                self._send_json({"error": "not found"}, 404)

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))

        if self.path == "/api/publish":
            result = self._publish_product(
                body.get("product_id", ""),
                float(body.get("price", 0)),
                int(body.get("quantity", 0)),
            )
            self._send_json(result)
        elif self.path == "/api/profit":
            result = self._calc_profit(
                float(body.get("purchase_price", 0)),
                float(body.get("shipping", DEFAULT_SHIPPING_USD)),
                float(body.get("target_margin", DEFAULT_TARGET_MARGIN)),
            )
            self._send_json(result)
        elif self.path == "/api/collect":
            result = self._trigger_collect()
            self._send_json(result)
        else:
            self._send_json({"error": "unknown"}, 404)

    # ─── API 实现 ───

    def _get_db(self):
        from core.database.db import Database
        db = Database()
        db.init()
        return db

    def _get_stats(self):
        try:
            db = self._get_db()
            c = db.connect()
            pp = c.execute("SELECT COUNT(*) FROM pending_products WHERE status='pending_review'").fetchone()[0]
            # 评分分布
            score_dist = [0, 0, 0, 0, 0]
            dist_rows = c.execute(
                "SELECT CASE WHEN score>=80 THEN 4 WHEN score>=60 THEN 3 WHEN score>=40 THEN 2 WHEN score>=20 THEN 1 ELSE 0 END, COUNT(*) "
                "FROM scanned_products WHERE score IS NOT NULL AND score >= 0 GROUP BY 1"
            ).fetchall()
            for bucket, cnt in dist_rows:
                if 0 <= int(bucket) < 5:
                    score_dist[int(bucket)] = cnt
            # 每日趋势（最近7天）
            daily_trend = {"labels": [], "scanned": [], "scored": []}
            days = c.execute(
                "SELECT date(created_at) as d, COUNT(*) as cnt, "
                "SUM(CASE WHEN score>0 THEN 1 ELSE 0 END) as scored "
                "FROM scanned_products GROUP BY d ORDER BY d DESC LIMIT 7"
            ).fetchall()
            for d, cnt, sc in reversed(days):
                daily_trend["labels"].append(str(d))
                daily_trend["scanned"].append(cnt)
                daily_trend["scored"].append(sc or 0)

            return {"ok": True, "stats": {
                "scanned": c.execute("SELECT COUNT(*) FROM scanned_products").fetchone()[0] + c.execute("SELECT COUNT(*) FROM pending_products WHERE status='pending_review' AND product_id LIKE 'daily_cli_%'").fetchone()[0],
                "scored": c.execute("SELECT COUNT(*) FROM scanned_products WHERE score>0").fetchone()[0] + c.execute("SELECT COUNT(*) FROM pending_products WHERE status='pending_review' AND product_id LIKE 'daily_cli_%'").fetchone()[0],
                "pending_review": pp,
                "published": c.execute("SELECT COUNT(*) FROM published_products").fetchone()[0],
                "winners": c.execute("SELECT COUNT(*) FROM product_pool WHERE pool_type='winner'").fetchone()[0],
                "losers": c.execute("SELECT COUNT(*) FROM product_pool WHERE pool_type='loser'").fetchone()[0],
                "testing": c.execute("SELECT COUNT(*) FROM product_pool WHERE pool_type='testing'").fetchone()[0],
                "tasks": c.execute("SELECT COUNT(*) FROM task_logs").fetchone()[0],
                "failed_tasks": c.execute("SELECT COUNT(*) FROM task_logs WHERE status='failed'").fetchone()[0],
                "score_distribution": score_dist,
                "daily_trend": daily_trend,
            }}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def _get_pending(self, country=None, limit=50, offset=0):
        try:
            from core.sync.shopify import PendingQueue
            from core.database.db import Database
            import re
            items = PendingQueue.list_by_status("pending_review")
            result = []
            db = Database(); db.init()
            c = db.connect()
            # 利润计算缓存（同采购价结果一样）
            _profit_cache = {}
            for pid, p in items:
                est_purchase_cny = 0.0
                row = c.execute(
                    "SELECT sp.price_min, sp.price_raw, sp.source_url, sp.source_product_id, sp.score, sp.verdict, sp.content_json "
                    "FROM scanned_products sp WHERE sp.source_title = ? LIMIT 1",
                    (p.source_title,)
                ).fetchone()
                source_url = p.source_url or ""
                source_pid = ""
                scanned_score = 0
                scanned_verdict = ""
                stored_img = ""
                if row:
                    if row[0] and row[0] > 0:
                        est_purchase_cny = row[0]
                    else:
                        raw = row[1] or ""
                        nums = re.findall(r'[\d.]+', raw)
                        if nums:
                            est_purchase_cny = float(nums[0])
                    source_url = row[2] or p.source_url or ""
                    source_pid = row[3] or ""
                    scanned_score = row[4] or 0
                    scanned_verdict = row[5] or ""
                    if row[6]:
                        try:
                            cj = json.loads(row[6]) if isinstance(row[6], str) else row[6]
                            stored_img = cj.get("image_url", "")
                        except:
                            pass
                
                if est_purchase_cny <= 0:
                    est_purchase_cny = 15.0

                # 缓存利润计算
                cache_key = f"{est_purchase_cny:.0f}_{(country or 'US')}"
                if cache_key not in _profit_cache:
                    ship = self._shipping_cost(country or "US", DEFAULT_WEIGHT_G)
                    _profit_cache[cache_key] = self._calc_profit_safe(est_purchase_cny, ship, country or "US")
                profit = _profit_cache[cache_key]

                display_score = scanned_score if scanned_score > 0 else (p.score if p.score != 50 else 0)
                display_verdict = scanned_verdict if scanned_verdict else (p.verdict if p.verdict != "AI generated" else "")
                result.append({
                    "id": pid,
                    "title": p.title or "",
                    "source_title": p.source_title or "",
                    "score": display_score,
                    "verdict": display_verdict,
                    "price": profit["target_price"] if profit else 0,
                    "purchase_price": round(est_purchase_cny, 2),
                    "cost": profit["total_cost"] if profit else 0,
                    "suggested_price": profit["suggested_price"] if profit else 0,
                    "net_margin_pct": profit["net_margin_pct"] if profit else 0,
                    "breakeven": profit["breakeven"] if profit else 0,
                    "source_url": source_url,
                    "source_product_id": source_pid,
                    "image_urls": p.image_urls or ([stored_img] if stored_img and stored_img.startswith("http") else []),
                })
            # 分页
            total = len(result)
            result = result[offset:offset + limit]
            return {"ok": True, "total": total, "items": result}
        except Exception as e:
            import traceback; traceback.print_exc()
            return {"ok": False, "error": str(e)}

    def _get_product(self, pid, country="MY"):
        try:
            from core.sync.shopify import PublishFlow
            from core.database.db import Database
            import re
            p = PublishFlow.review(pid)
            if not p:
                return {"ok": False, "error": "not found"}

            # 从 scanned_products 按 source_title 匹配取 CNY 采购价
            est_purchase_cny = 0.0
            source_url = p.source_url or ""
            source_pid = ""
            db2 = Database(); db2.init()
            row = db2.connect().execute(
                "SELECT sp.price_min, sp.price_raw, sp.source_url, sp.source_product_id "
                "FROM scanned_products sp WHERE sp.source_title = ? LIMIT 1",
                (p.source_title,)
            ).fetchone()
            if row:
                if row[0] and row[0] > 0:
                    est_purchase_cny = row[0]
                else:
                    raw = row[1] or ""
                    nums = re.findall(r'[\d.]+', raw)
                    if nums:
                        est_purchase_cny = float(nums[0])
                source_url = row[2] or source_url
                source_pid = row[3] or ""

            # 没有匹配到 scanned_products → 用默认采购价
            if est_purchase_cny <= 0:
                est_purchase_cny = 15.0  # 默认 ¥15 估算

            # 保守定价
            shipping_cost = self._shipping_cost(country, DEFAULT_WEIGHT_G)
            profit = self._calc_profit_safe(est_purchase_cny, shipping_cost, country)

            result = {
                "id": pid,
                "title": p.title or "",
                "bullet_points": p.bullet_points,
                "description": p.description_html or "",
                "price": profit["target_price"] if profit else 0,
                "score": p.score,
                "verdict": p.verdict or "",
                "tags": p.tags,
                "image_urls": p.image_urls,
                "source_title": p.source_title or "",
                "source_url": source_url,
                "source_product_id": source_pid,
                "status": p.status,
                "purchase_price": round(est_purchase_cny, 2),
                "shipping": round(shipping_cost, 2),
                "platform_fee": DEFAULT_PLATFORM_FEE,
                "cost_total": profit["total_cost"] if profit else 0,
                "suggested_price": profit["suggested_price"] if profit else 0,
                "net_margin_pct": profit["net_margin_pct"] if profit else 0,
                "breakeven": profit["breakeven"] if profit else 0,
                "cost_breakdown": profit["cost_breakdown"] if profit else {},
            }
            self._product_cache[pid] = (time.time(), result)
            return {"ok": True, "product": result}
        except Exception as e:
            import traceback; traceback.print_exc()
            return {"ok": False, "error": str(e)}

    def _get_pools(self):
        try:
            from core.analysis.pool_manager import PoolManager
            pm = PoolManager()
            return {"ok": True, "pools": pm.get_stats()}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def _calc_profit_safe(self, purchase_price_cny, shipping_cost=None, country="US"):
        """
        保守定价引擎 — 确保绝不亏钱
        
        规则：
        1. 包含全部成本：采购+国内运费+国际物流+包装+平台佣金15%+支付3.5%+关税5%+退货损失5%
        2. 最低净利率 ≥30%
        3. 售价 ≥ 盈亏平衡价 ×1.5
        """
        if not purchase_price_cny or purchase_price_cny <= 0:
            return None
        try:
            from core.analysis.profit_calculator import ProfitCalculator, ProfitInput
            calc = ProfitCalculator()
            ship = shipping_cost if shipping_cost else self._shipping_cost(country, DEFAULT_WEIGHT_G)

            # 从粗估开始迭代找到满足 ≥30% 净利率的售价
            base_usd = purchase_price_cny / 7.15  # CNY→USD
            test_price = round(max(base_usd * 3.5, 8.99), 2)

            for _ in range(30):
                result = calc.calculate(ProfitInput(
                    purchase_price_cny=purchase_price_cny,
                    domestic_shipping_cny=3.0,
                    international_shipping_usd=ship,
                    packaging_cost_cny=2.0,
                    target_price_usd=test_price,
                    platform_commission_pct=0.15,
                    payment_fee_pct=0.035,
                    tariff_pct=0.05,
                    return_rate_pct=0.05,
                    quantity=1,
                ))
                if result.net_margin_pct >= 30.0:
                    break
                test_price = round(test_price * 1.05, 2)

            # 取较大值：breakeven×1.5 或 满足30%净利的售价
            final_price = max(
                round(result.breakeven_price_usd * 1.5, 2),
                test_price,
            )

            # 用最终售价重新精确计算
            result = calc.calculate(ProfitInput(
                purchase_price_cny=purchase_price_cny,
                domestic_shipping_cny=3.0,
                international_shipping_usd=ship,
                packaging_cost_cny=2.0,
                target_price_usd=final_price,
                platform_commission_pct=0.15,
                payment_fee_pct=0.035,
                tariff_pct=0.05,
                return_rate_pct=0.05,
                quantity=1,
            ))

            return {
                "total_cost": round(result.total_cost_usd, 2),
                "target_price": final_price,
                "suggested_price": final_price,
                "breakeven": round(result.breakeven_price_usd, 2),
                "net_margin_pct": round(result.net_margin_pct, 1),
                "cost_breakdown": {
                    "purchase": round(result.purchase_cost_usd, 2),
                    "shipping": round(result.international_shipping_usd, 2),
                    "platform_fee": round(result.platform_fee_usd, 2),
                    "payment_fee": round(result.payment_fee_usd, 2),
                    "tariff": round(result.tariff_cost_usd, 2),
                    "return_loss": round(result.return_loss_usd, 2),
                },
            }
        except Exception:
            return None

    def _shipping_cost(self, country="US", weight_g=150):
        """根据国家和重量估算运费（USD）"""
        weight_kg = max(weight_g / 1000.0, 0.1)
        rate = SHIPPING_RATES.get(country, SHIPPING_RATES["default"])
        cost = rate["rate"] * weight_kg
        return max(cost, 3.0)  # 最低 $3 运费

    def _calc_profit(self, purchase_price, shipping, target_margin):
        """POST /api/profit — 实时利润计算（模态框预览用）"""
        try:
            from core.analysis.profit_calculator import ProfitCalculator, ProfitInput
            calc = ProfitCalculator()
            purchase_cny = purchase_price  # 已经是 CNY
            result = calc.calculate(ProfitInput(
                purchase_price_cny=purchase_cny,
                domestic_shipping_cny=3.0,
                international_shipping_usd=shipping,
                packaging_cost_cny=2.0,
                target_price_usd=purchase_cny / 7.15 * 3.5,  # 粗估售价
                platform_commission_pct=0.15,
                payment_fee_pct=0.035,
                tariff_pct=0.05,
                return_rate_pct=0.05,
            ))
            breakeven = result.breakeven_price_usd
            suggested = round(breakeven * 1.5, 2)
            return {"ok": True, "data": {
                "total_cost": round(result.total_cost_usd, 2),
                "suggested_price": suggested,
                "net_margin": round(result.net_margin_pct, 1),
                "roi": round(result.roi_pct, 1),
                "breakeven": round(breakeven, 2),
            }}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def _delete_pending(self, product_id):
        """删除待审商品（DB + JSON）"""
        try:
            from core.sync.shopify import PendingQueue
            ok = PendingQueue.delete(product_id)
            return {"ok": ok, "message": "已删除" if ok else "删除失败"}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def _trigger_collect(self):
        """后台触发 1688 采集 + AI 分析（使用 1688-cli）"""
        try:
            # 检查 1688-cli 是否可用
            import subprocess
            check = subprocess.run(
                ["cmd", "/c", "1688", "doctor", "--json"],
                capture_output=True, text=True, timeout=15,
                encoding="utf-8", errors="replace"
            )
            out = check.stdout.strip()
            start = out.find("{")
            if start >= 0:
                info = json.loads(out[start:])
                daemon_info = info.get("daemon", {})
                if not daemon_info.get("running"):
                    return {"ok": False, "error": "1688-cli 未运行，请先在终端执行: 1688 login 并扫码登录"}
                health = daemon_info.get("stats", {}).get("health", {})
                if health.get("pausedUntil"):
                    return {"ok": False, "error": "1688 需要滑块验证，请在终端执行: 1688 search \"瑜伽服\" --max 1 --headed 并拖动滑块"}
            
            script = os.path.join(PROJECT_DIR, "scripts", "start_assistant.py")
            if not os.path.exists(script):
                return {"ok": False, "error": f"脚本不存在: {script}"}
            subprocess.Popen(
                [sys.executable, script, "once"],
                cwd=PROJECT_DIR,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            return {"ok": True, "message": "采集任务已启动，约 2-5 分钟后刷新查看结果"}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def _publish_product(self, pid, price, qty):
        try:
            from core.sync.shopify import PublishFlow, PendingQueue
            from core.config.settings import shopify
            import subprocess, urllib.request, ssl
            if not shopify.SHOP_NAME or "your-store" in shopify.SHOP_NAME:
                return {"ok": False, "error": "Shopify 未配置，请先配置 .env"}

            # 发布前尝试补图（如果有1688链接且没有图片）
            product = PendingQueue.load(pid)
            if product and (not product.image_urls or not product.image_urls[0]):
                try:
                    if product.source_url and "1688" in product.source_url:
                        ctx = ssl.create_default_context()
                        ctx.check_hostname = False; ctx.verify_mode = ssl.CERT_NONE
                        req = urllib.request.Request(product.source_url, headers={
                            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                            "Referer": "https://www.1688.com/",
                        })
                        with urllib.request.urlopen(req, context=ctx, timeout=10) as resp:
                            html = resp.read().decode("utf-8", errors="ignore")
                        import re
                        imgs = re.findall(r'https?://cbu\d*\.alicdn\.com/img/[^"\'\s]+', html)
                        for img in imgs:
                            if 'icon' not in img.lower() and 'logo' not in img.lower():
                                product.image_urls = [img.split('?')[0] if '?' in img else img]
                                PendingQueue.save(product, pid)
                                break
                except: pass
                # 如果还是没图，用1688-cli搜
                if not product.image_urls or not product.image_urls[0]:
                    try:
                        r = subprocess.run(
                            ["cmd","/c","1688","search",product.source_title[:15],"--max","3","--json"],
                            capture_output=True, text=True, timeout=20, encoding="utf-8", errors="replace"
                        )
                        out = r.stdout.strip(); s = out.find("{")
                        if s >= 0:
                            data = json.loads(out[s:])
                            for item in data.get("offers", []):
                                img = item.get("image", "")
                                if img and img.startswith("http"):
                                    product.image_urls = [img]
                                    PendingQueue.save(product, pid)
                                    break
                    except: pass

            result = PublishFlow.publish(
                product_id=pid, price=price, inventory_quantity=qty,
            )
            return {"ok": True, "shopify_id": result.get("product", {}).get("id", "")}
        except Exception as e:
            import traceback; traceback.print_exc()
            return {"ok": False, "error": str(e)}

    # ─── 辅助 ───

    def _send_json(self, data, status=200):
        body = json.dumps(data, ensure_ascii=False, default=str).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    # ─── 图片/产品缓存 ───
    _image_cache = {}  # {product_id: [urls]}
    _product_cache = {}  # {product_id: (timestamp, data)}

    def _get_product_images(self, product_id):
        """精确获取指定 1688 商品的主图，绝不串图"""
        import time, re
        if product_id in self._image_cache:
            entry = self._image_cache[product_id]
            if time.time() - entry[0] < 3600:
                return {"ok": True, "image_urls": entry[1]}

        db = self._get_db()
        c = db.connect()
        row = c.execute(
            "SELECT pp.source_title, sp.source_product_id, sp.source_url FROM pending_products pp "
            "LEFT JOIN scanned_products sp ON sp.source_title = pp.source_title "
            "WHERE pp.product_id = ? LIMIT 1", (product_id,)
        ).fetchone()
        if not row:
            return {"ok": True, "image_urls": []}

        title, target_pid, source_url = row
        url = None

        # 方法1: 搜索1688，精确匹配 offerId
        if target_pid:
            try:
                from search1688api import Sync1688Session
                session = Sync1688Session()
                session.start()
                results = session.search_by_text(title[:25])
                session.close()
                if results:
                    for item in results:
                        data = item.get("data", {})
                        if str(data.get("offerId", "")) == target_pid:
                            img = data.get("offerPicUrl", "") or data.get("odPicUrl", "")
                            if img and img.startswith("http"):
                                url = img
                                break
            except Exception:
                pass

        # 方法2: 没匹配到 → 直接从 1688 商品页抓图
        if not url and source_url:
            try:
                import urllib.request, ssl
                ctx = ssl.create_default_context()
                ctx.check_hostname = False
                ctx.verify_mode = ssl.CERT_NONE
                req = urllib.request.Request(source_url, headers={
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                    "Accept": "text/html,application/xhtml+xml",
                })
                with urllib.request.urlopen(req, context=ctx, timeout=10) as resp:
                    page = resp.read().decode("utf-8", errors="ignore")
                imgs = re.findall(r'(?:offerPicUrl|src)\s*[:=]\s*["\'](https?://[^"\']+\.(?:jpg|jpeg|png|webp))["\']', page, re.I)
                if not imgs:
                    imgs = re.findall(r'https?://cbu\d+\.alicdn\.com/img/[^"\'\s]+', page)
                if imgs:
                    url = imgs[0]
            except Exception:
                pass

        urls = [url] if url else []
        self._image_cache[product_id] = (time.time(), urls)
        return {"ok": True, "image_urls": urls}

    def _serve_html(self, rel_path):
        fp = os.path.join(PROJECT_DIR, rel_path)
        if not os.path.exists(fp):
            self._send_json({"error": "dashboard not found"}, 404)
            return
        with open(fp, "rb") as f:
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(f.read())

    def _serve_static(self, path):
        fp = os.path.join(PROJECT_DIR, path.lstrip("/"))
        if not os.path.exists(fp):
            self._send_json({"error": "not found"}, 404)
            return
        ctype = "application/octet-stream"
        if path.endswith(".html") or path.endswith(".htm"): ctype = "text/html; charset=utf-8"
        elif path.endswith(".js"): ctype = "application/javascript"
        elif path.endswith(".css"): ctype = "text/css"
        elif path.endswith(".png"): ctype = "image/png"
        elif path.endswith(".jpg") or path.endswith(".jpeg"): ctype = "image/jpeg"
        with open(fp, "rb") as f:
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.end_headers()
            self.wfile.write(f.read())

    def log_message(self, format, *args):
        msg = str(args[0]) if args else ""
        if "cookie" not in msg.lower() and "token" not in msg.lower() and "heartbeat" not in msg.lower():
            print(f"  {args[0]}")


def main():
    print(f"\n  跨境电商 AI 仪表盘")
    print(f"  {'='*40}")
    print(f"  打开浏览器访问: http://localhost:{PORT}")
    print(f"  按 Ctrl+C 停止服务\n")
    server = HTTPServer(("0.0.0.0", PORT), DashboardHandler)
    server.socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n  服务已停止")
        server.server_close()

if __name__ == "__main__":
    main()
