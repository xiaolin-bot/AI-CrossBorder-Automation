"""
翻译模块 - OPUS-MT 引擎 + LLM 后处理

三层翻译策略:
  1. OPUS-MT: 批量快速翻译 (离线、免费)
  2. 电商术语表: 后处理校正专业词汇
  3. DeepSeek LLM: 润色翻译结果，确保自然地道

用法:
  t = Translator()
  en = t.translate("这款蓝牙耳机支持主动降噪")
"""

import logging
from typing import Optional

# OPUS-MT (通过 argostranslate)
try:
    import argostranslate.package
    import argostranslate.translate

    ARGOS_AVAILABLE = True
except ImportError:
    ARGOS_AVAILABLE = False

# LLM 润色
from openai import OpenAI
from core.config.settings import deepseek

logger = logging.getLogger(__name__)

# 电商常用术语对照表 (校正 OPUS-MT 翻译)
E_COMMERCE_GLOSSARY = {
    "主动降噪": "Active Noise Cancellation (ANC)",
    "蓝牙": "Bluetooth",
    "续航": "battery life",
    "快充": "fast charging",
    "无线": "wireless",
    "防水": "waterproof",
    "防摔": "drop-resistant / shockproof",
    "材质": "material",
    "容量": "capacity",
    "尺寸": "dimensions",
    "重量": "weight",
    "包装": "packaging / package includes",
    "保修": "warranty",
    "退换货": "returns and exchanges",
    "批发价": "wholesale price",
    "起订量": "Minimum Order Quantity (MOQ)",
    "现货": "in stock",
    "定制": "customizable / OEM",
    "样品": "sample",
    "供应商": "supplier",
    "工厂": "factory",
    "代发": "dropshipping",
    "一件代发": "dropshipping supported",
}


class Translator:
    """
    跨境电商翻译引擎

    策略:
      - 优先使用 OPUS-MT 批量翻译 (离线免费)
      - 电商术语表校正行业词汇
      - LLM 润色确保自然度
    """

    def __init__(self, use_llm_refinement: bool = True):
        self.use_llm_refinement = use_llm_refinement

        # 初始化 OPUS-MT
        self._argos_installed = False
        if ARGOS_AVAILABLE:
            self._install_argos_package()
        else:
            logger.warning("argostranslate 未安装，将回退到 LLM 翻译")

        # LLM 客户端 (用于润色)
        if use_llm_refinement and deepseek.API_KEY:
            self.llm = OpenAI(
                base_url=deepseek.BASE_URL,
                api_key=deepseek.API_KEY,
            )
        else:
            self.llm = None

    def _install_argos_package(self):
        """安装 OPUS-MT 中英翻译包 (仅首次)"""
        try:
            argostranslate.package.update_package_index()
            available_packages = argostranslate.package.get_available_packages()
            package_to_install = next(
                filter(
                    lambda x: x.from_code == "zh" and x.to_code == "en",
                    available_packages,
                ),
                None,
            )
            if package_to_install:
                argostranslate.package.install_from_path(
                    package_to_install.download()
                )
                self._argos_installed = True
                logger.info("OPUS-MT 中英翻译包安装完成")
        except Exception as e:
            logger.warning(f"OPUS-MT 安装失败: {e}")

    def _apply_glossary(self, text: str) -> str:
        """应用电商术语表校正"""
        for cn, en in E_COMMERCE_GLOSSARY.items():
            text = text.replace(cn, en)
        return text

    def _llm_refine(self, text: str) -> str:
        """使用 LLM 润色翻译结果"""
        if not self.llm:
            return text

        try:
            resp = self.llm.chat.completions.create(
                model=deepseek.MODEL,
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "你是一位跨境电商英语文案专家。请润色以下翻译，"
                            "使其符合电商产品描述的英语表达习惯，"
                            "确保专业、自然、有说服力。"
                            "直接输出润色后的结果，不加解释。"
                        ),
                    },
                    {"role": "user", "content": text},
                ],
                temperature=0.3,
                max_tokens=2048,
            )
            return resp.choices[0].message.content or text
        except Exception as e:
            logger.warning(f"LLM 润色失败: {e}")
            return text

    def translate(self, text: str, refine: bool = True) -> str:
        """
        将中文翻译为英文

        Args:
            text: 中文文本
            refine: 是否使用 LLM 润色

        Returns:
            英文翻译
        """
        # Step 1: 应用电商术语表
        text_with_glossary = self._apply_glossary(text)

        # Step 2: OPUS-MT 翻译
        translated = text_with_glossary
        if self._argos_installed:
            try:
                translated = argostranslate.translate.translate(
                    text_with_glossary, "zh", "en"
                )
            except Exception as e:
                logger.warning(f"OPUS-MT 翻译失败: {e}")

        # Step 3: LLM 润色
        if refine and self.use_llm_refinement:
            translated = self._llm_refine(translated)

        return translated

    def translate_batch(self, texts: list[str]) -> list[str]:
        """批量翻译"""
        return [self.translate(t) for t in texts]
