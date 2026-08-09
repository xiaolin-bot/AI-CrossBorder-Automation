"""
每日任务执行器

7 步流程:
  1. scan       — 扫描指定类别商品
  2. fetch      — 获取商品详情 (最多 100 个)
  3. ai_filter  — AI 评分筛选
  4. top20      — 生成 Top 20 推荐
  5. notify     — 通知管理员
  6. select     — 人工选择 (待审队列)
  7. generate   — 生成 Listing → 人工确认 → 发布

用法:
  runner = DailyTaskRunner()
  runner.run_all(categories=["蓝牙耳机", "手机壳"])
"""

import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Optional

from core.database.db import Database
from core.analysis.scorer import ScoringCrew
from core.analysis.content_generator import ContentGenerationCrew
from core.sync.shopify import PublishFlow

logger = logging.getLogger(__name__)

CONFIG_PATH = Path("config/categories.json")


def load_categories() -> list[dict]:
    """加载类别配置"""
    if not CONFIG_PATH.exists():
        logger.warning(f"类别配置文件不存在: {CONFIG_PATH}")
        return []
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        config = json.load(f)
    return [c for c in config.get("categories", []) if c.get("enabled", False)]


# 从 data/raw/ 读取已有商品数据
def _load_raw_products() -> list[dict]:
    """从 data/raw/ 目录加载已有的 JSON 商品数据"""
    products = []
    raw_dir = Path("data/raw")
    if raw_dir.exists():
        for f in raw_dir.glob("*.json"):
            try:
                data = json.loads(f.read_text(encoding="utf-8"))
                if isinstance(data, list):
                    products.extend(data[:20])
            except Exception:
                continue
    return products


