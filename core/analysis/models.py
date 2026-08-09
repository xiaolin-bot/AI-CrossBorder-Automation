"""
AI 分析层的结构化数据模型 (Pydantic)
"""

from enum import Enum
from pydantic import BaseModel, Field
from typing import Optional


class MarketTestVerdict(str, Enum):
    WORTH_TESTING = "worth_testing"
    NEED_MORE_DATA = "need_more_data"
    NOT_RECOMMENDED = "not_recommended"


class ProductAnalysis(BaseModel):
    """产品分析结果"""
    title_zh: str = Field(description="中文商品标题")
    category: str = Field(description="商品分类")
    price_range: str = Field(description="价格区间 (CNY)")
    moq: str = Field(description="最小起订量")
    supplier_name: str = Field(description="供应商名称")
    supplier_rating: Optional[float] = Field(None, description="供应商评分")
    monthly_sales: Optional[int] = Field(None, description="月销量")
    key_features: list[str] = Field(description="关键特征")
    target_audience: list[str] = Field(description="目标受众")


class MarketResearch(BaseModel):
    """市场研究结果"""
    product_name_en: str = Field(description="英文产品名")
    market_size: str = Field(description="市场规模评估")
    competition_level: str = Field(description="竞争程度: High/Medium/Low")
    competitor_products: list[str] = Field(description="竞品列表")
    price_range_usd: str = Field(description="海外售价区间 (USD)")
    demand_trend: str = Field(description="需求趋势: Rising/Stable/Declining")
    target_markets: list[str] = Field(description="推荐目标市场")

    # 是否值得测试的判断
    verdict: MarketTestVerdict = Field(description="测试建议")
    verdict_reason: str = Field(description="判断理由")
    confidence_score: float = Field(
        ge=0, le=1, description="信心指数 0-1"
    )

    # 如果值得测试
    suggested_test_quantity: Optional[int] = Field(
        None, description="建议测试数量"
    )
    suggested_test_channels: list[str] = Field(
        default_factory=list,
        description="建议测试渠道 (Amazon/Shopify/eBay/独立站)"
    )


class ProductListing(BaseModel):
    """最终输出的商品 Listing"""
    title_en: str = Field(description="英文标题 (含 SEO 关键词)")
    bullet_points: list[str] = Field(
        description="5 个核心卖点 (每个 1-2 句)"
    )
    description: str = Field(description="产品描述 (2-3 段)")
    seo_keywords: list[str] = Field(description="SEO 关键词 (10-15 个)")
    marketing_copy: str = Field(description="营销文案 (用于广告/社交媒体)")
    target_price_usd: float = Field(description="建议售价 USD")
    category_path: str = Field(description="推荐类目路径")


class AnalysisResult(BaseModel):
    """完整分析结果"""
    product: ProductAnalysis
    market: MarketResearch
    listing: ProductListing


# ============================================================
# 爆款评分模型
# ============================================================

class DimensionScore(BaseModel):
    """单项维度评分"""
    score: int = Field(ge=0, le=100, description="该维度评分 0-100")
    reason: str = Field(description="评分理由，一句话")


class ProductScoreReport(BaseModel):
    """爆款评分报告"""
    product_name: str = Field(description="商品名称")
    
    # 五维度评分
    market_demand: DimensionScore = Field(description="市场需求")
    competition: DimensionScore = Field(description="竞争程度")
    profit_margin: DimensionScore = Field(description="利润空间")
    overseas_fit: DimensionScore = Field(description="海外适配度")
    visual_appeal: DimensionScore = Field(description="视觉传播能力")
    
    # 综合
    total_score: int = Field(ge=0, le=100, description="综合爆款评分")
    
    # 结论
    advantages: list[str] = Field(description="核心优势 (2-3 条)")
    risks: list[str] = Field(description="主要风险 (2-3 条)")
    verdict: str = Field(description="建议: 测试 / 放弃")
    verdict_reason: str = Field(description="建议理由，一句话")


# ============================================================
# 商品内容生成模型
# ============================================================

class ProductContent(BaseModel):
    """海外商品页面完整素材"""
    product_title: str = Field(
        description="英文产品标题，含核心关键词，符合 Amazon/TikTok Shop 规范，不超过 200 字符"
    )
    bullet_points: list[str] = Field(
        description="5 条核心卖点，每条 1-2 句，突出差异化价值"
    )
    product_description: str = Field(
        description="产品描述 2-3 段，含产品故事、使用场景、规格参数，有说服力且真实"
    )
    seo_keywords: list[str] = Field(
        description="SEO 关键词 15-20 个，含长尾词，覆盖搜索意图"
    )
    tiktok_selling_points: list[str] = Field(
        description="3-5 条 TikTok 短视频卖点脚本，每条一句话，适合口播或字幕展示"
    )
    ad_copy: str = Field(
        description="广告文案，适合 Facebook/Google/TikTok 广告，50-100 词，含 call-to-action"
    )
