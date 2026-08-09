"""Quick test for profit calculator"""
import sys
sys.path.insert(0, r'D:\BaiduNetdiskDownload\crossborder')

from core.analysis.profit_calculator import ProfitCalculator, ProfitInput

calc = ProfitCalculator()

# Test: profitable scenario
result = calc.calculate(
    purchase_price_cny=35.0,
    domestic_shipping_cny=3.0,
    international_shipping_usd=4.5,
    packaging_cost_cny=2.0,
    target_price_usd=29.99,
    platform_commission_pct=0.15,
    tariff_pct=0.05,
)

print(f"Net Profit: ${result.net_profit_usd:.2f}")
print(f"Net Margin: {result.net_margin_pct}%")
print(f"Gross Margin: {result.gross_margin_pct}%")
print(f"ROI: {result.roi_pct}%")
print(f"Breakeven: ${result.breakeven_price_usd:.2f}")
print(f"Profitable: {result.is_profitable}")
assert result.is_profitable, "Should be profitable"
assert result.net_margin_pct > 0, "Net margin should be positive"
assert result.roi_pct > 0, "ROI should be positive"

# Test: loss scenario (price too low)
result2 = calc.calculate(
    purchase_price_cny=100.0,
    domestic_shipping_cny=10.0,
    international_shipping_usd=15.0,
    target_price_usd=19.99,
)
print(f"\nLoss scenario - Profitable: {result2.is_profitable}")
assert not result2.is_profitable, "Should be unprofitable"

# Test: breakeven makes sense (loss scenario: breakeven > 19.99)
assert result2.breakeven_price_usd > 20.0, \
    f"Breakeven ${result2.breakeven_price_usd} should be > 20.0"

# Test: cost breakdown sums near 100%
total_pct = sum(result.cost_breakdown.values())
print(f"Cost breakdown total: {total_pct}%")
assert 95 < total_pct < 105, f"Cost breakdown should be ~100%, got {total_pct}%"

print("\nP1.4: All profit calculator tests passed")
