"""
数据源统一接口定义

所有商品数据源必须实现 BaseDataSource 抽象类：
  - search_products():     按关键词搜索商品列表
  - get_product_detail():  获取单个商品的完整详情
  - normalize_product():   将原始数据标准化为统一格式
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Optional


# ============================================================
# 统一商品数据模型（标准化后的输出）
# ============================================================


@dataclass
class NormalizedProduct:
    """标准化后的商品数据，所有数据源输出统一为此格式"""
    # --- 商品标识 ---
    source_platform: str = ""           # 数据源: 1688 / PDD / Factory
    source_product_id: str = ""         # 数据源的商品 ID
    source_url: str = ""                # 商品详情页 URL
    title: str = ""                     # 商品标题 (中文)

    # --- 价格 (统一标准化) ---
    price_min: float = 0.0              # 最低价 (CNY)
    price_max: float = 0.0              # 最高价 (CNY)
    currency: str = "CNY"               # 货币代码
    moq: int = 1                        # 最小起订量

    # --- 销量 ---
    monthly_sales: Optional[int] = None  # 月销量
    total_sales: Optional[int] = None    # 累计销量
    review_count: Optional[int] = None   # 评价数

    # --- 供应商 ---
    supplier_name: str = ""
    supplier_rating: Optional[float] = None
    supplier_years: Optional[int] = None  # 成立年限

    # --- 图片 ---
    image_urls: list[str] = field(default_factory=list)
    video_url: Optional[str] = None

    # --- 规格 ---
    specs: dict = field(default_factory=dict)   # 规格参数 {key: value}
    category_path: str = ""                     # 类目路径
    weight_g: Optional[float] = None            # 重量 (克)
    packaging: str = ""                         # 包装信息
    shipping_from: str = ""                     # 发货地

    # --- 原始数据 ---
    raw_data: dict = field(default_factory=dict)  # 原始数据保留


# ============================================================
# 抽象基类
# ============================================================


class BaseDataSource(ABC):
    """数据源适配器基类"""

    @property
    @abstractmethod
    def platform_name(self) -> str:
        """数据源名称，如 '1688' / 'PDD'"""
        ...

    @abstractmethod
    async def search_products(
        self,
        keyword: str,
        max_results: int = 20,
        **kwargs,
    ) -> list[NormalizedProduct]:
        """
        按关键词搜索商品

        Args:
            keyword: 搜索关键词
            max_results: 最大返回数量
            **kwargs: 数据源特定参数（如 market, category 等）

        Returns:
            标准化商品列表
        """
        ...

    @abstractmethod
    async def get_product_detail(
        self,
        product_id: str,
        url: Optional[str] = None,
    ) -> Optional[NormalizedProduct]:
        """
        获取单个商品详情

        Args:
            product_id: 数据源的商品 ID
            url: 商品页面 URL (可选)

        Returns:
            标准化商品，或 None
        """
        ...

    @abstractmethod
    def normalize_product(self, raw: dict) -> NormalizedProduct:
        """
        将数据源原始数据转换为统一格式

        Args:
            raw: 数据源原始返回数据

        Returns:
            标准化商品
        """
        ...
