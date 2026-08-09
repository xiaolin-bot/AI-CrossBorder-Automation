"""
1688 数据源适配器 v3 — 基于 1688-cli（真实浏览器，不被封）
"""
import subprocess, json, re, time
from typing import Optional
from dataclasses import dataclass, field


@dataclass
class Product:
    source_platform: str = "1688"
    source_product_id: str = ""
    source_url: str = ""
    title: str = ""
    price_min: float = 0.0
    price_max: float = 0.0
    currency: str = "CNY"
    image_urls: list = field(default_factory=list)
    supplier_name: str = ""
    monthly_sales: Optional[int] = None


def _run_1688(*args, timeout=30) -> dict:
    """执行 1688-cli 命令并返回解析后的 JSON"""
    try:
        result = subprocess.run(
            ["cmd", "/c", "1688"] + list(args),
            capture_output=True, text=True, timeout=timeout,
            encoding="utf-8", errors="replace",
        )
        out = result.stdout.strip()
        # 找到第一个 { 开始解析 JSON
        start = out.find("{")
        if start >= 0:
            out = out[start:]
            return json.loads(out)
        return {}
    except subprocess.TimeoutExpired:
        return {}
    except json.JSONDecodeError:
        return {}


def search_products(keyword: str, max_results: int = 20) -> list[Product]:
    """搜索 1688 商品，返回 Product 列表（含主图）"""
    data = _run_1688("search", keyword, "--max", str(max_results), "--json")
    if not data or "offers" not in data:
        return []

    products = []
    for item in data["offers"]:
        price = item.get("price", {}) or {}
        p = Product(
            source_product_id=str(item.get("offerId", "")),
            source_url=f"https://detail.1688.com/offer/{item.get('offerId', '')}.html",
            title=item.get("title", ""),
            price_min=float(price.get("min", 0) or 0),
            price_max=float(price.get("max", 0) or 0),
            currency="CNY",
            image_urls=[item.get("image", "")] if item.get("image") else [],
            supplier_name=item.get("supplier", {}).get("name", "") if item.get("supplier") else "",
        )
        # 从 offer 详情获取更多图片
        if p.source_product_id:
            detail = _run_1688("offer", p.source_product_id, "--get", "images", "--json", timeout=20)
            if detail and isinstance(detail, list):
                p.image_urls = detail[:5]
            time.sleep(1)  # 礼貌间隔
        products.append(p)

    return products
