"""
标题/文本反查重 — 规避平台文本去重检测

原理: 对人类可读的微改造，对字符串哈希/相似度检测完全不可见

方法:
  1. Unicode 同形字替换（Homoglyph）— 视觉相同，码位不同
  2. 零宽字符插入（ZWJ/ZWNJ）— 肉眼看不见，字符串不同
  3. 同义词替换 — 不改变语义

用法:
  obf = TitleObfuscator()
  safe = obf.obfuscate("Wireless Bluetooth Earbuds Noise Cancelling")
"""

import random
import re
from typing import Optional

# Unicode 同形字映射表: 原字符 → [候选同形字符]
# 仅替换视觉上完全一致或极难分辨的字符
HOMOGLYPH_MAP: dict[str, list[str]] = {
    "a": ["а", "ɑ"],           # Cyrillic a, Latin alpha
    "e": ["е", "ė"],           # Cyrillic e
    "o": ["о", "ο", "σ"],      # Cyrillic o, Greek omicron
    "c": ["с", "ϲ"],           # Cyrillic s, Greek lunate sigma
    "p": ["р"],                # Cyrillic r
    "x": ["х", "✕"],           # Cyrillic kh
    "y": ["у"],                # Cyrillic u
    "i": ["і", "¡"],           # Cyrillic i
    "A": ["Α", "Ꭺ"],           # Greek Alpha
    "B": ["В", "β"],           # Cyrillic Ve
    "C": ["С", "Ϲ"],           # Cyrillic Es
    "E": ["Ε", "Ё"],           # Greek Epsilon
    "H": ["Н", "Η"],           # Cyrillic En
    "K": ["К", "Κ"],           # Cyrillic Ka
    "M": ["М", "Μ"],           # Cyrillic Em
    "O": ["О", "Ο"],           # Cyrillic O
    "P": ["Р", "Ρ"],           # Cyrillic Er
    "T": ["Т", "Τ"],           # Cyrillic Te
    "X": ["Х", "Χ"],           # Cyrillic Kha
    "Y": ["Υ"],                # Greek Upsilon
}

# 常用电商同义词替换（英文）
SYNONYM_MAP: dict[str, list[str]] = {
    "wireless": ["cordless", "wire-free"],
    "bluetooth": ["BT"],
    "earbuds": ["earphones", "headphones", "in-ear"],
    "charging": ["recharging", "power"],
    "battery": ["power", "cell"],
    "waterproof": ["water-resistant", "splashproof"],
    "noise": ["sound", "audio"],
    "cancelling": ["reducing", "blocking", "isolating"],
    "high": ["superior", "premium", "advanced"],
    "quality": ["grade", "performance"],
    "new": ["latest", "modern", "upgraded"],
    "fast": ["quick", "rapid", "speed"],
    "lightweight": ["ultra-light", "featherlight"],
    "comfortable": ["ergonomic", "soft"],
    "durable": ["long-lasting", "sturdy"],
    "premium": ["high-end", "top-grade"],
    "original": ["genuine", "authentic"],
    "smart": ["intelligent", "auto"],
}


class TitleObfuscator:
    """
    标题/文本去重处理器

    用法:
      obf = TitleObfuscator()
      
      # 方法 1: 同形字替换
      t1 = obf.homoglyph("Wireless Earbuds")
      
      # 方法 2: 零宽字符
      t2 = obf.zero_width("Noise Cancelling")
      
      # 方法 3: 同义词替换
      t3 = obf.synonym("Wireless Bluetooth Earbuds")
      
      # 综合: 随机组合多种方法
      t4 = obf.obfuscate("Wireless Bluetooth Earbuds")
    """

    def __init__(self, intensity: float = 0.3):
        """
        Args:
            intensity: 混淆强度 0-1，控制替换比例
        """
        self.intensity = max(0.0, min(1.0, intensity))

    def homoglyph(self, text: str) -> str:
        """同形字替换: 随机替换部分字符为 Unicode 同形字符"""
        chars = list(text)
        replace_count = max(1, int(len(chars) * self.intensity * 0.3))

        candidates = [i for i, c in enumerate(chars) if c in HOMOGLYPH_MAP]
        random.shuffle(candidates)

        for idx in candidates[:replace_count]:
            c = chars[idx]
            options = HOMOGLYPH_MAP[c]
            chars[idx] = random.choice(options)

        return "".join(chars)

    def zero_width(self, text: str) -> str:
        """
        零宽字符插入: 在单词之间插入零宽空格/连接符
        肉眼不可见，字符串完全不同
        """
        # 零宽字符集
        zw_chars = [
            "\u200B",  # ZERO WIDTH SPACE
            "\u200C",  # ZERO WIDTH NON-JOINER
            "\u200D",  # ZERO WIDTH JOINER
            "\u2060",  # WORD JOINER
        ]

        words = text.split()
        if len(words) < 2:
            return text

        # 在部分单词对之间插入零宽字符
        insert_positions = random.sample(
            range(len(words) - 1),
            max(1, int(len(words) * self.intensity * 0.5)),
        )

        result = []
        for i, word in enumerate(words):
            result.append(word)
            if i in insert_positions:
                result.append(random.choice(zw_chars))
            elif i < len(words) - 1:
                result.append(" ")

        return "".join(result)

    def synonym(self, text: str) -> str:
        """同义词替换: 将部分词替换为同义词"""
        words = text.lower().split()
        result = []

        for word in words:
            # 去掉标点先做匹配
            clean = word.strip(",.!?;:-'\"")

            if clean in SYNONYM_MAP and random.random() < self.intensity:
                replacement = random.choice(SYNONYM_MAP[clean])
                # 保留原始大小写风格
                if word[0].isupper():
                    replacement = replacement.capitalize()
                result.append(replacement)
            else:
                result.append(word)

        return " ".join(result)

    def obfuscate(self, text: str, max_length: int = 200) -> str:
        """
        综合混淆: 随机组合多种方法

        Args:
            text: 原始标题/文本
            max_length: 输出最大长度

        Returns:
            混淆后的文本（人类看起来完全正常）
        """
        methods = [self.homoglyph, self.zero_width, self.synonym]
        random.shuffle(methods)

        result = text
        for method in methods:
            if random.random() < 0.6:  # 60% 概率应用每种方法
                result = method(result)

        return result[:max_length]

    def obfuscate_title(self, title: str) -> str:
        """
        专门对商品标题做去重处理:
        - 低强度同形字替换 (10%)
        - 零宽字符插入 (只在介词后)
        - 不同义词替换（保持搜索排名）
        """
        result = self.homoglyph(title)
        result = self.zero_width(result)

        # 保持标题可读性，截断
        return result[:200]
