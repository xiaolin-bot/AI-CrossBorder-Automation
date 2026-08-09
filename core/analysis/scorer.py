"""
爆款评分 Crew - 2 个 Agent 协作

流程:
  Agent 商品分析师: 提取结构化商品信息
  Agent 爆款评分师: 五维度评分 + 综合结论

输入: 1688 商品原始数据 (JSON)
输出: ProductScoreReport
"""

import logging
import os

# Windows 控制台编码修复
if os.name == "nt":
    import io
    import sys
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from crewai import Agent, Task, Crew, LLM

from core.config.settings import deepseek
from core.analysis.models import ProductScoreReport, DimensionScore

logger = logging.getLogger(__name__)

ANALYSIS_SYSTEM = """你是一位资深的跨境电商选品专家。精通 1688 平台商品分析，
能从商品信息中提取关键特征、成本结构、供应商实力，为海外爆款评分做准备。"""

SCORER_SYSTEM = """你是一位顶级的跨境电商爆款评估专家，精通 Amazon、Shopify、TikTok Shop 等平台。
你严格从五个维度评估产品，每个维度给出 0-100 分，最后综合评分。

评分标准:

1. 市场需求 (权重 30%)
   - 该品类在海外是否有稳定/增长的需求
   - 是否属于高频消耗品/刚需品
   - 搜素趋势是否向上

2. 竞争程度 (权重 20%)
   - 同品类竞品数量和质量
   - 头部品牌垄断程度
   - 新卖家进入难度
   - 高分 = 竞争小/蓝海, 低分 = 竞争激烈/红海

3. 利润空间 (权重 25%)
   - 1688 拿货价 vs 海外售价的倍数
   - 物流成本占比
   - 是否有溢价空间(品牌、设计、功能)
   - 通常 3-5 倍定价为健康

4. 海外适配度 (权重 15%)
   - 产品是否需认证/合规 (CE/FCC/UL)
   - 电压/尺寸/语言/文化适配性
   - 售后复杂度
   - 物流友好度(体积/重量/是否易碎)

5. 视觉传播能力 (权重 10%)
   - 产品是否"上镜"——适合拍照/视频展示
   - 是否容易通过图片传达卖点
   - 在 TikTok/Instagram 等平台是否有传播潜力

综合评分:
  - 90-100: 强烈推荐，立即测试
  - 70-89: 值得测试，控制数量
  - 50-69: 谨慎评估，需更多数据
  - 0-49: 建议放弃
"""


def create_deepseek_llm(temperature=0.3, max_tokens=4096):
    return LLM(
        model=f"openai/{deepseek.MODEL}",
        base_url=deepseek.BASE_URL,
        api_key=deepseek.API_KEY,
        temperature=temperature,
        max_tokens=max_tokens,
        timeout=90,
        max_retries=1,
    )


class ScoringCrew:
    """爆款评分 Crew"""

    def __init__(self, verbose: bool = True):
        self.verbose = verbose

        # ---- Agents ----
        self.analyst = Agent(
            role="跨境电商商品分析师",
            goal="从 1688 商品数据中提取结构化信息，为评分提供基础",
            backstory=ANALYSIS_SYSTEM,
            llm=create_deepseek_llm(temperature=0.2),
            verbose=self.verbose,
            max_iter=8,
        )

        self.scorer = Agent(
            role="跨境电商爆款评分师",
            goal="严格按五维度评估商品，给出 0-100 分的爆款评分和行动建议",
            backstory=SCORER_SYSTEM,
            llm=create_deepseek_llm(temperature=0.3, max_tokens=8192),
            verbose=self.verbose,
            max_iter=10,
        )

        # ---- Tasks ----
        self.analysis_task = Task(
            description=(
                "以下是来自 1688 的商品原始数据，请提取并整理关键信息:\n\n"
                "{product_data}\n\n"
                "请整理为以下结构:\n"
                "- 商品名称\n"
                "- 价格区间 (批发价/零售价)\n"
                "- 月销量 / 累计评价\n"
                "- 主要规格参数\n"
                "- 供应商信息 (名称、评分、实力)\n"
                "- 主图描述 (产品外观、场景)\n"
                "- 目标客群推测\n\n"
                "输出结构化中文描述。"
            ),
            expected_output="结构化商品信息",
            agent=self.analyst,
        )

        self.scoring_task = Task(
            description=(
                "基于以下商品信息，直接进行爆款评分:\n\n"
                "{product_data}\n\n"
                "严格按五个维度逐项评分，每个维度给出 0-100 分和评分理由。\n"
                "最后综合计算出总评分，给出核心优势、主要风险和建议。\n\n"
                "评分要严格、客观，不要随意给高分。"
            ),
            expected_output="爆款评分报告",
            agent=self.scorer,
            output_pydantic=ProductScoreReport,
        )

        # ---- Crew ----
        # 两个任务都接收同样的 product_data 输入
        # analysis_task 做商品分析 (为扩展预留)
        # scoring_task 直接基于原始数据评分
        self.crew = Crew(
            agents=[self.analyst, self.scorer],
            tasks=[self.analysis_task, self.scoring_task],
            process="sequential",
            verbose=self.verbose,
        )

    def run(self, product_data: str) -> ProductScoreReport:
        """执行爆款评分"""
        logger.info("启动爆款评分")
        result = self.crew.kickoff(inputs={"product_data": product_data})

        # 取结构化输出: result.pydantic 是最后一个 output_pydantic task 的结果
        if result.pydantic is not None:
            return result.pydantic

        # 从 tasks_output 取
        if result.tasks_output:
            for task_out in reversed(result.tasks_output):
                if hasattr(task_out, "pydantic") and task_out.pydantic is not None:
                    return task_out.pydantic

        # 兜底
        logger.warning("未能从 crewAI 输出中提取结构化数据，使用默认值")
        return ProductScoreReport(
            product_name="解析失败",
            market_demand=DimensionScore(score=0, reason="数据解析失败"),
            competition=DimensionScore(score=0, reason="数据解析失败"),
            profit_margin=DimensionScore(score=0, reason="数据解析失败"),
            overseas_fit=DimensionScore(score=0, reason="数据解析失败"),
            visual_appeal=DimensionScore(score=0, reason="数据解析失败"),
            total_score=0,
            advantages=["无法分析"],
            risks=["数据解析失败"],
            verdict="放弃",
            verdict_reason="无法从商品数据中提取有效信息",
        )
