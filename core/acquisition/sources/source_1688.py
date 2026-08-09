"""
1688 数据源适配器 v2 — 基于 search1688api（HTTP 直连，无需浏览器）

用法:
  source = _1688DataSource()
  products = source.search_products("蓝牙耳机")
"""

import logging
import re
from typing import Optional

from search1688api import Sync1688Session
from core.acquisition.sources.base import BaseDataSource, NormalizedProduct
from core.acquisition.normalizer import parse_price_range, parse_sales

logger = logging.getLogger(__name__)


class _1688DataSource(BaseDataSource):
    """
    1688 数据源适配器

    基于 search1688api 实现，HTTP 直连 1688 搜索接口，
    无需浏览器、无需 AI Agent、无需登录。
    """

    def __init__(self, headless: bool = True, chrome_profile: Optional[str] = None):
        self._headless = headless
        self._chrome_profile = chrome_profile

    @property
    def platform_name(self) -> str:
        return "1688"

    def search_products(
        self,
        keyword: str,
        max_results: int = 20,
        **kwargs,
    ) -> list[NormalizedProduct]:
        """搜索 1688 商品（同步方法）"""
        session = Sync1688Session()
        session.start()
        raw_results = session.search_by_text(keyword)
        session.close()

        if not raw_results:
            logger.warning(f"1688 搜索 '{keyword}' 无结果")
            return []

        products = []
        for item in raw_results[:max_results]:
            data = item.get("data", {})
            if not data or not data.get("title"):
                continue

            # 清理标题中的 HTML 标签
            title = re.sub(r'<[^>]+>', '', data["title"]).strip()

            # 价格
            price_info = data.get("priceInfo", {})
            price_raw = price_info.get("price", "0") if isinstance(price_info, dict) else str(price_info)
            price_min, price_max, currency = parse_price_range(price_raw)

            # 销量
            sales_raw = data.get("bookedCount", 0)

            # 链接和 ID
            link_url = data.get("linkUrl", "")
            offer_id = str(data.get("offerId", ""))

            # 图片
            image_url = data.get("offerPicUrl", "") or data.get("odPicUrl", "")

            # 供应商
            supplier = data.get("loginId", "") or data.get("memberId", "")
            city = data.get("city", "")

            p = NormalizedProduct(
                source_platform="1688",
                source_product_id=offer_id,
                source_url=link_url if link_url.startswith("http") else f"https://detail.1688.com/offer/{offer_id}.html",
                title=title,
                price_min=price_min,
                price_max=price_max,
                currency=currency,
                monthly_sales=int(sales_raw) if sales_raw else None,
                supplier_name=supplier,
                image_urls=[image_url] if image_url else [],
                raw_data=data,
            )
            products.append(p)

        logger.info(f"1688 搜索 '{keyword}': {len(products)} 个结果")
        return products

    async def search_products_async(self, keyword: str, max_results: int = 20, **kwargs) -> list[NormalizedProduct]:
        """异步包装"""
        return self.search_products(keyword, max_results, **kwargs)

    async def get_product_detail(
        self,
        product_id: str,
        url: Optional[str] = None,
    ) -> Optional[NormalizedProduct]:
        """获取商品详情（基于已有搜索数据，search1688api 暂不支持详情 API）"""
        logger.warning("1688 get_product_detail 暂未实现（search1688api 不支持）")
        return None

    def normalize_product(self, raw: dict) -> NormalizedProduct:
        """标准化单条商品数据（兼容 browser-use 输出）"""
        price_min, price_max, _currency = parse_price_range(
            raw.get("price") or raw.get("价格区间", "")
        )
        url = raw.get("url") or raw.get("商品链接", "")
        product_id = ""
        if url:
            match = re.search(r'/offer/(\d+)\.', url)
            if match:
                product_id = match.group(1)

        return NormalizedProduct(
            source_platform="1688",
            source_product_id=product_id,
            source_url=url,
            title=raw.get("title") or raw.get("商品标题", ""),
            price_min=price_min,
            price_max=price_max,
            currency="CNY",
            moq=int(raw.get("moq", raw.get("最小起订量", 1))),
            monthly_sales=parse_sales(raw.get("sales") or raw.get("月销量")),
            review_count=parse_sales(raw.get("review_count") or raw.get("累计评价")),
            supplier_name=raw.get("supplier") or raw.get("供应商名称", ""),
            supplier_rating=raw.get("supplier_rating"),
            image_urls=(
                [raw["image_url"]] if raw.get("image_url")
                else raw.get("主图链接", [])
                if isinstance(raw.get("主图链接"), list)
                else []
            ),
            specs=raw.get("specs", raw.get("规格参数", {})),
            raw_data=raw,
        )

    async def close(self):
        pass
