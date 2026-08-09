"""
商品数据标准化引擎

统一处理从各数据源采集的原始数据：
  - 价格标准化：'¥20-¥35' → price_min=20.0, price_max=35.0, currency=CNY
  - 销量标准化：'1.2万' → 12000
  - 重量/单位标准化
  - 标题清洗
  - URL 归一化

所有 AI 分析必须使用标准化后的数据。
"""

import logging
import re
from typing import Optional

logger = logging.getLogger(__name__)


# ============================================================
# 价格标准化
# ============================================================

def parse_price_range(price_raw: str) -> tuple[float, float, str]:
    """
    解析价格字符串为数值和货币

    Examples:
        '¥20-¥35'      → (20.0, 35.0, 'CNY')
        '¥68'           → (68.0, 68.0, 'CNY')
        '$9.99-$19.99'  → (9.99, 19.99, 'USD')
        '1.5-3.5元'     → (1.5, 3.5, 'CNY')
        ''              → (0.0, 0.0, 'CNY')

    Returns:
        (price_min, price_max, currency)
    """
    if not price_raw or not isinstance(price_raw, str):
        return (0.0, 0.0, "CNY")

    price_raw = price_raw.strip()
    if not price_raw:
        return (0.0, 0.0, "CNY")

    # 检测货币符号
    currency = "CNY"
    if "$" in price_raw or "USD" in price_raw.upper():
        currency = "USD"
    elif "€" in price_raw or "EUR" in price_raw.upper():
        currency = "EUR"

    # 移除货币符号和空格
    cleaned = re.sub(r'[¥￥$\€\s]', '', price_raw)
    # 移除货币代码
    cleaned = re.sub(r'(?i)(CNY|USD|EUR|RMB)', '', cleaned)

    parts = re.split(r'[-~～]', cleaned)
    try:
        prices = [float(p.strip()) for p in parts if p.strip()]
        if len(prices) >= 2:
            return (min(prices), max(prices), currency)
        elif len(prices) == 1:
            return (prices[0], prices[0], currency)
    except (ValueError, TypeError):
        pass

    return (0.0, 0.0, currency)


# ============================================================
# 销量标准化
# ============================================================

def parse_sales(sales_raw) -> Optional[int]:
    """
    解析销量字符串为整数

    Examples:
        '1289'  → 1289
        '1.2万' → 12000
        '2000+' → 2000
        None    → None
    """
    if sales_raw is None:
        return None
    try:
        s = str(sales_raw).replace(',', '').replace('+', '').strip()
        if not s:
            return None
        if '万' in s:
            return int(float(s.replace('万', '')) * 10000)
        if 'k' in s.lower():
            return int(float(s.lower().replace('k', '')) * 1000)
        return int(float(s))
    except (ValueError, TypeError):
        return None


# ============================================================
# 重量标准化
# ============================================================

def parse_weight(weight_raw) -> Optional[float]:
    """
    解析重量为克 (g)

    Examples:
        '45g'     → 45.0
        '0.5kg'   → 500.0
        '200克'   → 200.0
        None      → None
    """
    if weight_raw is None:
        return None
    try:
        s = str(weight_raw).strip().lower()
        if not s:
            return None
        # 提取数字
        num_match = re.search(r'(\d+\.?\d*)', s)
        if not num_match:
            return None
        value = float(num_match.group(1))
        if 'kg' in s:
            return value * 1000
        if '斤' in s:
            return value * 500
        if 'kg' not in s and 'g' in s:
            return value
        return value
    except (ValueError, TypeError):
        return None


# ============================================================
# 标题清洗
# ============================================================

def clean_title(title: str) -> str:
    """
    清洗商品标题：
    - 去除多余空格
    - 去除尾部特殊字符
    - 截断过长标题

    Args:
        title: 原始标题

    Returns:
        清洗后的标题
    """
    if not title:
        return ""
    title = title.strip()
    # 合并多余空格
    title = re.sub(r'\s+', ' ', title)
    # 去除尾部特殊字符
    title = title.rstrip('.,;:！。，；：、-~～')
    # 限制长度
    return title[:200]


# ============================================================
# 类目标准化
# ============================================================

def normalize_category(category_raw: str) -> str:
    """清洗类目路径"""
    if not category_raw:
        return ""
    return category_raw.strip().strip('/').strip('>')


# ============================================================
# 货币转换 (参考汇率, 用于利润计算)
# ============================================================

# 参考汇率 (可被 .env 覆盖)
_EXCHANGE_RATES: dict[str, float] = {
    "CNY_USD": 0.14,     # 1 CNY = 0.14 USD
    "CNY_EUR": 0.13,     # 1 CNY = 0.13 EUR
    "USD_CNY": 7.15,     # 1 USD = 7.15 CNY
}

def get_exchange_rate(from_currency: str, to_currency: str) -> float:
    """获取参考汇率"""
    if from_currency == to_currency:
        return 1.0
    key = f"{from_currency}_{to_currency}".upper()
    rate = _EXCHANGE_RATES.get(key)
    if rate is not None:
        return rate
    # 尝试反向
    rev_key = f"{to_currency}_{from_currency}".upper()
    rev_rate = _EXCHANGE_RATES.get(rev_key)
    if rev_rate:
        return 1.0 / rev_rate
    logger.warning(f"未找到汇率: {key}")
    return 1.0


def convert_currency(amount: float, from_currency: str, to_currency: str) -> float:
    """货币转换"""
    rate = get_exchange_rate(from_currency, to_currency)
    return round(amount * rate, 2)