class DailyTaskRunner:
    """
    每日商品扫描与分析任务

    每个步骤有独立异常处理，失败不影响后续步骤
    """

    def __init__(self, db: Optional[Database] = None):
        self.db = db or Database()
        self.db.init()
        self.scorer = ScoringCrew(verbose=False)
        self.generator = ContentGenerationCrew(verbose=False)

    # ============================================================
    # 主入口
    # ============================================================

    def run_all(self, categories: list[dict] = None):
        """执行完整 7 步流程（含 checkpoint）"""
        if categories is None:
            categories = load_categories()

        if not categories:
            logger.warning("没有启用的类别，跳过任务")
            return

        task_id = self.db.start_task(
            "daily_scan",
            ",".join(c["keyword"] for c in categories),
        )
        logger.info(f"每日任务开始 [ID={task_id}], 类别: {[c['keyword'] for c in categories]}")

        all_scanned = 0
        all_selected = 0
        error_msg = ""

        try:
            # Step 1-2: 扫描商品
            for cat in categories:
                kw = cat["keyword"]
                logger.info(f"[Step 1-2] 扫描类别: {kw}")

                raw_products = self._scan_category(kw, cat)
                self._log_products(task_id, raw_products, cat)
                all_scanned += len(raw_products)

            # checkpoint: 扫描完成
            self.db.save_checkpoint(task_id, {
                "step": "scanned",
                "scanned": all_scanned,
            })
            logger.info(f"  [Checkpoint] 扫描阶段完成, 共 {all_scanned} 个商品")

            # Step 3: AI 筛选评分
            logger.info(f"[Step 3] AI 筛选评分...")
            scored = self._ai_filter(task_id)
            all_selected += scored

            # checkpoint: 评分完成
            self.db.save_checkpoint(task_id, {
                "step": "scored",
                "scanned": all_scanned,
                "selected": all_selected,
            })

            # Step 4: 生成 Top 20
            logger.info(f"[Step 4] 生成 Top 20...")
            top = self._generate_top(task_id, 50)

            # Step 5: 通知管理员
            logger.info(f"[Step 5] 发送通知...")
            self._notify(task_id, top, all_scanned, all_selected)

            # checkpoint: Top 生成完成
            self.db.save_checkpoint(task_id, {
                "step": "top_generated",
                "scanned": all_scanned,
                "selected": all_selected,
                "top_count": len(top),
            })

            # Step 6-7: 生成 Top 商品的 Listing 并存入待审队列
            listing_count = min(100, len(top))
            logger.info(f"[Step 6-7] 为 Top {listing_count} 商品生成 Listing...")
            for i, product in enumerate(top[:listing_count]):
                self._generate_listing(task_id, product)
                # 每个商品处理完保存 checkpoint
                self.db.save_checkpoint(task_id, {
                    "step": "listing_generation",
                    "scanned": all_scanned,
                    "selected": all_selected,
                    "listing_index": i + 1,
                    "listing_total": listing_count,
                    "last_product_id": product.get("id"),
                })

            logger.info(f"每日任务完成 [ID={task_id}]: 扫描 {all_scanned}, Top {len(top)}")

        except Exception as e:
            error_msg = f"{type(e).__name__}: {e}"
            logger.error(f"每日任务失败: {error_msg}", exc_info=True)

        finally:
            self.db.complete_task(task_id, all_scanned, all_selected, error_msg)

    def resume(self, task_id: int):
        """
        恢复中断的任务

        从 checkpoint 读取上次进度，只处理未完成的项目。

        Args:
            task_id: 要恢复的任务 ID
        """
        task = self.db.get_task_by_id(task_id)
        if task is None:
            logger.error(f"任务不存在: {task_id}")
            return False

        if task["status"] not in ("running", "paused", "failed"):
            logger.warning(f"任务状态无需恢复: {task['status']}")
            return False

        checkpoint = self.db.load_checkpoint(task_id)
        logger.info(f"恢复任务 [ID={task_id}], checkpoint: {checkpoint}")

        if checkpoint is None:
            logger.warning("无 checkpoint, 重新执行整个任务")
            categories = load_categories()
            self.run_all(categories)
            return True

        step = checkpoint.get("step", "")
        logger.info(f"从 checkpoint 恢复: step={step}")

        if step == "scanned":
            # 已扫描未评分 → 执行评分
            scored = self._ai_filter(task_id)
            top = self._generate_top(task_id, 50)
            self._notify(task_id, top, checkpoint.get("scanned", 0), scored)
            listing_count = min(100, len(top))
            for i, product in enumerate(top[:listing_count]):
                self._generate_listing(task_id, product)
                self.db.save_checkpoint(task_id, {
                    "step": "listing_generation",
                    "scanned": checkpoint.get("scanned", 0),
                    "selected": scored,
                    "listing_index": i + 1,
                    "listing_total": listing_count,
                })
            self.db.complete_task(task_id, checkpoint.get("scanned", 0), scored)
            logger.info(f"任务恢复完成 [ID={task_id}]")
            return True

        elif step == "scored":
            # 已评分未生成 listing
            top = self._generate_top(task_id, 50)
            self._notify(task_id, top, checkpoint.get("scanned", 0), checkpoint.get("selected", 0))
            listing_count = min(100, len(top))
            for i, product in enumerate(top[:listing_count]):
                self._generate_listing(task_id, product)
                self.db.save_checkpoint(task_id, {
                    "step": "listing_generation",
                    "scanned": checkpoint.get("scanned", 0),
                    "selected": checkpoint.get("selected", 0),
                    "listing_index": i + 1,
                    "listing_total": listing_count,
                })
            self.db.complete_task(task_id, checkpoint.get("scanned", 0), checkpoint.get("selected", 0))
            logger.info(f"任务恢复完成 [ID={task_id}]")
            return True

        elif step == "listing_generation":
            # 部分 listing 已生成 — 跳过已生成的，继续未完成的
            top = self._generate_top(task_id, 50)
            last_idx = checkpoint.get("listing_index", 0)
            listing_count = checkpoint.get("listing_total", min(50, len(top)))
            remaining = top[last_idx:listing_count]
            for i, product in enumerate(remaining):
                self._generate_listing(task_id, product)
                self.db.save_checkpoint(task_id, {
                    **checkpoint,
                    "listing_index": last_idx + i + 1,
                    "last_product_id": product.get("id"),
                })
            self._notify(task_id, top, checkpoint.get("scanned", 0), checkpoint.get("selected", 0))
            self.db.complete_task(task_id, checkpoint.get("scanned", 0), checkpoint.get("selected", 0))
            logger.info(f"任务恢复完成 [ID={task_id}]")
            return True

        else:
            logger.warning(f"未知 checkpoint step: {step}, 重新执行")
            categories = load_categories()
            self.run_all(categories)
            return True

    # ============================================================
    # 每一步的具体实现
    # ============================================================

    def _scan_category(self, keyword: str, config: dict) -> list[dict]:
        """
        Step 1-2: 扫描一个类别

        优先从 data/raw/ 目录读取已有的 JSON 数据，
        如果没有则使用 1688 API 直接采集。

        Returns:
            商品 dict 列表（含 title/price/sales/url 等字段）
        """
        products = _load_raw_products()

        # 如果没有缓存数据，直接用 1688 API 采集
        if not products:
            logger.info(f"  无缓存数据，调用 1688 API 采集: {keyword}")
            try:
                from core.acquisition.sources.source_1688 import _1688DataSource
                source = _1688DataSource()
                normalized = source.search_products(keyword, max_results=20)
                if normalized:
                    products = [
                        {
                            "title": p.title,
                            "price": f"¥{p.price_min}" if p.price_min else "",
                            "url": p.source_url,
                            "sales": str(p.monthly_sales or ""),
                            "supplier": p.supplier_name,
                            "image_url": p.image_urls[0] if p.image_urls else "",
                            "source_platform": p.source_platform,
                            "source_product_id": p.source_product_id,
                        }
                        for p in normalized
                    ]
                    logger.info(f"  1688 API 采集到 {len(products)} 个商品")
            except Exception as e:
                logger.warning(f"  1688 API 采集失败: {e}")

        if not products:
            error_msg = (
                f"未采集到任何商品数据 (keyword={keyword})。"
            )
            logger.error(error_msg)
            raise RuntimeError(error_msg)

        logger.info(f"  共 {len(products)} 个商品 (keyword={keyword})")
        return products[:20]

    def _log_products(self, task_id: int, products: list[dict], config: dict):
        """将原始商品记录到数据库（含1688图片URL）"""
        import json
        for p in products:
            img_url = p.get("image_url", "") or ""
            content = json.dumps({"image_url": img_url}, ensure_ascii=False) if img_url else ""
            self.db.save_scanned_product(
                task_id=task_id,
                source_url=p.get("url", ""),
                source_title=p.get("title", "未知商品"),
                price_raw=p.get("price", ""),
                score=0,
                verdict="pending",
                content_json=content,
                source_platform=p.get("source_platform", ""),
                source_product_id=p.get("source_product_id", ""),
            )

    def _ai_filter(self, task_id: int) -> int:
        """
        Step 3: AI 筛选评分

        对 task 下所有未评分的商品执行 ScoringCrew
        每个商品最多 45 秒超时，超时自动跳过
        """
        from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout
        conn = self.db.connect()
        rows = conn.execute(
            "SELECT id, source_title, source_url, price_raw FROM scanned_products WHERE task_id=? AND score=0",
            (task_id,),
        ).fetchall()

        scored_count = 0
        for row in rows:
            try:
                product_data = json.dumps({
                    "title": row["source_title"],
                    "price": row["price_raw"],
                    "url": row["source_url"],
                }, ensure_ascii=False)

                report = None
                with ThreadPoolExecutor(max_workers=1) as executor:
                    future = executor.submit(self.scorer.run, product_data)
                    try:
                        report = future.result(timeout=45)
                    except FutureTimeout:
                        logger.warning(f"  ⏰ 评分超时 {row['source_title'][:30]}... → 跳过")
                        report = None

                if report is None:
                    # 超时跳过，标记为 0 分
                    conn.execute(
                        "UPDATE scanned_products SET score=0, verdict='timeout' WHERE id=?",
                        (row["id"],),
                    )
                else:
                    conn.execute(
                        "UPDATE scanned_products SET score=?, verdict=?, analysis_json=? WHERE id=?",
                        (report.total_score, report.verdict,
                         report.model_dump_json(ensure_ascii=False), row["id"]),
                    )
                conn.commit()
                scored_count += 1
                logger.info(f"  {'✅' if report else '⏭️'} 评分完成: {row['source_title'][:30]}... → {report.total_score if report else 'timeout'}/100")

            except Exception as e:
                logger.warning(f"  ⚠️ 评分失败 {row['source_title'][:20]}: {e}")

        logger.info(f"  AI 评分: {scored_count}/{len(rows)}")
        return scored_count

    def _generate_top(self, task_id: int, top_n: int = 20) -> list:
        """Step 4: 按评分排序，取 Top N"""
        rows = self.db.get_top_products(task_id, top_n)
        top = [dict(r) for r in rows]
        logger.info(f"  Top {len(top)} 商品生成完成")
        for i, p in enumerate(top, 1):
            logger.info(f"    #{i}: {p['source_title'][:30]}... ({p['score']}/100)")
        return top

    def _notify(self, task_id: int, top_products: list, scanned: int, selected: int):
        """
        Step 5: 通知管理员

        当前: 写入日志文件 + 打印摘要
        扩展: 可接入 Slack/Telegram/Email
        """
        summary = [
            f"=== 每日任务摘要 [ID={task_id}] ===",
            f"时间: {datetime.now().strftime('%Y-%m-%d %H:%M')}",
            f"扫描商品: {scanned}",
            f"AI 评分: {selected}",
            f"Top 20 最低分: {top_products[-1]['score'] if top_products else 0}/100",
            f"Top 20 最高分: {top_products[0]['score'] if top_products else 0}/100",
        ]

        if top_products:
            summary.append("\n推荐商品:")
            for i, p in enumerate(top_products[:5], 1):
                summary.append(f"  {i}. {p['source_title'][:40]} — {p['score']}/100")

        summary.append("\n下一步: python scripts/publish_product.py list")
        summary.append("=" * 40)

        text = "\n".join(summary)
        logger.info(f"\n{text}")

        # 写入日志文件
        log_path = Path(f"data/logs/daily_{datetime.now().strftime('%Y%m%d')}.log")
        log_path.parent.mkdir(parents=True, exist_ok=True)
        log_path.write_text(text, encoding="utf-8")

    def _generate_listing(self, task_id: int, product: dict):
        """
        Step 6-7: 为 Top 商品生成 Listing 并存入待审队列

        Step 6 (人工选择) 在 CLI 中完成:
          python scripts/publish_product.py view <id>
        """
        try:
            product_data = json.dumps({
                "title": product["source_title"],
                "price": product["price_raw"],
            }, ensure_ascii=False)

            content = self.generator.run(product_data)

            # 存入待审队列
            PublishFlow.prepare(
                content=content,
                source_title=product["source_title"],
                product_id=f"daily_{task_id}_{product['id']}",
            )

            # 更新数据库状态
            self.db.update_product_status(product["id"], "listing_generated")
            logger.info(f"  ✅ Listing 生成完成: {content.product_title[:40]}...")

        except Exception as e:
            logger.warning(f"  ⚠️ Listing 生成失败 {product.get('source_title','')[:20]}: {e}")
