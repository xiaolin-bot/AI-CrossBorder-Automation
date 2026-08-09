"""
SQLite 数据库管理器

三张表:
  task_logs           — 每日任务执行日志
  scanned_products    — 扫描到的商品及评分结果
  published_products  — 已发布的商品记录

用法:
  db = Database()
  db.init()
  db.insert_task_log(...)
  db.get_pending_products()
"""

import json
import sqlite3
import logging
from datetime import datetime
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

DB_PATH = Path("data/crossborder.db")


class Database:
    def __init__(self, db_path: str = None):
        self.db_path = db_path or str(DB_PATH)
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._conn: Optional[sqlite3.Connection] = None

    def connect(self) -> sqlite3.Connection:
        if self._conn is None:
            self._conn = sqlite3.connect(self.db_path)
            self._conn.row_factory = sqlite3.Row
            self._conn.execute("PRAGMA journal_mode=WAL")
        return self._conn

    def close(self):
        if self._conn:
            self._conn.close()
            self._conn = None

    # ---- 初始化 ----

    def init(self):
        """创建表结构（幂等）+ 增量迁移"""
        conn = self.connect()
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS task_logs (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                task_name       TEXT NOT NULL,
                status          TEXT NOT NULL DEFAULT 'running',
                started_at      TEXT NOT NULL,
                completed_at    TEXT,
                categories      TEXT,
                products_scanned INTEGER DEFAULT 0,
                products_selected INTEGER DEFAULT 0,
                error_message   TEXT,
                created_at      TEXT DEFAULT (datetime('now','localtime'))
            );

            CREATE TABLE IF NOT EXISTS scanned_products (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                task_id         INTEGER NOT NULL,
                source_url      TEXT,
                source_title    TEXT,
                price_raw       TEXT,
                score           INTEGER DEFAULT 0,
                verdict         TEXT,
                status          TEXT DEFAULT 'pending',
                analysis_json   TEXT,
                content_json    TEXT,
                shopify_id      TEXT,
                created_at      TEXT DEFAULT (datetime('now','localtime')),
                FOREIGN KEY (task_id) REFERENCES task_logs(id)
            );

            CREATE TABLE IF NOT EXISTS published_products (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                scanned_id      INTEGER UNIQUE,
                shopify_id      TEXT,
                title           TEXT,
                price           REAL,
                sku             TEXT,
                status          TEXT DEFAULT 'active',
                published_at    TEXT DEFAULT (datetime('now','localtime')),
                FOREIGN KEY (scanned_id) REFERENCES scanned_products(id)
            );

            -- P2: 销售数据
            CREATE TABLE IF NOT EXISTS sales_data (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                product_id      TEXT NOT NULL,
                shopify_product_id TEXT DEFAULT '',
                order_id        TEXT,
                order_created_at TEXT,
                quantity        INTEGER DEFAULT 0,
                total_price     REAL DEFAULT 0.0,
                discount        REAL DEFAULT 0.0,
                refund          REAL DEFAULT 0.0,
                currency        TEXT DEFAULT 'USD',
                synced_at       TEXT DEFAULT (datetime('now','localtime'))
            );

            -- P2: 商品池 (测试池 / 赢家池 / 输家池)
            CREATE TABLE IF NOT EXISTS product_pool (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                scanned_id      INTEGER,
                pool_type       TEXT NOT NULL DEFAULT 'candidate',
                stage           TEXT NOT NULL DEFAULT 'discovered',
                title           TEXT DEFAULT '',
                score           INTEGER DEFAULT 0,
                verdict         TEXT DEFAULT '',
                source_url      TEXT DEFAULT '',
                source_platform TEXT DEFAULT '',
                profit_net_margin REAL DEFAULT 0.0,
                profit_roi      REAL DEFAULT 0.0,
                sales_total     REAL DEFAULT 0.0,
                sales_units     INTEGER DEFAULT 0,
                ad_spend        REAL DEFAULT 0.0,
                is_winner       INTEGER DEFAULT 0,
                notes           TEXT DEFAULT '',
                promoted_at     TEXT,
                created_at      TEXT DEFAULT (datetime('now','localtime')),
                FOREIGN KEY (scanned_id) REFERENCES scanned_products(id)
            );

            -- P1.5: 人工审核队列 (替代 data/pending/*.json)
            CREATE TABLE IF NOT EXISTS pending_products (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                product_id      TEXT NOT NULL UNIQUE,
                status          TEXT NOT NULL DEFAULT 'pending_review',
                source_url      TEXT DEFAULT '',
                source_title    TEXT DEFAULT '',
                score           INTEGER DEFAULT 0,
                verdict         TEXT DEFAULT '',
                title           TEXT DEFAULT '',
                description_html TEXT DEFAULT '',
                bullet_points   TEXT DEFAULT '[]',
                price           REAL DEFAULT 0.0,
                compare_at_price REAL,
                category        TEXT DEFAULT '',
                tags            TEXT DEFAULT '[]',
                seo_title       TEXT DEFAULT '',
                seo_description TEXT DEFAULT '',
                image_urls      TEXT DEFAULT '[]',
                image_alts      TEXT DEFAULT '[]',
                sku             TEXT DEFAULT '',
                inventory_qty   INTEGER DEFAULT 0,
                weight          REAL DEFAULT 0.0,
                weight_unit     TEXT DEFAULT 'kg',
                scanned_id      INTEGER,
                reviewed_at     TEXT,
                reviewer        TEXT DEFAULT '',
                review_note     TEXT DEFAULT '',
                published_at    TEXT,
                shopify_id      TEXT DEFAULT '',
                created_at      TEXT DEFAULT (datetime('now','localtime')),
                FOREIGN KEY (scanned_id) REFERENCES scanned_products(id)
            );
        """)
        conn.commit()
        self._migrate()

    def _migrate(self):
        """
        增量数据库迁移 — 添加新列（幂等）

        每步迁移只添加列，不删除/修改已有列，保证向后兼容。
        """
        conn = self.connect()
        migrations = [
            # P1.3: 商品去重相关字段
            ("scanned_products", "source_platform",
             "ALTER TABLE scanned_products ADD COLUMN source_platform TEXT DEFAULT ''"),
            ("scanned_products", "source_product_id",
             "ALTER TABLE scanned_products ADD COLUMN source_product_id TEXT DEFAULT ''"),
            ("scanned_products", "title_fingerprint",
             "ALTER TABLE scanned_products ADD COLUMN title_fingerprint TEXT DEFAULT ''"),
            ("scanned_products", "price_min",
             "ALTER TABLE scanned_products ADD COLUMN price_min REAL DEFAULT 0.0"),
            ("scanned_products", "price_max",
             "ALTER TABLE scanned_products ADD COLUMN price_max REAL DEFAULT 0.0"),
            ("scanned_products", "currency",
             "ALTER TABLE scanned_products ADD COLUMN currency TEXT DEFAULT 'CNY'"),
            # P1.6: 任务 checkpoint
            ("task_logs", "checkpoint_json",
             "ALTER TABLE task_logs ADD COLUMN checkpoint_json TEXT DEFAULT ''"),
            # P2: 商品生命周期状态扩展
            ("scanned_products", "lifecycle_stage",
             "ALTER TABLE scanned_products ADD COLUMN lifecycle_stage TEXT DEFAULT 'discovered'"),
            ("scanned_products", "winner_score",
             "ALTER TABLE scanned_products ADD COLUMN winner_score REAL DEFAULT 0.0"),
        ]

        for table, column, ddl in migrations:
            try:
                # 检查列是否已存在
                col_info = conn.execute(
                    f"PRAGMA table_info({table})"
                ).fetchall()
                existing_cols = {r["name"] for r in col_info}
                if column not in existing_cols:
                    conn.execute(ddl)
                    logger.info(f"  [迁移] {table}.{column} 已添加")
            except Exception as e:
                logger.debug(f"  [迁移跳过] {table}.{column}: {e}")

        # 创建去重索引 (幂等)
        indexes = [
            ("idx_scanned_source_url",
             "CREATE UNIQUE INDEX IF NOT EXISTS idx_scanned_source_url ON scanned_products(source_url) WHERE source_url != ''"),
            ("idx_scanned_source_plat_id",
             "CREATE UNIQUE INDEX IF NOT EXISTS idx_scanned_source_plat_id ON scanned_products(source_platform, source_product_id) WHERE source_product_id != ''"),
            ("idx_scanned_fingerprint",
             "CREATE INDEX IF NOT EXISTS idx_scanned_fingerprint ON scanned_products(title_fingerprint)"),
        ]
        for idx_name, idx_ddl in indexes:
            try:
                conn.execute(idx_ddl)
            except Exception as e:
                logger.debug(f"  [索引跳过] {idx_name}: {e}")

        conn.commit()

    # ---- Task Logs ----

    def start_task(self, task_name: str, categories: str = "") -> int:
        """记录任务开始，返回 task_id"""
        conn = self.connect()
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        cur = conn.execute(
            "INSERT INTO task_logs (task_name, status, started_at, categories) VALUES (?,?,?,?)",
            (task_name, "running", now, categories),
        )
        conn.commit()
        return cur.lastrowid

    def complete_task(self, task_id: int, scanned: int = 0, selected: int = 0, error: str = ""):
        """记录任务完成/失败"""
        conn = self.connect()
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        status = "failed" if error else "completed"
        conn.execute(
            "UPDATE task_logs SET status=?, completed_at=?, products_scanned=?, products_selected=?, error_message=? WHERE id=?",
            (status, now, scanned, selected, error, task_id),
        )
        conn.commit()

    def get_recent_tasks(self, limit: int = 10) -> list[sqlite3.Row]:
        """最近任务记录"""
        conn = self.connect()
        return conn.execute(
            "SELECT * FROM task_logs ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()

    # ---- Scanned Products ----

    def save_scanned_product(
        self,
        task_id: int,
        source_url: str,
        source_title: str,
        price_raw: str,
        score: int,
        verdict: str,
        analysis_json: str = "",
        content_json: str = "",
        source_platform: str = "",
        source_product_id: str = "",
        title_fingerprint: str = "",
        price_min: float = 0.0,
        price_max: float = 0.0,
        currency: str = "CNY",
    ) -> Optional[int]:
        conn = self.connect()
        try:
            cur = conn.execute(
                """INSERT OR IGNORE INTO scanned_products 
                   (task_id, source_url, source_title, price_raw, score, verdict, status,
                    analysis_json, content_json,
                    source_platform, source_product_id, title_fingerprint,
                    price_min, price_max, currency)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (task_id, source_url, source_title, price_raw, score, verdict, "pending",
                 analysis_json, content_json,
                 source_platform, source_product_id, title_fingerprint,
                 price_min, price_max, currency),
            )
            conn.commit()
            return cur.lastrowid if cur.lastrowid else None
        except Exception as e:
            logger.warning(f"保存商品跳过（可能重复）: {source_title[:30]} - {e}")
            return None

    def update_product_status(self, product_id: int, status: str, shopify_id: str = ""):
        conn = self.connect()
        if shopify_id:
            conn.execute("UPDATE scanned_products SET status=?, shopify_id=? WHERE id=?",
                         (status, shopify_id, product_id))
        else:
            conn.execute("UPDATE scanned_products SET status=? WHERE id=?", (status, product_id))
        conn.commit()

    def get_pending_products(self) -> list[sqlite3.Row]:
        conn = self.connect()
        return conn.execute(
            "SELECT * FROM scanned_products WHERE status='pending' ORDER BY score DESC"
        ).fetchall()

    def get_top_products(self, task_id: int, top_n: int = 20) -> list[sqlite3.Row]:
        conn = self.connect()
        return conn.execute(
            "SELECT * FROM scanned_products WHERE task_id=? ORDER BY score DESC LIMIT ?",
            (task_id, top_n),
        ).fetchall()

    # ---- Published ----

    def save_normalized_product(self, task_id: int, product: "NormalizedProduct",
                                  score: int = 0, verdict: str = "") -> int:
        """
        保存标准化商品到数据库（含去重字段）

        Args:
            task_id: 任务 ID
            product: NormalizedProduct 实例
            score: AI 评分
            verdict: 结论

        Returns:
            新记录的 id
        """
        from core.acquisition.dedup import generate_title_fingerprint
        return self.save_scanned_product(
            task_id=task_id,
            source_url=product.source_url,
            source_title=product.title,
            price_raw=f"{product.currency}{product.price_min}-{product.currency}{product.price_max}",
            score=score,
            verdict=verdict,
            source_platform=product.source_platform,
            source_product_id=product.source_product_id,
            title_fingerprint=generate_title_fingerprint(product.title),
            price_min=product.price_min,
            price_max=product.price_max,
            currency=product.currency,
        )

    # ---- Pending Products (P1.5: 替换 data/pending/*.json) ----

    def save_pending_product(self, product_id: str, title: str, description_html: str,
                               bullet_points: list[str] = None, price: float = 0.0,
                               source_url: str = "", source_title: str = "",
                               score: int = 0, verdict: str = "",
                               tags: list[str] = None, image_urls: list[str] = None,
                               scanned_id: int = None) -> int:
        """保存待审商品到数据库"""
        conn = self.connect()
        # 使用 INSERT OR REPLACE 以支持更新
        cur = conn.execute(
            """INSERT OR REPLACE INTO pending_products
               (product_id, status, source_url, source_title, score, verdict,
                title, description_html, bullet_points, price,
                tags, image_urls, scanned_id, reviewed_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                product_id, "pending_review",
                source_url, source_title, score, verdict,
                title, description_html,
                json.dumps(bullet_points or [], ensure_ascii=False),
                price,
                json.dumps(tags or [], ensure_ascii=False),
                json.dumps(image_urls or [], ensure_ascii=False),
                scanned_id, None,
            ),
        )
        conn.commit()
        return cur.lastrowid

    def get_pending_review_list(self) -> list[sqlite3.Row]:
        """获取所有待审商品"""
        conn = self.connect()
        return conn.execute(
            "SELECT * FROM pending_products WHERE status='pending_review' ORDER BY score DESC"
        ).fetchall()

    def get_pending_by_id(self, product_id: str) -> Optional[sqlite3.Row]:
        """按 product_id 查找待审商品"""
        conn = self.connect()
        return conn.execute(
            "SELECT * FROM pending_products WHERE product_id=?", (product_id,)
        ).fetchone()

    def update_pending_status(self, product_id: str, status: str,
                               reviewer: str = "", review_note: str = "",
                               shopify_id: str = ""):
        """更新待审商品状态"""
        conn = self.connect()
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        if status in ("approved", "rejected"):
            conn.execute(
                "UPDATE pending_products SET status=?, reviewed_at=?, reviewer=?, review_note=? WHERE product_id=?",
                (status, now, reviewer, review_note, product_id),
            )
        elif status == "published":
            conn.execute(
                "UPDATE pending_products SET status=?, published_at=?, shopify_id=? WHERE product_id=?",
                (status, now, shopify_id, product_id),
            )
        elif status == "failed":
            conn.execute(
                "UPDATE pending_products SET status=?, review_note=? WHERE product_id=?",
                (status, review_note, product_id),
            )
        else:
            conn.execute(
                "UPDATE pending_products SET status=? WHERE product_id=?",
                (status, product_id),
            )
        conn.commit()

    def delete_pending_by_id(self, product_id: str):
        """删除待审记录"""
        conn = self.connect()
        conn.execute("DELETE FROM pending_products WHERE product_id=?", (product_id,))
        conn.commit()

    def migrate_pending_json_to_db(self) -> int:
        """
        将 data/pending/*.json 迁移到 pending_products 表

        Returns:
            迁移的记录数
        """
        import glob as _glob
        pending_dir = Path("data/pending")
        if not pending_dir.exists():
            return 0

        count = 0
        for f in sorted(pending_dir.glob("*.json")):
            try:
                data = json.loads(f.read_text(encoding="utf-8"))
                pid = f.stem
                self.save_pending_product(
                    product_id=pid,
                    title=data.get("title", ""),
                    description_html=data.get("description_html", ""),
                    bullet_points=data.get("bullet_points", []),
                    price=float(data.get("price", 0)),
                    source_url=data.get("source_url", ""),
                    source_title=data.get("source_title", ""),
                    score=int(data.get("score", 0)),
                    verdict=data.get("verdict", ""),
                    tags=data.get("tags", []),
                    image_urls=data.get("image_urls", []),
                )
                if data.get("status") == "published":
                    self.update_pending_status(pid, "published", shopify_id=data.get("shopify_id", ""))
                count += 1
            except Exception as e:
                logger.warning(f"迁移失败 {f.name}: {e}")
        logger.info(f"待审队列迁移完成: {count} 条 JSON → SQLite")
        return count

    # ---- Task Checkpoint (P1.6) ----

    def save_checkpoint(self, task_id: int, checkpoint_data: dict):
        """保存任务 checkpoint"""
        conn = self.connect()
        conn.execute(
            "UPDATE task_logs SET checkpoint_json=? WHERE id=?",
            (json.dumps(checkpoint_data, ensure_ascii=False), task_id),
        )
        conn.commit()

    def load_checkpoint(self, task_id: int) -> Optional[dict]:
        """加载任务 checkpoint"""
        conn = self.connect()
        row = conn.execute(
            "SELECT checkpoint_json FROM task_logs WHERE id=?", (task_id,)
        ).fetchone()
        if row and row["checkpoint_json"]:
            try:
                return json.loads(row["checkpoint_json"])
            except (json.JSONDecodeError, TypeError):
                pass
        return None

    def pause_task(self, task_id: int, checkpoint_data: dict = None):
        """暂停任务"""
        if checkpoint_data:
            self.save_checkpoint(task_id, checkpoint_data)
        conn = self.connect()
        conn.execute(
            "UPDATE task_logs SET status='paused' WHERE id=?", (task_id,)
        )
        conn.commit()

    def get_task_by_id(self, task_id: int) -> Optional[sqlite3.Row]:
        """获取任务详情"""
        conn = self.connect()
        return conn.execute(
            "SELECT * FROM task_logs WHERE id=?", (task_id,)
        ).fetchone()

    def get_unfinished_tasks(self) -> list[sqlite3.Row]:
        """获取未完成的任务 (可用于恢复)"""
        conn = self.connect()
        return conn.execute(
            "SELECT * FROM task_logs WHERE status IN ('running','paused') ORDER BY id DESC"
        ).fetchall()

    def save_published(self, scanned_id: int, shopify_id: str, title: str, price: float, sku: str = ""):
        conn = self.connect()
        conn.execute(
            "INSERT OR REPLACE INTO published_products (scanned_id, shopify_id, title, price, sku) VALUES (?,?,?,?,?)",
            (scanned_id, shopify_id, title, price, sku),
        )
        conn.commit()
