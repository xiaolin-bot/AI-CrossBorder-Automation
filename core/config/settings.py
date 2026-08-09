"""
全局配置管理 - 从 .env 读取所有配置
"""

import os
from pathlib import Path
from dotenv import load_dotenv

# 项目根目录
ROOT_DIR = Path(__file__).resolve().parent.parent.parent
load_dotenv(ROOT_DIR / ".env")


class DeepSeekConfig:
    API_KEY: str = os.getenv("DEEPSEEK_API_KEY", "")
    BASE_URL: str = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1")
    MODEL: str = os.getenv("DEEPSEEK_MODEL", "deepseek-chat")


class ShopifyConfig:
    SHOP_NAME: str = os.getenv("SHOPIFY_SHOP_NAME", "")
    ACCESS_TOKEN: str = os.getenv("SHOPIFY_ACCESS_TOKEN", "")
    API_VERSION: str = os.getenv("SHOPIFY_API_VERSION", "2024-07")

    @property
    def graphql_url(self) -> str:
        return f"https://{self.SHOP_NAME}/admin/api/{self.API_VERSION}/graphql.json"

    @property
    def rest_url(self) -> str:
        return f"https://{self.SHOP_NAME}/admin/api/{self.API_VERSION}"


class DatabaseConfig:
    HOST: str = os.getenv("POSTGRES_HOST", "localhost")
    PORT: int = int(os.getenv("POSTGRES_PORT", "5432"))
    DB: str = os.getenv("POSTGRES_DB", "crossborder_platform")
    USER: str = os.getenv("POSTGRES_USER", "crossborder")
    PASSWORD: str = os.getenv("POSTGRES_PASSWORD", "crossborder_secret")


class ProxyConfig:
    ENABLED: bool = os.getenv("PROXY_ENABLED", "false").lower() == "true"
    URL: str = os.getenv("PROXY_URL", "")


class PublishChannel:
    CHANNEL: str = os.getenv("PUBLISH_CHANNEL", "shopify")


class TikTokShopConfig:
    APP_KEY: str = os.getenv("TIKTOK_SHOP_APP_KEY", "")
    APP_SECRET: str = os.getenv("TIKTOK_SHOP_APP_SECRET", "")
    ACCESS_TOKEN: str = os.getenv("TIKTOK_SHOP_ACCESS_TOKEN", "")
    CIPHER: str = os.getenv("TIKTOK_SHOP_CIPHER", "")
    REGION: str = os.getenv("TIKTOK_SHOP_REGION", "US")


class LogConfig:
    LEVEL: str = os.getenv("LOG_LEVEL", "INFO")


# 单例配置对象
deepseek = DeepSeekConfig()
shopify = ShopifyConfig()
database = DatabaseConfig()
proxy = ProxyConfig()
publish = PublishChannel()
tiktok = TikTokShopConfig()
log = LogConfig()
