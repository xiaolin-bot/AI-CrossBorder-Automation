"""
Shopify 商品发布模块

流程:
   1. prepare() — AI 生成内容后打包为 PublishableProduct，存入待审队列
   2. list_pending() — 查看待人工审核的商品
   3. review() — 人工审核（查看详情）
   4. publish() — 确认发布到 Shopify
   5. cancel() — 取消/删除待审商品

数据存储: 优先使用 SQLite (pending_products 表)
          向下兼容 data/pending/*.json
"""

import json
import logging
import os
from dataclasses import dataclass, field, asdict
from datetime import datetime
from pathlib import Path
from typing import Optional

import httpx

from core.config.settings import shopify as shopify_cfg
from core.analysis.models import ProductContent, ProductScoreReport

logger = logging.getLogger(__name__)

PENDING_DIR = Path("data/pending")
PENDING_DIR.mkdir(parents=True, exist_ok=True)


# ============================================================
# 待发布商品数据模型
# ============================================================

@dataclass
class PublishableProduct:
    """人工审核后发布到 Shopify 的商品包"""
    # 来源
    source_url: str = ""                     # 1688 链接
    source_title: str = ""                   # 中文标题
    created_at: str = ""                     # 创建时间
    
    # AI 评分
    score: int = 0
    verdict: str = ""
    
    # Shopify 字段
    title: str = ""
    description_html: str = ""
    bullet_points: list[str] = field(default_factory=list)
    price: float = 0.0
    compare_at_price: Optional[float] = None  # 划线价
    category: str = ""
    tags: list[str] = field(default_factory=list)
    seo_title: str = ""
    seo_description: str = ""
    
    # 图片
    image_urls: list[str] = field(default_factory=list)
    image_alts: list[str] = field(default_factory=list)
    
    # 库存
    sku: str = ""
    inventory_quantity: int = 0
    weight: float = 0.0
    weight_unit: str = "kg"
    
    # 状态
    status: str = "draft"   # draft → pending_review → published → cancelled
    
    def to_dict(self) -> dict:
        return asdict(self)
    
    @staticmethod
    def from_dict(d: dict) -> "PublishableProduct":
        return PublishableProduct(**d)
    
    @staticmethod
    def from_ai_output(
        content: ProductContent,
        score_report: Optional[ProductScoreReport] = None,
        source_url: str = "",
        source_title: str = "",
        image_urls: list[str] = None,
    ) -> "PublishableProduct":
        """从 AI 输出构建待发布商品"""
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        
        # 构建描述 HTML
        bullets_html = "".join(
            f"<li>{p}</li>" for p in content.bullet_points
        )
        seo_kw = ", ".join(content.seo_keywords[:10])
        description_html = (
            f"<ul>{bullets_html}</ul>"
            f"<p>{content.product_description}</p>"
            f"<p><strong>Keywords:</strong> {seo_kw}</p>"
        )
        
        return PublishableProduct(
            source_url=source_url,
            source_title=source_title,
            created_at=now,
            score=score_report.total_score if score_report else 0,
            verdict=score_report.verdict if score_report else "",
            title=content.product_title,
            description_html=description_html,
            bullet_points=content.bullet_points,
            price=0.0,  # 人工填写
            category="",
            tags=content.seo_keywords[:5],
            seo_title=content.product_title[:70],
            seo_description=content.product_description[:160],
            image_urls=image_urls or [],
            image_alts=[],
            status="draft",
        )


# ============================================================
# 待审队列管理（本地 JSON 文件）
# ============================================================

