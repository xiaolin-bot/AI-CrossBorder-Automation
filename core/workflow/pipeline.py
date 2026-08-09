"""
完整流水线 - 1688 → AI 分析 → 人工审核队列 → Shopify 发布

流程:
  run_pipeline(keyword="蓝牙耳机")
  → 采集 1688 商品
  → AI 分析 + 市场研究 + 文案生成
  → 存入人工审核队列 (PublishFlow.prepare)
  → 人工审核 → Shopify 发布 (通过 CLI: publish_product.py)
"""

import json
import logging
from pathlib import Path
from typing import Optional

from core.acquisition.browser_agent import ProductBrowserAgent
from core.analysis.crew import ECommerceCrew
from core.analysis.models import AnalysisResult, ProductListing
from core.enrichment.translator import Translator
from core.enrichment.image_processor import ImageProcessor
from core.sync.shopify import PublishFlow, PublishableProduct

from core.config.settings import deepseek

logger = logging.getLogger(__name__)


def _listing_to_publishable(
    listing: ProductListing,
    source_url: str = "",
    source_title: str = "",
    image_urls: list[str] = None,
    score: int = 0,
    verdict: str = "",
) -> PublishableProduct:
    """
    将 ProductListing (ECommerceCrew 输出) 转为 PublishableProduct (待审队列格式)。

    此转换确保 pipeline 的输出能通过 PublishFlow 进入人工审核流程，
    而不是直接调用 Shopify API 绕过审核。
    """
    from datetime import datetime

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    bullets_html = "".join(f"<li>{p}</li>" for p in listing.bullet_points)
    seo_kw = ", ".join(listing.seo_keywords[:10])
    description_html = (
        f"<ul>{bullets_html}</ul>"
        f"<p>{listing.description}</p>"
        f"<p><strong>Keywords:</strong> {seo_kw}</p>"
    )

    return PublishableProduct(
        source_url=source_url,
        source_title=source_title,
        created_at=now,
        score=score,
        verdict=verdict,
        title=listing.title_en,
        description_html=description_html,
        bullet_points=listing.bullet_points,
        price=listing.target_price_usd,
        category=listing.category_path,
        tags=listing.seo_keywords[:5],
        seo_title=listing.title_en[:70],
        seo_description=listing.description[:160],
        image_urls=image_urls or [],
        image_alts=[],
        status="draft",
    )


class CrossBorderPipeline:
    """
    跨境电商自动化完整流水线

    使用方式:
      pipeline = CrossBorderPipeline()
      result = await pipeline.run_from_1688("无线蓝牙耳机")
    """

    def __init__(self, data_dir: Optional[Path] = None):
        self.data_dir = data_dir or Path("data")
        self.data_dir.mkdir(parents=True, exist_ok=True)

        self.browser_agent: Optional[ProductBrowserAgent] = None
        self.translator = Translator()
        self.image_processor = ImageProcessor(
            output_dir=self.data_dir / "processed" / "images"
        )
        self.crew = ECommerceCrew()

    async def run_from_1688(
        self,
        keyword: str,
        target_market: str = "US",
        platform: str = "Amazon",
        max_products: int = 3,
    ) -> list[AnalysisResult]:
        """
        全自动流水线: 1688 搜索 → AI 分析 → 存入人工审核队列

        Args:
            keyword: 1688 搜索关键词 (中文)
            target_market: 目标市场 (US/EU/JP)
            platform: 目标平台 (Amazon/Shopify)
            max_products: 单次最大处理商品数

        Returns:
            每个商品的分析结果列表
        """
        logger.info(f"===== 启动全自动流水线 =====")
        logger.info(f"关键词: {keyword} | 目标市场: {target_market} | 平台: {platform}")

        # Step 1: 采集 1688 商品数据
        self.browser_agent = ProductBrowserAgent()
        raw_products = await self.browser_agent.search_1688(
            keyword, max_results=max_products
        )

        if not raw_products:
            logger.warning("未采集到商品数据")
            return []

        # 保存原始数据
        raw_path = self.data_dir / "raw" / f"{keyword.replace('/', '_')}.json"
        raw_path.parent.mkdir(parents=True, exist_ok=True)
        raw_path.write_text(json.dumps(raw_products, ensure_ascii=False, indent=2))
        logger.info(f"原始数据已保存: {raw_path}")

        # Step 2: 逐个商品执行 AI 分析
        results = []
        for i, product in enumerate(raw_products):
            title = product.get("title", "未知")
            logger.info(f"[{i+1}/{len(raw_products)}] 分析商品: {title}")

            product_data = json.dumps(product, ensure_ascii=False, indent=2)

            try:
                analysis_result = self.crew.run(
                    product_data=product_data,
                    target_market=target_market,
                    platform=platform,
                )
                results.append(analysis_result)

                # 保存单个分析结果
                result_path = (
                    self.data_dir / "processed" / f"result_{i+1}_{keyword[:20]}.json"
                )
                result_path.parent.mkdir(parents=True, exist_ok=True)
                result_path.write_text(
                    analysis_result.model_dump_json(indent=2, ensure_ascii=False)
                )

                # Step 3: 通过 PublishFlow 存入人工审核队列
                # 禁止直接调用 ShopifyClient.create_product() — 必须人工审核
                image_urls = [product.get("image_url", "")] if product.get("image_url") else []
                publishable = _listing_to_publishable(
                    listing=analysis_result.listing,
                    source_url=product.get("url", product.get("source_url", "")),
                    source_title=title,
                    image_urls=image_urls,
                    score=getattr(analysis_result.market, "confidence_score", 0),
                    verdict=getattr(analysis_result.market, "verdict", ""),
                )

                product_id = PublishFlow.generate_id(source_url=publishable.source_url)
                # 直接保存到待审队列（状态: pending_review）
                from core.sync.shopify import PendingQueue
                publishable.status = "pending_review"
                PendingQueue.save(publishable, product_id)
                logger.info(f"  ✅ 已存入待审队列: {product_id}")

            except Exception as e:
                logger.error(f"  ❌ 分析商品失败 [{title[:30]}]: {e}", exc_info=True)
                # 单个商品失败不影响后续商品
                continue

        logger.info(f"===== 流水线完成: 处理 {len(results)}/{len(raw_products)} 个商品 =====")
        if results:
            logger.info(f"下一步: python scripts/publish_product.py list  # 查看待审商品")
        return results

    async def close(self):
        """释放资源"""
        if self.browser_agent:
            await self.browser_agent.close()
