"""
数据源适配器层 — 统一多平台商品采集接口

每个数据源实现 BaseDataSource 抽象类:
  - _1688DataSource: 复用 browser_agent.py 的 ProductBrowserAgent
  - PDDDataSource: (预留) 拼多多
  - FactoryDataSource: (预留) 工厂直供

工厂方法:
  source = create_data_source("1688")
  products = await source.search_products("蓝牙耳机")
"""

from typing import Optional

from core.acquisition.sources.base import BaseDataSource, NormalizedProduct
from core.acquisition.sources.source_1688 import _1688DataSource


def create_data_source(
    platform: str,
    headless: bool = False,
    chrome_profile: Optional[str] = "Default",
) -> BaseDataSource:
    """
    创建数据源适配器实例

    Args:
        platform: 平台名称，如 "1688"
        headless: 是否无头浏览器
        chrome_profile: Chrome profile 名称

    Returns:
        BaseDataSource 实现

    Raises:
        ValueError: 不支持的平台
    """
    platform_map: dict[str, type[BaseDataSource]] = {
        "1688": _1688DataSource,
    }
    cls = platform_map.get(platform.upper())
    if cls is None:
        raise ValueError(f"不支持的数据源: {platform}。支持: {list(platform_map.keys())}")
    return cls(headless=headless, chrome_profile=chrome_profile)


__all__ = [
    "BaseDataSource",
    "NormalizedProduct",
    "_1688DataSource",
    "create_data_source",
]
