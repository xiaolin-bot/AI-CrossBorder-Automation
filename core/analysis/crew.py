"""
crewAI 团队定义 - 跨境电商分析工作流

3 个 Agent 协作:
  Product Analysis Agent → Market Research Agent → Copywriting Agent

使用 DeepSeek V4 Flash 作为 LLM 后端 (OpenAI 兼容接口)
"""

import logging
from typing import Optional

from crewai import Agent, Task, Crew, LLM

from core.config.settings import deepseek
from core.analysis.models import (
    ProductAnalysis,
    MarketResearch,
    ProductListing,
    AnalysisResult,
)

logger = logging.getLogger(__name__)


def create_deepseek_llm(
    model: Optional[str] = None,
    temperature: float = 0.3,
    max_tokens: int = 4096,
) -> LLM:
    """创建 DeepSeek LLM 实例"""
    return LLM(
        model=f"openai/{model or deepseek.MODEL}",
        base_url=deepseek.BASE_URL,
        api_key=deepseek.API_KEY,
        temperature=temperature,
        max_tokens=max_tokens,
    )


class ECommerceCrew:
    """
    跨境电商分析 Crew

    工作流:
      1. 分析国内商品数据 → ProductAnalysis
      2. 研究海外市场 → MarketResearch + 测试决策
      3. 生成海外 Listing → ProductListing
    """

    def __init__(self, verbose: bool = True):
        self.verbose = verbose

        # ---- 创建 LLM (不同 Agent 可用不同温度) ----
        self.analysis_llm = create_deepseek_llm(temperature=0.2)  # 分析需精确
        self.research_llm = create_deepseek_llm(temperature=0.4)  # 研究需创意
        self.copy_llm = create_deepseek_llm(
            temperature=0.7,  # 文案需创造力
            max_tokens=8192,
        )

        # ---- Agent 定义 ----
        self.product_analyst = Agent(
            role="跨境电商产品分析师",
            goal="深度分析国内商品，提取关键特征、成本结构和供应商信息",
            backstory=(
                "你是一位资深的跨境电商选品专家，精通 1688、拼多多等平台的产品分析。"
                "你能从商品信息中快速识别出产品的核心卖点、目标客群和成本结构，"
                "为海外市场分析奠定基础。"
            ),
            llm=self.analysis_llm,
            verbose=self.verbose,
            max_iter=10,
        )

        self.market_researcher = Agent(
            role="海外市场研究员",
            goal="研究海外市场需求、竞争格局和定价策略，判断产品是否值得测试",
            backstory=(
                "你是一位专注于跨境电商的市场研究专家。你熟悉 Amazon、Shopify、eBay 等平台"
                "的品类格局，能通过品竞争品分析、需求趋势判断产品的海外市场潜力。"
                "你擅长做出数据驱动的'是否值得测试'决策。"
            ),
            llm=self.research_llm,
            verbose=self.verbose,
            max_iter=12,
        )

        self.copywriter = Agent(
            role="跨境电商文案专家",
            goal="将国内商品信息转化为高转化率的英文 Listing",
            backstory=(
                "你是一位精通英语的跨境电商文案专家，精通 Amazon、Shopify 平台"
                "的 Listing 优化策略。你能写出包含 SEO 关键词的标题、有说服力的卖点、"
                "引人入胜的产品描述和适合广告投放的营销文案。"
            ),
            llm=self.copy_llm,
            verbose=self.verbose,
            max_iter=15,
        )

        # ---- Task 定义 ----
        self.analysis_task = Task(
            description=(
                "基于以下国内商品数据，进行深度分析:\n"
                "{product_data}\n\n"
                "请提取并分析:\n"
                "1. 商品中文标题和分类\n"
                "2. 价格区间和最小起订量\n"
                "3. 供应商信息和评分\n"
                "4. 月销量数据\n"
                "5. 关键特征和目标受众\n\n"
                "输出结构化分析结果。"
            ),
            expected_output="结构化的产品分析报告",
            agent=self.product_analyst,
            output_pydantic=ProductAnalysis,
        )

        self.research_task = Task(
            description=(
                "基于以下产品分析结果和目标市场信息，进行海外市场研究:\n"
                "{analysis_result}\n\n"
                "目标市场: {target_market}\n\n"
                "请研究:\n"
                "1. 该品类在海外市场的规模与趋势\n"
                "2. 主要竞品分析 (品牌、价格、卖点)\n"
                "3. 合理的海外售价区间\n"
                "4. 需求趋势判断\n"
                "5. 最终决策: 是否值得测试?\n"
                "   - 如果值得: 建议测试数量、渠道、优化方向\n"
                "   - 如果不值: 详细说明原因\n"
                "   - 如果数据不足: 说明还需要什么信息"
            ),
            expected_output="海外市场研究报告和测试决策",
            agent=self.market_researcher,
            context=[self.analysis_task],
            output_pydantic=MarketResearch,
        )

        self.copywriting_task = Task(
            description=(
                "基于产品分析和市场研究结果，生成适合 {platform} 平台的\n"
                "完整英文商品 Listing:\n\n"
                "产品数据: {analysis_result}\n"
                "市场研究: {research_result}\n"
                "目标平台: {platform}\n"
                "目标市场: {target_market}\n\n"
                "需要生成:\n"
                "1. 英文标题 (含 SEO 关键词，符合平台规则)\n"
                "2. 5 个核心卖点 (Bullet Points)\n"
                "3. 详细产品描述 (2-3 段，具说服力)\n"
                "4. SEO 关键词列表 (10-15 个)\n"
                "5. 营销文案 (可用于广告投放)\n"
                "6. 建议售价 USD\n"
                "7. 推荐类目路径"
            ),
            expected_output="完整的英文商品 Listing",
            agent=self.copywriter,
            context=[self.analysis_task, self.research_task],
            output_pydantic=ProductListing,
        )

        # ---- Crew 组装 ----
        self.crew = Crew(
            agents=[
                self.product_analyst,
                self.market_researcher,
                self.copywriter,
            ],
            tasks=[
                self.analysis_task,
                self.research_task,
                self.copywriting_task,
            ],
            process="sequential",  # 顺序执行: 分析 → 研究 → 文案
            verbose=self.verbose,
        )

    def run(
        self,
        product_data: str,
        target_market: str = "US",
        platform: str = "Amazon",
    ) -> AnalysisResult:
        """
        执行全部分析流程

        Args:
            product_data: 国内商品信息的文本描述或 JSON
            target_market: 目标市场 (US/EU/JP/...)
            platform: 目标平台 (Amazon/Shopify/eBay/独立站)

        Returns:
            AnalysisResult 包含产品分析、市场研究和最终 Listing
        """
        logger.info(f"启动跨境电商分析: market={target_market}, platform={platform}")

        inputs = {
            "product_data": product_data,
            "target_market": target_market,
            "platform": platform,
        }

        # 执行 Crew (顺序执行)
        result = self.crew.kickoff(inputs=inputs)

        # 组装完整结果
        return AnalysisResult(
            product=result["analysis_task"].pydantic
            if hasattr(result["analysis_task"], "pydantic")
            else self.analysis_task.output_pydantic,
            market=result["research_task"].pydantic
            if hasattr(result["research_task"], "pydantic")
            else self.research_task.output_pydantic,
            listing=result["copywriting_task"].pydantic
            if hasattr(result["copywriting_task"], "pydantic")
            else self.copywriting_task.output_pydantic,
        )
