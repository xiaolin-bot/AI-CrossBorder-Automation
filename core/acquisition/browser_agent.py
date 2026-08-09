"""
browser-use 封装 - AI 驱动浏览器自动化采集

核心能力:
  1. 复用 Chrome Profile 登录态 (避免重复登录 1688)
  2. LLM 指导浏览器搜索商品、提取详情
  3. 人工介入: 检测到验证码/登录页时暂停，通知用户完成
  4. 行为随机化: 操作间隔/滚动随机（防检测）

用法:
  agent = ProductBrowserAgent()
  products = await agent.search_1688("蓝牙耳机", max_results=5)
"""

import json
import logging
import os
from typing import Optional
from pathlib import Path

from browser_use import Agent, Browser, Controller
from browser_use.llm import ChatDeepSeek

from core.config.settings import deepseek
from core.stealth.behavior import HumanInTheLoop, BehaviorRandomizer, is_challenge_page
from core.acquisition.normalizer import parse_price_range, parse_sales

logger = logging.getLogger(__name__)


class ProductBrowserAgent:
    """AI 驱动浏览器采集 Agent (含人工介入 + 行为随机化)"""

    def __init__(
        self,
        model: str = "deepseek-chat",
        base_url: Optional[str] = None,
        api_key: Optional[str] = None,
        chrome_profile: Optional[str] = "Default",
        headless: bool = False,
    ):
        self.model = model
        self.base_url = base_url or deepseek.BASE_URL
        self.api_key = api_key or deepseek.API_KEY
        self.chrome_profile = chrome_profile
        self.headless = headless

        # browser-use 原生 DeepSeek LLM
        self.llm = ChatDeepSeek(
            model=self.model,
            api_key=self.api_key,
            base_url=self.base_url,
        )

        self.browser: Optional[Browser] = None
        self.controller = Controller()

        # 反检测模块
        self.hitl = HumanInTheLoop()
        self.rand = BehaviorRandomizer()

    async def _ensure_browser(self) -> Browser:
        """初始化浏览器 (复用 Chrome Profile 或 CDP)"""
        if self.browser is None:
            cdp_url = os.getenv("CDP_URL", "")
            if cdp_url:
                logger.info(f"使用 CDP 连接 Chrome: {cdp_url}")
                self.browser = Browser(cdp_url=cdp_url)
            elif self.chrome_profile:
                logger.info(f"使用 Chrome Profile: {self.chrome_profile}")
                self.browser = Browser.from_system_chrome(
                    profile_directory=self.chrome_profile,
                    headless=self.headless,
                )
            else:
                # 使用持久化浏览器数据目录，保持登录态
                from pathlib import Path
                data_dir = Path("data/browser_profile")
                data_dir.mkdir(parents=True, exist_ok=True)
                logger.info(f"使用持久化浏览器配置: {data_dir}")
                self.browser = Browser(
                    headless=self.headless,
                    user_data_dir=str(data_dir.absolute()),
                )
        return self.browser

    async def search_1688(
        self,
        keyword: str,
        max_results: int = 5,
        max_steps: int = 30,
    ) -> list[dict]:
        """
        在 1688 搜索商品并提取详情

        Args:
            keyword: 中文搜索关键词 (如 "无线蓝牙耳机")
            max_results: 提取商品数量上限
            max_steps: Agent 最大执行步数

        Returns:
            商品列表 [{"title": ..., "price": ..., "sales": ..., ...}]
        """
        browser = await self._ensure_browser()

        task = f"""
        请完成以下任务:
        1. 打开 1688.com
        2. 在搜索框输入关键词 "{keyword}" 并按回车
        3. 等待搜索结果加载完成
        4. 提取前 {max_results} 个商品的信息，包含:
           - 商品标题 (title)
           - 价格 (price)
           - 月销量 (sales)
           - 供应商名称 (supplier)
           - 商品链接 (url)
           - 主图链接 (image_url)
        5. 将提取的数据以 JSON 格式返回
        6. 如果遇到滑块验证码，尝试等待或手动处理

        注意:
        - 使用已登录的浏览器会话
        - 每个商品完整提取
        - 如果遇到反爬，降低速度
        """

        # 行为随机化: 随机延迟模拟人类
        import asyncio
        await asyncio.sleep(self.rand.action_delay(2, 5))

        # 检查当前页面是否为验证页面
        page = await browser.get_current_page()
        try:
            page_url = page.url
            page_title = await page.title()
            challenge = is_challenge_page(url=page_url, title=page_title)
            if challenge:
                await self.hitl.wait_for_human(
                    challenge_type=challenge,
                    platform="1688",
                    url=page_url,
                    detail=f"搜索 {keyword} 时遇到 {challenge} 页面",
                )
        except Exception:
            pass

        agent = Agent(
            task=task,
            llm=self.llm,
            browser=browser,
            controller=self.controller,
            max_steps=max_steps,
        )

        logger.info(f"开始 1688 搜索: {keyword}")
        result = await agent.run()
        logger.info(f"搜索完成")
        # 解析 Agent 输出为商品列表
        products = self._parse_result(result)
        return products[:max_results]

    async def get_product_detail(self, product_url: str) -> dict:
        """
        提取 1688 商品详情页信息

        Args:
            product_url: 1688 商品详情页 URL

        Returns:
            商品详情 dict
        """
        browser = await self._ensure_browser()

        task = f"""
        请打开以下商品链接，提取完整的商品信息:
        {product_url}

        提取内容包括:
        1. 商品标题
        2. 价格区间 (原价/批发价)
        3. 规格参数 (SKU)
        4. 详细描述
        5. 主图 + 详情图 URL
        6. 供应商信息 (名称、评分、成立年限)
        7. 发货地
        8. 月销量 / 累计评价

        以 JSON 格式返回所有数据。
        """

        agent = Agent(
            task=task,
            llm=self.llm,
            browser=browser,
            max_steps=40,
        )

        result = await agent.run()
        return self._parse_result(result)

    def _parse_result(self, result) -> list[dict]:
        """解析 Agent 运行结果为结构化数据"""
        # 获取 final_result 字符串
        try:
            # browser-use 0.13.6: result 的 final_result 包含 markdown + JSON
            raw = str(getattr(result, 'final_result', ''))
            if not raw:
                # 尝试从 history 提取
                history = getattr(result, 'model_dump', None)
                if history:
                    raw = str(history())
        except Exception:
            raw = ""

        if raw:
            # 尝试提取 JSON 数组：找 [ 到 ]
            try:
                start = raw.index("[")
                end = raw.rindex("]") + 1
                json_str = raw[start:end]
                # 清理可能存在的 markdown 代码块标记
                json_str = json_str.replace("```json", "").replace("```", "")
                parsed = json.loads(json_str)
                if isinstance(parsed, list) and len(parsed) > 0:
                    # 验证至少有关键字段
                    valid = [p for p in parsed if isinstance(p, dict) and p.get("title")]
                    if valid:
                        return valid
            except (ValueError, json.JSONDecodeError):
                pass

        # 兜底
        logger.warning("未能从 Agent 输出中提取商品数据")
        return []

    async def close(self):
        """释放浏览器资源"""
        if self.browser:
            await self.browser.close()
            self.browser = None
