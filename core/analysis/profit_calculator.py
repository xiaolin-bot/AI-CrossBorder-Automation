"""
真实利润计算引擎 — 基于实际成本结构的跨境电商利润分析

所有公式透明可追溯，不依赖 LLM 猜测。
LLM 仅用于在利润结果基础上生成解释性文本。

输入:
  - 采购成本 (采购价 × 数量)
  - 国内运费 (到转运仓)
  - 国际物流 (海运/空运/快递)
  - 包装成本
  - 平台佣金 (%)
  - 支付手续费 (%)
  - 广告成本 (预估)
  - 退款损耗 (%)
  - 关税 (%)
  - 汇率
  - 目标售价 (USD)

输出:
  - 总成本 (USD)
  - 毛利润 (USD)
  - 净利润 (USD)
  - 毛利率 (%)
  - 净利率 (%)
  - ROI (%)

用法:
  calc = ProfitCalculator()
  result = calc.calculate(
      purchase_price_cny=35.0,
      target_price_usd=29.99,
      shipping_cost_usd=5.0,
  )
"""

import logging
from dataclasses import dataclass, field
from typing import Optional

from core.acquisition.normalizer import convert_currency

logger = logging.getLogger(__name__)


# ============================================================
# 利润计算输入/输出数据模型
# ============================================================


@dataclass
class ProfitInput:
    """利润计算输入参数"""
    # --- 成本 (必填) ---
    purchase_price_cny: float = 0.0          # 采购单价 (CNY)
    
    # --- 物流成本 (必填) ---
    domestic_shipping_cny: float = 0.0       # 国内运费 (CNY, 到转运仓)
    international_shipping_usd: float = 0.0  # 国际物流 (USD, 到目的国)
    
    # --- 平台相关 (可选, 有默认值) ---
    platform_commission_pct: float = 0.15    # 平台佣金比例, 默认 15%
    payment_fee_pct: float = 0.035           # 支付手续费比例, 默认 3.5%
    
    # --- 运营成本 (可选) ---
    advertising_cost_usd: float = 0.0        # 广告成本 (USD)
    packaging_cost_cny: float = 0.0          # 包装成本 (CNY)
    return_rate_pct: float = 0.05            # 退款/退货率, 默认 5%
    
    # --- 关税 (可选) ---
    tariff_pct: float = 0.0                  # 关税比例
    
    # --- 售价 (必填) ---
    target_price_usd: float = 0.0            # 目标售价 (USD)
    
    # --- 数量 ---
    quantity: int = 1                        # 计算单位数量


@dataclass
class ProfitResult:
    """利润计算结果 — 所有数值以 USD 计"""
    # --- 收入 ---
    total_revenue_usd: float = 0.0
    
    # --- 成本明细 ---
    purchase_cost_usd: float = 0.0           # 采购成本 (USD)
    domestic_shipping_usd: float = 0.0       # 国内运费 (USD)
    international_shipping_usd: float = 0.0  # 国际物流 (USD)
    packaging_cost_usd: float = 0.0          # 包装成本 (USD)
    platform_fee_usd: float = 0.0            # 平台佣金 (USD)
    payment_fee_usd: float = 0.0             # 支付手续费 (USD)
    tariff_cost_usd: float = 0.0             # 关税 (USD)
    advertising_cost_usd: float = 0.0        # 广告成本 (USD)
    return_loss_usd: float = 0.0             # 退款损失 (USD)
    
    # --- 汇总 ---
    total_cost_usd: float = 0.0              # 总成本 (USD)
    gross_profit_usd: float = 0.0            # 毛利润 = 收入 - 采购 - 物流 - 平台费
    net_profit_usd: float = 0.0              # 净利润 = 收入 - 全部成本
    
    gross_margin_pct: float = 0.0            # 毛利率 (%)
    net_margin_pct: float = 0.0              # 净利率 (%)
    roi_pct: float = 0.0                     # ROI (%)
    
    # --- 盈亏平衡 ---
    breakeven_price_usd: float = 0.0         # 盈亏平衡售价
    price_to_cost_ratio: float = 0.0         # 售价/成本倍数
    
    # --- 辅助 ---
    cost_breakdown: dict = field(default_factory=dict)  # 成本占比明细
    is_profitable: bool = False
    
    def to_dict(self) -> dict:
        """转为字典（用于 LLM 解释器）"""
        return {
            "revenue": round(self.total_revenue_usd, 2),
            "costs": {
                "purchase": round(self.purchase_cost_usd, 2),
                "domestic_shipping": round(self.domestic_shipping_usd, 2),
                "international_shipping": round(self.international_shipping_usd, 2),
                "packaging": round(self.packaging_cost_usd, 2),
                "platform_fee": round(self.platform_fee_usd, 2),
                "payment_fee": round(self.payment_fee_usd, 2),
                "tariff": round(self.tariff_cost_usd, 2),
                "advertising": round(self.advertising_cost_usd, 2),
                "return_loss": round(self.return_loss_usd, 2),
            },
            "total_cost": round(self.total_cost_usd, 2),
            "gross_profit": round(self.gross_profit_usd, 2),
            "net_profit": round(self.net_profit_usd, 2),
            "gross_margin_pct": round(self.gross_margin_pct, 1),
            "net_margin_pct": round(self.net_margin_pct, 1),
            "roi_pct": round(self.roi_pct, 1),
            "breakeven_price": round(self.breakeven_price_usd, 2),
            "price_to_cost_ratio": round(self.price_to_cost_ratio, 2),
            "is_profitable": self.is_profitable,
        }


