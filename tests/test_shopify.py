"""单元测试: Shopify 发布模块 (使用 Mock，不真实发布)"""
import sys, json
sys.path.insert(0, r'D:\BaiduNetdiskDownload\crossborder')

from unittest.mock import patch, MagicMock
from core.sync.shopify import PublishableProduct, PendingQueue, PublishFlow, ShopifyClient
from core.analysis.models import ProductContent, ProductScoreReport, DimensionScore


class TestPublishableProduct:
    def test_from_ai_output(self):
        content = ProductContent(
            product_title="Test Wireless Earbuds",
            bullet_points=["Feature 1", "Feature 2"],
            product_description="A great product description",
            seo_keywords=["earbuds", "wireless"],
            tiktok_selling_points=["Point 1"],
            ad_copy="Buy now!",
        )
        product = PublishableProduct.from_ai_output(
            content=content,
            source_url="https://1688.com/offer/123.html",
            source_title="测试商品",
        )
        assert product.title == "Test Wireless Earbuds"
        assert product.source_url == "https://1688.com/offer/123.html"
        assert product.status == "draft"
        assert len(product.bullet_points) == 2

    def test_to_from_dict_roundtrip(self):
        product = PublishableProduct(
            title="Test",
            price=29.99,
            source_url="http://example.com",
        )
        d = product.to_dict()
        restored = PublishableProduct.from_dict(d)
        assert restored.title == "Test"
        assert restored.price == 29.99


class TestShopifyClient:
    @patch("core.sync.shopify.httpx.Client")
    def test_create_product_success(self, mock_httpx_client):
        """模拟 Shopify API 成功响应"""
        mock_instance = MagicMock()
        mock_httpx_client.return_value = mock_instance
        mock_response = MagicMock()
        mock_response.status_code = 201
        mock_response.json.return_value = {
            "product": {"id": 12345, "title": "Test Product"}
        }
        mock_instance.post.return_value = mock_response

        product = PublishableProduct(
            title="Test Product",
            price=29.99,
            description_html="<p>Test</p>",
        )

        # 需要 patch .env 配置
        with patch("core.sync.shopify.shopify_cfg.SHOP_NAME", "test.myshopify.com"):
            with patch("core.sync.shopify.shopify_cfg.ACCESS_TOKEN", "test_token"):
                client = ShopifyClient()
                result = client.create_product(product)

        assert result["product"]["id"] == 12345
        mock_instance.post.assert_called_once()

    @patch("core.sync.shopify.httpx.Client")
    def test_create_product_failure(self, mock_httpx_client):
        """模拟 Shopify API 失败"""
        import httpx
        mock_instance = MagicMock()
        mock_httpx_client.return_value = mock_instance
        mock_response = MagicMock()
        mock_response.status_code = 422
        mock_response.text = '{"errors":{"title":["has already been taken"]}}'
        mock_response.raise_for_status.side_effect = httpx.HTTPStatusError(
            "Error", request=MagicMock(), response=mock_response
        )
        mock_instance.post.return_value = mock_response

        product = PublishableProduct(title="Duplicate", price=10.0)

        import pytest
        with patch("core.sync.shopify.shopify_cfg.SHOP_NAME", "test.myshopify.com"):
            with patch("core.sync.shopify.shopify_cfg.ACCESS_TOKEN", "test_token"):
                client = ShopifyClient()
                with pytest.raises(httpx.HTTPStatusError):
                    client.create_product(product)