class PendingQueue:
    """
    本地待审队列

    支持两种后端:
      - SQLite (默认, 优先): pending_products 表
      - JSON 文件 (向后兼容): data/pending/*.json

    新数据写入两个后端以保证一致性。
    读取时优先从 DB，JSON 作为 fallback。
    """

    # ---- SQLite 后端 (P1.5) ----

    @staticmethod
    def _get_db():
        from core.database.db import Database
        db = Database()
        db.init()
        return db

    @staticmethod
    def save_db(product: PublishableProduct, product_id: str) -> bool:
        """保存到 SQLite pending_products 表"""
        try:
            db = PendingQueue._get_db()
            db.save_pending_product(
                product_id=product_id,
                title=product.title,
                description_html=product.description_html,
                bullet_points=product.bullet_points,
                price=product.price,
                source_url=product.source_url,
                source_title=product.source_title,
                score=product.score,
                verdict=product.verdict,
                tags=product.tags,
                image_urls=product.image_urls,
            )
            if product.status != "pending_review":
                db.update_pending_status(product_id, product.status)
            logger.info(f"待审商品已保存到 DB: {product_id}")
            return True
        except Exception as e:
            logger.warning(f"保存到 DB 失败: {e}")
            return False

    @staticmethod
    def load_db(product_id: str) -> Optional[PublishableProduct]:
        """从 SQLite 读取"""
        try:
            db = PendingQueue._get_db()
            row = db.get_pending_by_id(product_id)
            if row is None:
                return None
            return PublishableProduct(
                source_url=row["source_url"] or "",
                source_title=row["source_title"] or "",
                created_at=row["created_at"] or "",
                score=row["score"] or 0,
                verdict=row["verdict"] or "",
                title=row["title"] or "",
                description_html=row["description_html"] or "",
                bullet_points=json.loads(row["bullet_points"]) if row["bullet_points"] else [],
                price=row["price"] or 0.0,
                category=row["category"] or "",
                tags=json.loads(row["tags"]) if row["tags"] else [],
                seo_title=row["seo_title"] or "",
                seo_description=row["seo_description"] or "",
                image_urls=json.loads(row["image_urls"]) if row["image_urls"] else [],
                image_alts=json.loads(row["image_alts"]) if row["image_alts"] else [],
                sku=row["sku"] or "",
                status=row["status"] or "draft",
            )
        except Exception as e:
            logger.warning(f"从 DB 读取失败: {e}")
            return None

    @staticmethod
    def list_db(status: str = "") -> list[tuple[str, PublishableProduct]]:
        """从 SQLite 列出待审商品"""
        try:
            db = PendingQueue._get_db()
            if status:
                rows = db.get_pending_review_list()  # 按 score DESC 排序
            else:
                conn = db.connect()
                rows = conn.execute(
                    "SELECT * FROM pending_products ORDER BY score DESC"
                ).fetchall()
            results = []
            for r in rows:
                p = PublishableProduct(
                    source_url=r["source_url"] or "",
                    source_title=r["source_title"] or "",
                    created_at=r["created_at"] or "",
                    score=r["score"] or 0,
                    verdict=r["verdict"] or "",
                    title=r["title"] or "",
                    description_html=r["description_html"] or "",
                    bullet_points=json.loads(r["bullet_points"]) if r["bullet_points"] else [],
                    price=r["price"] or 0.0,
                    category=r["category"] or "",
                    tags=json.loads(r["tags"]) if r["tags"] else [],
                    seo_title=r["seo_title"] or "",
                    seo_description=r["seo_description"] or "",
                    image_urls=json.loads(r["image_urls"]) if r["image_urls"] else [],
                    image_alts=json.loads(r["image_alts"]) if r["image_alts"] else [],
                    sku=r["sku"] or "",
                    status=r["status"] or "draft",
                )
                if not status or p.status == status:
                    results.append((r["product_id"], p))
            return results
        except Exception as e:
            logger.warning(f"从 DB 列表读取失败: {e}")
            return []

    # ---- JSON 后端 (向后兼容) ----

    @staticmethod
    def _filepath(product_id: str) -> Path:
        return PENDING_DIR / f"{product_id}.json"

    @staticmethod
    def save(product: PublishableProduct, product_id: str) -> Path:
        """保存到待审队列 (JSON + DB 双写)"""
        # JSON 后端
        path = PendingQueue._filepath(product_id)
        path.write_text(
            json.dumps(product.to_dict(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        logger.info(f"待审商品已保存: {path}")
        # DB 后端
        PendingQueue.save_db(product, product_id)
        return path

    @staticmethod
    def load(product_id: str) -> Optional[PublishableProduct]:
        """从待审队列读取 (优先 DB, fallback JSON)"""
        # 优先 DB
        p = PendingQueue.load_db(product_id)
        if p is not None:
            return p
        # fallback JSON
        path = PendingQueue._filepath(product_id)
        if not path.exists():
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
        return PublishableProduct.from_dict(data)

    @staticmethod
    def list_all() -> list[tuple[str, PublishableProduct]]:
        """列出所有待审商品 (DB + JSON 合并)"""
        seen = set()
        results = []

        # 先从 DB
        db_items = PendingQueue.list_db()
        for pid, p in db_items:
            seen.add(pid)
            results.append((pid, p))

        # 补充 JSON (未在 DB 中的)
        for f in sorted(PENDING_DIR.glob("*.json"), reverse=True):
            try:
                pid = f.stem
                if pid in seen:
                    continue
                data = json.loads(f.read_text(encoding="utf-8"))
                results.append((pid, PublishableProduct.from_dict(data)))
                seen.add(pid)
            except Exception as e:
                logger.warning(f"读取待审文件失败 {f.name}: {e}")

        return results

    @staticmethod
    def list_by_status(status: str) -> list[tuple[str, PublishableProduct]]:
        """按状态筛选"""
        return [
            (pid, p) for pid, p in PendingQueue.list_all()
            if p.status == status
        ]

    @staticmethod
    def delete(product_id: str) -> bool:
        """删除待审商品 (DB + JSON)"""
        # DB
        try:
            db = PendingQueue._get_db()
            db.delete_pending_by_id(product_id)
        except Exception:
            pass
        # JSON
        path = PendingQueue._filepath(product_id)
        if path.exists():
            path.unlink()
            return True
        return False

    @staticmethod
    def update_status(product_id: str, status: str) -> bool:
        """更新状态 (DB + JSON)"""
        # DB
        try:
            db = PendingQueue._get_db()
            db.update_pending_status(product_id, status)
        except Exception:
            pass
        # JSON
        product = PendingQueue.load(product_id)
        if product is None:
            return False
        product.status = status
        PendingQueue.save(product, product_id)
        return True

    @staticmethod
    def migrate_json_to_db() -> int:
        """将 data/pending/*.json 全部迁移到 SQLite"""
        try:
            db = PendingQueue._get_db()
            return db.migrate_pending_json_to_db()
        except Exception as e:
            logger.warning(f"迁移失败: {e}")
            return 0


# ============================================================
# Shopify API 客户端
# ============================================================

class ShopifyClient:
    """Shopify Admin REST API 客户端"""

    def __init__(self):
        self.shop = shopify_cfg.SHOP_NAME
        self.token = shopify_cfg.ACCESS_TOKEN
        self.api_version = shopify_cfg.API_VERSION

        self.base_url = f"https://{self.shop}/admin/api/{self.api_version}"
        self.headers = {
            "X-Shopify-Access-Token": self.token,
            "Content-Type": "application/json",
        }
        self.client = httpx.Client(headers=self.headers, timeout=60)

    def create_product(self, product: PublishableProduct) -> dict:
        """
        发布商品到 Shopify

        Args:
            product: 待发布的商品数据

        Returns:
            Shopify API 响应 JSON
        """
        # 构建 variant
        variant = {
            "price": str(product.price),
            "inventory_management": "shopify",
            "inventory_quantity": product.inventory_quantity,
            "weight": product.weight,
            "weight_unit": product.weight_unit,
        }
        if product.compare_at_price:
            variant["compare_at_price"] = str(product.compare_at_price)
        if product.sku:
            variant["sku"] = product.sku

        # 构建 product payload
        payload = {
            "product": {
                "title": product.title,
                "body_html": product.description_html,
                "vendor": "CrossBorder AI",
                "product_type": product.category or "General",
                "status": "active",  # 人工确认后才设为 active
                "published_scope": "global",
                "tags": ", ".join(product.tags),
                "variants": [variant],
                "options": [
                    {
                        "name": "Title",
                        "values": ["Default Title"],
                    }
                ],
                "seo": {
                    "title": product.seo_title[:70],
                    "description": product.seo_description[:320],
                },
            }
        }

        # 添加图片：本地路径先上传到 CDN，URL 直接用
        if product.image_urls:
            cdn_urls = []
            for url in product.image_urls[:5]:
                if url.startswith(("http://", "https://")):
                    cdn_urls.append(url)
                elif "/images/" in url or url.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
                    # 本地图片 → 上传到 Shopify CDN
                    uploaded = self.upload_local_image(url)
                    if uploaded:
                        cdn_urls.append(uploaded)
                    else:
                        logger.warning(f"图片上传失败，跳过: {url}")
                else:
                    logger.warning(f"无法识别的图片地址，跳过: {url}")

            if cdn_urls:
                payload["product"]["images"] = [
                    {"src": url, "alt": alt or product.title}
                    for url, alt in zip(
                        cdn_urls,
                        product.image_alts + [""] * len(cdn_urls),
                    )
                ][:5]  # Shopify 最多 5 张

        resp = self.client.post(
            f"{self.base_url}/products.json",
            json=payload,
        )

        if resp.status_code == 201:
            result = resp.json()
            product_id = result["product"]["id"]
            logger.info(f"Shopify 商品发布成功: ID={product_id}, Title={product.title[:50]}")
            return result
        else:
            logger.error(f"Shopify 发布失败: {resp.status_code} {resp.text[:500]}")
            resp.raise_for_status()


    def upload_local_image(self, local_path: str) -> str:
        """
        将本地图片上传到 Shopify CDN（theme assets API），返回可公开访问的 URL

        Args:
            local_path: 本地图片路径（如 /images/xxx.jpg 或 images/xxx.jpg）

        Returns:
            Shopify CDN URL，失败返回空串
        """
        import base64 as _b64
        from pathlib import Path as _Path

        # 解析本地路径：/images/xxx.jpg → 项目根目录/images/xxx.jpg
        if local_path.startswith("/images/"):
            local_path = local_path.lstrip("/")
        # shopify.py 位于 <root>/core/sync/，向上 3 层为项目根
        root = _Path(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
        full_path = root / local_path
        if not full_path.exists():
            logger.warning(f"图片不存在: {full_path}")
            return ""

        try:
            # 获取主主题 ID
            themes_resp = self.client.get(f"{self.base_url}/themes.json")
            themes_resp.raise_for_status()
            main_theme = [th for th in themes_resp.json()["themes"] if th["role"] == "main"]
            if not main_theme:
                logger.error("找不到主主题，无法上传图片")
                return ""
            theme_id = main_theme[0]["id"]

            # 用时间戳生成唯一文件名
            import time as _time
            fname = f"pub_{_time.time()}.jpg"
            asset_key = f"assets/{fname}"

            # 上传到 theme assets
            b64 = _b64.b64encode(full_path.read_bytes()).decode()
            resp = self.client.put(
                f"{self.base_url}/themes/{theme_id}/assets.json",
                json={"asset": {"key": asset_key, "attachment": b64}},
                timeout=60,
            )
            if resp.status_code in (200, 201):
                # 获取 public_url
                get_resp = self.client.get(
                    f"{self.base_url}/themes/{theme_id}/assets.json?asset[key]={asset_key}"
                )
                if get_resp.status_code == 200:
                    pub = get_resp.json()["asset"].get("public_url", "")
                    if pub:
                        logger.info(f"图片上传成功: {fname} -> {pub[:60]}...")
                        return pub
            logger.error(f"图片上传失败: {resp.status_code} {resp.text[:200]}")
        except Exception as e:
            logger.error(f"图片上传异常: {e}")
        return ""

    def update_inventory(self, product_id: int, quantity: int, location_id: int = None) -> dict:
        """更新库存数量"""
        # 先获取 inventory_item_id
        resp = self.client.get(
            f"{self.base_url}/products/{product_id}/variants.json"
        )
        resp.raise_for_status()
        variant = resp.json()["variants"][0]
        inventory_item_id = variant["inventory_item_id"]

        # 获取 location
        if not location_id:
            loc_resp = self.client.get(f"{self.base_url}/locations.json")
            loc_resp.raise_for_status()
            locations = loc_resp.json()["locations"]
            if not locations:
                raise RuntimeError("Shopify 店铺没有配置库存地点")
            location_id = locations[0]["id"]

        # 更新库存
        inv_resp = self.client.post(
            f"{self.base_url}/inventory_levels/set.json",
            json={
                "location_id": location_id,
                "inventory_item_id": inventory_item_id,
                "available": quantity,
            },
        )
        inv_resp.raise_for_status()
        logger.info(f"库存更新成功: product_id={product_id}, quantity={quantity}")
        return inv_resp.json()

    def close(self):
        self.client.close()


# ============================================================
# 发布流程编排
# ============================================================

class PublishFlow:
    """
    商品发布流程: AI 生成 → 待审队列 → 人工确认 → 发布 Shopify

    用法:
      flow = PublishFlow()
      
      # AI 完成后准备发布
      product_id = flow.prepare(content, score_report, source_url)
      
      # 人工查看待审列表
      pending = flow.list_pending()
      
      # 人工确认发布
      result = flow.publish(product_id, price=29.99, inventory=100)
      
      # 或取消
      flow.cancel(product_id)
    """

    @staticmethod
    def generate_id(source_url: str = "") -> str:
        """生成商品 ID"""
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        if source_url:
            # 从 URL 取末段作为标识
            short = source_url.strip("/").split("/")[-1][:12]
            return f"{ts}_{short}"
        return ts

    @staticmethod
    def prepare(
        content: ProductContent,
        score_report: Optional[ProductScoreReport] = None,
        source_url: str = "",
        source_title: str = "",
        image_urls: list[str] = None,
        product_id: str = None,
    ) -> str:
        """
        Step 1: AI 完成后，打包并存入待审队列

        Args:
            content: ContentGenerationCrew 输出的英文内容
            score_report: ScoringCrew 输出的评分报告（可选）
            source_url: 1688 来源链接
            source_title: 1688 中文标题
            image_urls: 商品图片 URL 列表
            product_id: 指定 ID（自动生成如果为空）

        Returns:
            product_id: 待审商品 ID
        """
        if not product_id:
            product_id = PublishFlow.generate_id(source_url)

        product = PublishableProduct.from_ai_output(
            content=content,
            score_report=score_report,
            source_url=source_url,
            source_title=source_title,
            image_urls=image_urls,
        )
        product.status = "pending_review"
        PendingQueue.save(product, product_id)
        logger.info(f"商品已进入待审队列: {product_id}")
        return product_id

    @staticmethod
    def list_pending() -> list[tuple[str, PublishableProduct]]:
        """Step 2: 查看所有待人工审核的商品"""
        return PendingQueue.list_by_status("pending_review")

    @staticmethod
    def review(product_id: str) -> Optional[PublishableProduct]:
        """Step 2.5: 查看单个待审商品详情"""
        return PendingQueue.load(product_id)

    @staticmethod
    def publish(
        product_id: str,
        price: float,
        inventory_quantity: int = 0,
        compare_at_price: Optional[float] = None,
        category: str = "",
        tags: list[str] = None,
        sku: str = "",
        weight: float = 0.0,
    ) -> dict:
        """
        Step 3: 人工确认后，发布到 Shopify

        Args:
            product_id: 待审商品 ID
            price: 售价 USD（人工确认时填写）
            inventory_quantity: 初始库存
            compare_at_price: 划线价（可选）
            category: 产品分类
            tags: 标签
            sku: SKU
            weight: 重量 (kg)

        Returns:
            Shopify API 响应
        """
        product = PendingQueue.load(product_id)
        if product is None:
            raise ValueError(f"待审商品不存在: {product_id}")

        if product.status != "pending_review":
            raise ValueError(f"商品状态不是待审核: {product.status}")

        # 填入人工确认的字段
        product.price = price
        product.inventory_quantity = inventory_quantity
        product.compare_at_price = compare_at_price
        product.category = category or product.category
        product.tags = tags or product.tags
        product.sku = sku or product.sku
        product.weight = weight

        # 发布到 Shopify
        client = ShopifyClient()
        try:
            result = client.create_product(product)
        finally:
            client.close()

        # 更新状态
        product.status = "published"
        PendingQueue.save(product, product_id)
        logger.info(f"商品已发布: {product_id} → {product.title[:40]}")

        return result

    @staticmethod
    def cancel(product_id: str) -> bool:
        """取消发布（从待审队列移除）"""
        return PendingQueue.update_status(product_id, "cancelled")

    @staticmethod
    def delete(product_id: str) -> bool:
        """彻底删除待审记录"""
        return PendingQueue.delete(product_id)
