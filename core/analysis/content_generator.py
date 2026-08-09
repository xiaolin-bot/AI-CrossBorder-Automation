"""
商品内容生成 Agent - 将中国商品数据转为海外英文商品页面

输入: 中国商品数据 (JSON)
输出: ProductContent (标题/卖点/描述/SEO/TikTok卖点/广告文案)
"""

import logging
import os

if os.name == "nt":
    import io, sys
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from crewai import Agent, Task, Crew, LLM

from core.config.settings import deepseek
from core.analysis.models import ProductContent

logger = logging.getLogger(__name__)

COPYWRITER_SYSTEM = """You are a senior e-commerce copywriter specializing in Amazon and TikTok Shop listings.

Your writing rules:
- NATIVE English only — write like a native speaker, not a translator
- No exaggerations or false claims — use real features, real benefits
- Amazon style: clear, benefit-driven, keyword-rich
- TikTok style: short, punchy, hook-driven, visual
- SEO: naturally integrate keywords without keyword stuffing
- Always write for the US market audience
"""


def create_llm(temperature=0.5, max_tokens=8192):
    return LLM(
        model=f"openai/{deepseek.MODEL}",
        base_url=deepseek.BASE_URL,
        api_key=deepseek.API_KEY,
        temperature=temperature,
        max_tokens=max_tokens,
        timeout=90,
        max_retries=1,
    )


class ContentGenerationCrew:
    """商品内容生成 Crew — 单个 Copywriter Agent"""

    def __init__(self, verbose: bool = True):
        self.verbose = verbose

        self.copywriter = Agent(
            role="E-Commerce Copywriter",
            goal="Turn Chinese product data into native English product pages for Amazon and TikTok Shop",
            backstory=COPYWRITER_SYSTEM,
            llm=create_llm(),
            verbose=self.verbose,
            max_iter=10,
        )

        self.task = Task(
            description=(
                "You are given Chinese product data below. "
                "Create a complete English product page for the US market.\n\n"
                "Product data:\n{product_data}\n\n"
                "You MUST output ALL 6 sections:\n"
                "1. product_title — Amazon-style title with keywords, max 200 chars\n"
                "2. bullet_points — exactly 5 benefit-driven bullet points\n"
                "3. product_description — 2-3 paragraphs, tell a story, include specs naturally\n"
                "4. seo_keywords — 15-20 keywords, include long-tail terms\n"
                "5. tiktok_selling_points — 3-5 short hook-style lines for TikTok videos\n"
                "6. ad_copy — 50-100 words, call-to-action, for FB/Google/TikTok ads\n\n"
                "Rules:\n"
                "- Write in NATIVE English. Never sound like translation.\n"
                "- Never make false claims. Only describe real features.\n"
                "- Amazon: use benefit-driven language, include keywords naturally.\n"
                "- TikTok: short, punchy, hook-focused, visual.\n"
                "- Do NOT include pricing or promotional claims.\n"
                "- Target: US consumers aged 18-45.\n"
            ),
            expected_output="Complete English product page with all 6 sections",
            agent=self.copywriter,
            output_pydantic=ProductContent,
        )

        self.crew = Crew(
            agents=[self.copywriter],
            tasks=[self.task],
            process="sequential",
            verbose=self.verbose,
        )

    def run(self, product_data: str) -> ProductContent:
        """生成英文商品内容"""
        logger.info("启动商品内容生成")
        result = self.crew.kickoff(inputs={"product_data": product_data})

        if result.pydantic is not None:
            return result.pydantic

        if result.tasks_output:
            for t in reversed(result.tasks_output):
                if hasattr(t, "pydantic") and t.pydantic is not None:
                    return t.pydantic

        logger.warning("未能提取结构化输出，返回空内容")
        return ProductContent(
            product_title="",
            bullet_points=[],
            product_description="",
            seo_keywords=[],
            tiktok_selling_points=[],
            ad_copy="",
        )
