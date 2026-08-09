"""
Shopify 销售数据同步

定期从 Shopify 拉取订单/销售数据，建立商品销量关联。
复用现有 ShopifyClient 的 API 能力。

用法:
  sync = SalesSync()
  sync.sync_all()           # 同步所有已发布商品的销售数据
  sync.sync_product(sid)    # 同步单个商品
"""

import json
import logging
from datetime import datetime, timedelta
from typing import Optional

import httpx

from core.config.settings import shopify as shopify_cfg
from core.database.db import Database

logger = logging.getLogger(__name__)


class SalesSync:
    """
    Shopify 销售数据同步器

    通过 Shopify Admin REST API 拉取订单数据，
    与 published_products 关联，存入 sales_data 表。
    """

    def __init__(self, db: Optional[Database] = None):
        self.db = db or Database()
        self.db.init()
        self._client: Optional[httpx.Client] = None

    @property
    def client(self) -> httpx.Client:
        if self._client is None:
            if not shopify_cfg.SHOP_NAME or "your-store" in shopify_cfg.SHOP_NAME:
                raise RuntimeError("Shopify 未配置，请设置 .env 中的 SHOPIFY_* 变量")
            self._client = httpx.Client(
                headers={
                    "X-Shopify-Access-Token": shopify_cfg.ACCESS_TOKEN,
                    "Content-Type": "application/json",
                },
                timeout=60,
            )
        return self._client

    def close(self):
        if self._client:
            self._client.close()
            self._client = None

    # ---- 订单拉取 ----

    def fetch_orders(
        self,
        created_at_min: Optional[str] = None,
        limit: int = 50,
        status: str = "any",
    ) -> list[dict]:
        """
        从 Shopify 拉取订单

        Args:
            created_at_min: 最早创建时间 (ISO 8601)
            limit: 每页数量
            status: 订单状态 (open/closed/cancelled/any)

        Returns:
            订单列表
        """
        url = f"{shopify_cfg.base_url}/orders.json"
        params = {
            "status": status,
            "limit": min(limit, 250),
            "financial_status": "paid",
        }
        if created_at_min:
            params["created_at_min"] = created_at_min

        try:
            resp = self.client.get(url, params=params)
            resp.raise_for_status()
            data = resp.json()
            orders = data.get("orders", [])
            logger.info(f"拉取到 {len(orders)} 条订单")
            return orders
        except Exception as e:
            logger.error(f"拉取订单失败: {e}")
            return []

    def parse_order_items(self, order: dict) -> list[dict]:
        """
        从订单中提取商品销售数据

        Args:
            order: Shopify 订单 JSON

        Returns:
            [{
                "shopify_product_id": "123",
                "quantity": 1,
                "total_price": 29.99,
                "discount": 0.0,
            }, ...]
        """
        items = []
        order_id = str(order.get("id", ""))
        created_at = order.get("created_at", "")
        total_discount = float(order.get("total_discounts", "0"))

        for line_item in order.get("line_items", []):
            product_id = str(line_item.get("product_id", ""))
            if not product_id:
                continue

            quantity = int(line_item.get("quantity", 0))
            # 原价总和
            item_total = float(line_item.get("price", "0")) * quantity
            # 按比例分摊折扣
            discount_share = total_discount * (item_total / max(float(order.get("total_price", "1")), 1))

            items.append({
                "shopify_product_id": product_id,
                "order_id": order_id,
                "order_created_at": created_at,
                "quantity": quantity,
                "total_price": round(item_total, 2),
                "discount": round(discount_share, 2),
            })

        # 处理退款
        for refund in order.get("refunds", []):
            for refund_line in refund.get("refund_line_items", []):
                line_item = refund_line.get("line_item", {})
                product_id = str(line_item.get("product_id", ""))
                if not product_id:
                    continue
                refund_amount = abs(float(refund.get("transactions", [{}])[0].get("amount", "0"))) if refund.get("transactions") else 0
                items.append({
                    "shopify_product_id": product_id,
                    "order_id": order_id + "_refund",
                    "order_created_at": created_at,
                    "quantity": -int(refund_line.get("quantity", 0)),
                    "total_price": 0,
                    "discount": 0,
                    "refund": refund_amount,
                })

        return items

    def save_sales_data(self, items: list[dict]):
        """
        保存销售数据到数据库

        Args:
            items: parse_order_items 的输出
        """
        conn = self.db.connect()
        for item in items:
            # 先找 product_id 对应的本地商品
            published = conn.execute(
                "SELECT scanned_id FROM published_products WHERE shopify_id=? LIMIT 1",
                (item["shopify_product_id"],),
            ).fetchone()

            product_id = str(published["scanned_id"]) if published else item["shopify_product_id"]

            conn.execute(
                """INSERT INTO sales_data
                   (product_id, shopify_product_id, order_id, order_created_at,
                    quantity, total_price, discount, refund)
                   VALUES (?,?,?,?,?,?,?,?)""",
                (
                    product_id,
                    item["shopify_product_id"],
                    item.get("order_id", ""),
                    item.get("order_created_at", ""),
                    item.get("quantity", 0),
                    item.get("total_price", 0),
                    item.get("discount", 0),
                    item.get("refund", 0),
                ),
            )
        conn.commit()
        logger.info(f"保存了 {len(items)} 条销售记录")

    # ---- 聚合查询 ----

    def get_product_sales_summary(self, scanned_id: int) -> dict:
        """
        获取单个商品的销售汇总

        Args:
            scanned_id: scanned_products 表 ID

        Returns:
            {total_units, total_revenue, total_refund, net_revenue, order_count}
        """
        conn = self.db.connect()
        row = conn.execute(
            """SELECT
                   COALESCE(SUM(CASE WHEN quantity > 0 THEN quantity ELSE 0 END), 0) as total_units,
                   COALESCE(SUM(total_price), 0) as total_revenue,
                   COALESCE(SUM(refund), 0) as total_refund,
                   COUNT(DISTINCT CASE WHEN order_id NOT LIKE '%refund%' THEN order_id END) as order_count
               FROM sales_data WHERE product_id=?""",
            (str(scanned_id),),
        ).fetchone()
        if row is None:
            return {"total_units": 0, "total_revenue": 0, "total_refund": 0, "net_revenue": 0, "order_count": 0}
        return {
            "total_units": row["total_units"],
            "total_revenue": row["total_revenue"],
            "total_refund": row["total_refund"],
            "net_revenue": row["total_revenue"] - row["total_refund"],
            "order_count": row["order_count"],
        }

    # ---- 同步入口 ----

    def sync_all(self, days_back: int = 30):
        """同步最近 N 天的所有订单"""
        min_date = (datetime.now() - timedelta(days=days_back)).strftime("%Y-%m-%dT00:00:00Z")
        logger.info(f"开始同步销售数据 (从 {min_date})")

        orders = self.fetch_orders(created_at_min=min_date, limit=250)
        for order in orders:
            items = self.parse_order_items(order)
            self.save_sales_data(items)

        logger.info(f"销售数据同步完成: {len(orders)} 笔订单")
        return len(orders)

    def sync_product(self, shopify_product_id: str):
        """同步单个商品的销售数据"""
        orders = self.fetch_orders(limit=250)
        matched = 0
        for order in orders:
            items = self.parse_order_items(order)
            filtered = [i for i in items if i["shopify_product_id"] == shopify_product_id]
            if filtered:
                self.save_sales_data(filtered)
                matched += 1
        logger.info(f"商品 {shopify_product_id}: 匹配到 {matched} 笔订单")
        return matched
