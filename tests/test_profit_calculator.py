"""单元测试: 利润计算引擎"""
import sys
sys.path.insert(0, r'D:\BaiduNetdiskDownload\crossborder')

from core.analysis.profit_calculator import ProfitCalculator, ProfitInput


class TestProfitCalculator:
    def setup_method(self):
        self.calc = ProfitCalculator()

    def test_profitable_scenario(self):
        """典型盈利场景"""
        result = self.calc.calculate(
            purchase_price_cny=35.0,
            domestic_shipping_cny=3.0,
            international_shipping_usd=4.5,
            packaging_cost_cny=2.0,
            target_price_usd=29.99,
            platform_commission_pct=0.15,
            tariff_pct=0.05,
        )
        assert result.is_profitable
        assert result.net_profit_usd > 0
        assert result.net_margin_pct > 0
        assert result.roi_pct > 0

    def test_loss_scenario(self):
        """亏损场景"""
        result = self.calc.calculate(
            purchase_price_cny=100.0,
            domestic_shipping_cny=10.0,
            international_shipping_usd=15.0,
            target_price_usd=19.99,
        )
        assert not result.is_profitable
        assert result.net_profit_usd < 0 or result.net_profit_usd == 0

    def test_breakeven_makes_sense(self):
        """亏损场景的盈亏平衡价 > 售价"""
        result = self.calc.calculate(
            purchase_price_cny=100.0,
            domestic_shipping_cny=10.0,
            international_shipping_usd=15.0,
            target_price_usd=19.99,
        )
        assert result.breakeven_price_usd > 19.99

    def test_cost_breakdown_sums_near_100(self):
        """成本占比总和接近 100%"""
        result = self.calc.calculate(
            purchase_price_cny=35.0,
            domestic_shipping_cny=3.0,
            international_shipping_usd=4.5,
            target_price_usd=29.99,
        )
        total_pct = sum(result.cost_breakdown.values())
        assert 95 < total_pct < 105, f"Expected ~100%, got {total_pct}%"

    def test_profit_components_are_positive(self):
        """盈利场景各成本分项 > 0"""
        result = self.calc.calculate(
            purchase_price_cny=50.0,
            domestic_shipping_cny=5.0,
            international_shipping_usd=8.0,
            packaging_cost_cny=3.0,
            target_price_usd=49.99,
        )
        assert result.purchase_cost_usd > 0
        assert result.domestic_shipping_usd > 0
        assert result.international_shipping_usd > 0
        assert result.platform_fee_usd > 0
        assert result.payment_fee_usd > 0

    def test_input_via_dataclass(self):
        """通过 ProfitInput 构造输入"""
        inp = ProfitInput(
            purchase_price_cny=35.0,
            domestic_shipping_cny=3.0,
            international_shipping_usd=4.5,
            target_price_usd=29.99,
        )
        result = self.calc.calculate(inp)
        assert result.is_profitable

    def test_to_dict_serializable(self):
        """to_dict() 输出可 JSON 序列化"""
        import json
        result = self.calc.calculate(
            purchase_price_cny=35.0,
            target_price_usd=29.99,
            international_shipping_usd=5.0,
        )
        d = result.to_dict()
        json.dumps(d)  # 不应抛出异常
        assert "net_profit" in d
        assert "costs" in d
