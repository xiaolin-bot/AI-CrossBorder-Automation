"""单元测试: Pydantic 数据模型"""
import sys
sys.path.insert(0, r'D:\BaiduNetdiskDownload\crossborder')

from core.analysis.models import (
    ProductAnalysis, MarketResearch, ProductListing,
    AnalysisResult, MarketTestVerdict,
    ProductContent,
)


class TestProductModels:
    def test_product_analysis(self):
        p = ProductAnalysis(
            title_zh="测试商品",
            category="电子",
            price_range="¥20-¥30",
            moq="10",
            supplier_name="测试供应商",
            key_features=["特征1"],
            target_audience=["年轻人"],
        )
        assert p.title_zh == "测试商品"
        assert p.category == "电子"

    def test_market_research(self):
        m = MarketResearch(
            product_name_en="Test Product",
            market_size="Large",
            competition_level="Medium",
            competitor_products=["Brand A", "Brand B"],
            price_range_usd="$10-$20",
            demand_trend="Rising",
            target_markets=["US"],
            verdict=MarketTestVerdict.WORTH_TESTING,
            verdict_reason="Good potential",
            confidence_score=0.75,
        )
        assert m.verdict == MarketTestVerdict.WORTH_TESTING
        assert m.confidence_score == 0.75

    def test_product_listing(self):
        l = ProductListing(
            title_en="Test Product Title",
            bullet_points=["Feature 1", "Feature 2"],
            description="A great product",
            seo_keywords=["keyword1", "keyword2"],
            marketing_copy="Buy now!",
            target_price_usd=29.99,
            category_path="Electronics > Headphones",
        )
        assert l.target_price_usd == 29.99
        assert len(l.bullet_points) == 2

    def test_analysis_result(self):
        result = AnalysisResult(
            product=ProductAnalysis(
                title_zh="测试", category="A", price_range="¥10", moq="1",
                supplier_name="S", key_features=["a"], target_audience=["b"],
            ),
            market=MarketResearch(
                product_name_en="T", market_size="M", competition_level="L",
                competitor_products=[], price_range_usd="$1", demand_trend="S",
                target_markets=["U"], verdict=MarketTestVerdict.NEED_MORE_DATA,
                verdict_reason="?", confidence_score=0.5,
            ),
            listing=ProductListing(
                title_en="T", bullet_points=[], description="D",
                seo_keywords=[], marketing_copy="M", target_price_usd=10.0,
                category_path="C",
            ),
        )
        assert result.product.title_zh == "测试"
        assert result.market.verdict == MarketTestVerdict.NEED_MORE_DATA


class TestProductContent:
    def test_create_content(self):
        c = ProductContent(
            product_title="Wireless Earbuds with ANC",
            bullet_points=["Crystal clear sound", "30hr battery life"],
            product_description="Premium wireless earbuds...",
            seo_keywords=["wireless earbuds", "ANC earbuds"],
            tiktok_selling_points=["Show the noise cancelling!"],
            ad_copy="Get your pair today!",
        )
        assert "ANC" in c.product_title
        assert len(c.bullet_points) == 2
        assert len(c.tiktok_selling_points) == 1
