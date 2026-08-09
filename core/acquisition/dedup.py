"""
商品去重引擎

去重策略（优先级从高到低）:
  1. source_url — 同一数据源的同一条 URL 只入库一次
  2. source_product_id — 同一数据源的同一商品 ID 只入库一次
  3. title 归一化指纹 — 不同 URL 但标题高度相似视为同一商品
  4. 图片哈希 (预留) — 图片内容相似的商品合并

用法:
  dedup = Deduplicator(db)
  if not dedup.is_duplicate(product):
      dedup.save(product)
"""

import hashlib
import logging
import re
from typing import Optional

from core.acquisition.sources.base import NormalizedProduct

logger = logging.getLogger(__name__)


# ============================================================
# 标题指纹生成
# ============================================================

def generate_title_fingerprint(title: str) -> str:
    """
    生成标题归一化指纹用于相似度去重

    处理步骤：
    1. 转小写
    2. 去除非字母数字字符
    3. 去除停用词（品牌名、通用词等默认停用词）
    4. 排序关键词
    5. 取 SHA256 摘要前 16 位

    Examples:
        "Wireless Bluetooth Earbuds ANC Noise Cancelling"
        → 归一化后取 hash
    """
    if not title:
        return ""

    # 转小写
    text = title.lower()

    # 去除非字母数字和空格
    text = re.sub(r'[^a-z0-9\u4e00-\u9fff\s]', '', text)

    # 分词
    words = text.split()

    # 去除停用词
    stop_words = {
        'hot', 'new', 'best', 'top', 'premium', 'quality',
        'original', 'genuine', 'authentic', 'high', 'super',
        'a', 'an', 'the', 'for', 'with', 'and', 'of', 'to',
        '2024', '2025', '2026',  # 年份
    }
    words = [w for w in words if w not in stop_words and len(w) > 1]

    # 排序后取 hash
    normalized = ' '.join(sorted(set(words)))
    if not normalized:
        return ""

    return hashlib.sha256(normalized.encode('utf-8')).hexdigest()[:16]


# ============================================================
# 指纹缓存（用于内存级去重，减少数据库查询）
# ============================================================

_fingerprint_cache: set[str] = set()
_url_cache: set[str] = set()
_id_cache: set[str] = set()


def clear_cache():
    """清除去重缓存（通常在任务开始/结束时调用）"""
    _fingerprint_cache.clear()
    _url_cache.clear()
    _id_cache.clear()


# ============================================================
# 去重器
# ============================================================

class Deduplicator:
    """
    商品去重器

    使用数据库 + 内存缓存双重去重：
      内存缓存：快速判断，减少 DB 查询
      数据库约束：最终一致性保障
    """

    def __init__(self, db_conn=None):
        """
        Args:
            db_conn: 数据库连接（可选，None 时只做内存缓存去重）
        """
        self.db = db_conn

    # ---- 内存缓存 ----

    def _load_cache_from_db(self):
        """从数据库加载已有记录到缓存"""
        if self.db is None:
            return
        try:
            rows = self.db.execute(
                "SELECT source_url, source_product_id, title_fingerprint FROM scanned_products WHERE source_url IS NOT NULL"
            ).fetchall()
            for r in rows:
                if r["source_url"]:
                    _url_cache.add(r["source_url"])
                if r.get("source_product_id"):
                    _id_cache.add(r["source_product_id"])
                if r.get("title_fingerprint"):
                    _fingerprint_cache.add(r["title_fingerprint"])
        except Exception as e:
            logger.warning(f"加载去重缓存失败: {e}")

    # ---- 去重检查 ----

    def is_duplicate(
        self,
        product: NormalizedProduct,
        check_url: bool = True,
        check_id: bool = True,
        check_fingerprint: bool = True,
    ) -> tuple[bool, str]:
        """
        检查商品是否已存在

        Args:
            product: 标准化商品
            check_url: 检查 source_url 去重
            check_id: 检查 source_product_id 去重
            check_fingerprint: 检查标题指纹去重

        Returns:
            (is_duplicate, reason)
        """
        # 1. URL 去重
        if check_url and product.source_url:
            if product.source_url in _url_cache:
                return (True, f"重复 URL: {product.source_url}")
            # 数据库检查
            if self.db:
                exists = self.db.execute(
                    "SELECT 1 FROM scanned_products WHERE source_url=? LIMIT 1",
                    (product.source_url,),
                ).fetchone()
                if exists:
                    _url_cache.add(product.source_url)
                    return (True, f"重复 URL (DB): {product.source_url}")

        # 2. 商品 ID 去重
        if check_id and product.source_product_id and product.source_platform:
            key = f"{product.source_platform}:{product.source_product_id}"
            if key in _id_cache:
                return (True, f"重复商品 ID: {key}")
            if self.db:
                exists = self.db.execute(
                    "SELECT 1 FROM scanned_products WHERE source_platform=? AND source_product_id=? LIMIT 1",
                    (product.source_platform, product.source_product_id),
                ).fetchone()
                if exists:
                    _id_cache.add(key)
                    return (True, f"重复商品 ID (DB): {key}")

        # 3. 标题指纹去重
        if check_fingerprint and product.title:
            fp = generate_title_fingerprint(product.title)
            if fp and fp in _fingerprint_cache:
                return (True, f"相似标题 (指纹): {fp}")
            if fp and self.db:
                exists = self.db.execute(
                    "SELECT 1 FROM scanned_products WHERE title_fingerprint=? LIMIT 1",
                    (fp,),
                ).fetchone()
                if exists:
                    _fingerprint_cache.add(fp)
                    return (True, f"相似标题 (DB): {fp}")

        return (False, "")

    def mark_as_seen(self, product: NormalizedProduct):
        """将商品标记为已处理（加入缓存）"""
        if product.source_url:
            _url_cache.add(product.source_url)
        if product.source_product_id and product.source_platform:
            _id_cache.add(f"{product.source_platform}:{product.source_product_id}")
        if product.title:
            fp = generate_title_fingerprint(product.title)
            if fp:
                _fingerprint_cache.add(fp)