# ============================================================
# 利润计算器
# ============================================================


class ProfitCalculator:
    """
    跨境电商利润计算器

    所有计算基于输入参数，公式透明。
    可根据需要覆盖默认参数（如平台佣金因品类而异）。
    """

    def calculate(self, inp: Optional[ProfitInput] = None, **kwargs) -> ProfitResult:
        """
        执行利润计算

        Args:
            inp: ProfitInput 实例
            **kwargs: 也可以直接传入关键字参数构造 ProfitInput

        Returns:
            ProfitResult
        """
        if inp is None:
            inp = ProfitInput(**kwargs)
        elif kwargs:
            # 合并 kwargs 覆盖 inp 字段
            for k, v in kwargs.items():
                if hasattr(inp, k):
                    setattr(inp, k, v)

        return self._calculate(inp)

    def _calculate(self, inp: ProfitInput) -> ProfitResult:
        """核心计算逻辑"""
        q = inp.quantity

        # ---- 收入 ----
        total_revenue = inp.target_price_usd * q

        # ---- 成本转换 (CNY → USD) ----
        purchase_usd = convert_currency(inp.purchase_price_cny * q, "CNY", "USD")
        domestic_usd = convert_currency(inp.domestic_shipping_cny, "CNY", "USD")
        packaging_usd = convert_currency(inp.packaging_cost_cny, "CNY", "USD")

        # ---- 平台费用 ----
        platform_fee = total_revenue * inp.platform_commission_pct
        payment_fee = total_revenue * inp.payment_fee_pct

        # ---- 关税 ----
        # 关税基于 (商品价值 + 运费) 计算
        tariff_base = purchase_usd + domestic_usd + packaging_usd
        tariff_cost = tariff_base * inp.tariff_pct

        # ---- 退款损失 ----
        # 退款损失 = (采购成本 + 物流 + 关税) × 退款率
        return_loss_base = (
            purchase_usd
            + domestic_usd
            + inp.international_shipping_usd
            + tariff_cost
        )
        return_loss = return_loss_base * inp.return_rate_pct

        # ---- 汇总 ----
        total_cost = (
            purchase_usd
            + domestic_usd
            + inp.international_shipping_usd
            + packaging_usd
            + platform_fee
            + payment_fee
            + tariff_cost
            + inp.advertising_cost_usd
            + return_loss
        )

        # 毛利润 = 收入 - (采购 + 物流 + 平台费)
        gross_profit = total_revenue - (
            purchase_usd
            + domestic_usd
            + inp.international_shipping_usd
            + packaging_usd
            + platform_fee
            + payment_fee
        )

        # 净利润 = 收入 - 全部成本
        net_profit = total_revenue - total_cost

        # ---- 利润率 ----
        gross_margin = (gross_profit / total_revenue * 100) if total_revenue > 0 else 0.0
        net_margin = (net_profit / total_revenue * 100) if total_revenue > 0 else 0.0
        roi = (net_profit / (total_cost - net_profit) * 100) if (total_cost - net_profit) > 0 else 0.0

        # ---- 盈亏平衡 ----
        # 固定成本 = 不含采购的平台成本 (每个商品分摊)
        variable_cost_per_unit = (
            purchase_usd / q
            + domestic_usd / q
            + inp.international_shipping_usd
            + packaging_usd / q
            + (inp.target_price_usd * (inp.platform_commission_pct + inp.payment_fee_pct))
            + tariff_cost / q
        )
        breakeven = variable_cost_per_unit / (1 - inp.return_rate_pct) if inp.return_rate_pct < 1 else 0

        # 售价/成本倍数
        cost_per_unit = total_cost / q if q > 0 else 0
        price_to_cost = (
            inp.target_price_usd / cost_per_unit if cost_per_unit > 0 else 0
        )

        # 成本占比明细
        cost_breakdown = {}
        if total_cost > 0:
            items = [
                ("采购成本", purchase_usd),
                ("国内运费", domestic_usd),
                ("国际物流", inp.international_shipping_usd),
                ("包装成本", packaging_usd),
                ("平台佣金", platform_fee),
                ("支付手续费", payment_fee),
                ("关税", tariff_cost),
                ("广告成本", inp.advertising_cost_usd),
                ("退款损耗", return_loss),
            ]
            cost_breakdown = {
                name: round(val / total_cost * 100, 1)
                for name, val in items
            }

        return ProfitResult(
            total_revenue_usd=round(total_revenue, 2),
            purchase_cost_usd=round(purchase_usd, 2),
            domestic_shipping_usd=round(domestic_usd, 2),
            international_shipping_usd=round(inp.international_shipping_usd, 2),
            packaging_cost_usd=round(packaging_usd, 2),
            platform_fee_usd=round(platform_fee, 2),
            payment_fee_usd=round(payment_fee, 2),
            tariff_cost_usd=round(tariff_cost, 2),
            advertising_cost_usd=round(inp.advertising_cost_usd, 2),
            return_loss_usd=round(return_loss, 2),
            total_cost_usd=round(total_cost, 2),
            gross_profit_usd=round(gross_profit, 2),
            net_profit_usd=round(net_profit, 2),
            gross_margin_pct=round(gross_margin, 1),
            net_margin_pct=round(net_margin, 1),
            roi_pct=round(roi, 1),
            breakeven_price_usd=round(breakeven, 2),
            price_to_cost_ratio=round(price_to_cost, 2),
            cost_breakdown=cost_breakdown,
            is_profitable=net_profit > 0,
        )


