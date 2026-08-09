"""单元测试: 数据标准化引擎"""
import sys
sys.path.insert(0, r'D:\BaiduNetdiskDownload\crossborder')

from core.acquisition.normalizer import (
    parse_price_range, parse_sales, parse_weight,
    clean_title, convert_currency, get_exchange_rate,
)


class TestParsePriceRange:
    def test_cny_price_range(self):
        assert parse_price_range("CNY20-CNY35") == (20.0, 35.0, "CNY")

    def test_usd_price(self):
        assert parse_price_range("USD9.99-USD19.99") == (9.99, 19.99, "USD")

    def test_single_price(self):
        assert parse_price_range("68") == (68.0, 68.0, "CNY")

    def test_empty_string(self):
        assert parse_price_range("") == (0.0, 0.0, "CNY")

    def test_none(self):
        assert parse_price_range(None) == (0.0, 0.0, "CNY")


class TestParseSales:
    def test_plain_number(self):
        assert parse_sales("1289") == 1289

    def test_with_plus(self):
        assert parse_sales("2000+") == 2000

    def test_with_commas(self):
        assert parse_sales("1,500") == 1500

    def test_none(self):
        assert parse_sales(None) is None

    def test_empty(self):
        assert parse_sales("") is None


class TestParseWeight:
    def test_grams(self):
        assert parse_weight("45g") == 45.0

    def test_kilograms(self):
        assert parse_weight("0.5kg") == 500.0

    def test_jin(self):
        assert parse_weight("1斤") == 500.0

    def test_none(self):
        assert parse_weight(None) is None


class TestCleanTitle:
    def test_whitespace(self):
        assert clean_title("  Hello  World!  ") == "Hello World!"

    def test_empty(self):
        assert clean_title("") == ""

    def test_trailing_punct(self):
        result = clean_title("测试商品，")
        assert result == "测试商品"
        assert "，" not in result


class TestCurrency:
    def test_cny_to_usd(self):
        assert convert_currency(100, "CNY", "USD") == 14.0

    def test_usd_to_cny(self):
        assert convert_currency(10, "USD", "CNY") == 71.5

    def test_same_currency(self):
        assert get_exchange_rate("CNY", "CNY") == 1.0