# ============================================================
# LLM 利润解释器 — 只做解释，不做猜测
# ============================================================


def explain_profit(result: ProfitResult, llm_client=None) -> str:
    """
    使用 LLM 解释利润结果

    LLM 仅基于计算结果生成自然语言解释，
    不参与任何数值计算。

    Args:
        result: 利润计算结果
        llm_client: OpenAI 兼容客户端 (可选)

    Returns:
        解释文本
    """
    data = result.to_dict()

    if llm_client is None:
        # 无 LLM 时返回摘要
        return _summarize_profit(data)

    try:
        resp = llm_client.chat.completions.create(
            model="deepseek-chat",
            messages=[
                {
                    "role": "system",
                    "content": (
                        "你是一位跨境电商利润分析师。请基于以下真实利润数据，"
                        "用中文给出简洁的分析（3-5句话）：\n"
                        "1. 整体盈利判断\n"
                        "2. 主要成本构成\n"
                        "3. 优化建议（如调整售价、降低物流成本等）\n"
                        "不要编造数据，仅基于提供的数据分析。"
                    ),
                },
                {
                    "role": "user",
                    "content": f"利润数据: {data}"
                },
            ],
            temperature=0.3,
            max_tokens=500,
        )
        return resp.choices[0].message.content or _summarize_profit(data)
    except Exception as e:
        logger.warning(f"LLM 利润解释失败: {e}")
        return _summarize_profit(data)


def _summarize_profit(data: dict) -> str:
    """无 LLM 时返回文本摘要"""
    status = "✅ 盈利" if data["is_profitable"] else "❌ 亏损"
    return (
        f"利润分析: {status}\n"
        f"  售价: ${data['revenue']:.2f} | 总成本: ${data['total_cost']:.2f}\n"
        f"  净利润: ${data['net_profit']:.2f} | 净利率: {data['net_margin_pct']}%\n"
        f"  毛利率: {data['gross_margin_pct']}% | ROI: {data['roi_pct']}%\n"
        f"  盈亏平衡售价: ${data['breakeven_price']:.2f}\n"
        f"  售价/成本倍数: {data['price_to_cost_ratio']:.1f}x\n"
        f"  主要成本: {', '.join(f'{k}={v}%' for k, v in sorted(data['costs'].items(), key=lambda x: -x[1])[:3])}"
    )
