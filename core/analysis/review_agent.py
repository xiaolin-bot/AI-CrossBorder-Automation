"""
AI 复盘 Agent — 基于历史数据和真实销售结果，输出下一轮选品策略

职责:
  - 分析 Winner/Loser 商品的特征对比
  - 识别什么品类/价格区间/供应商容易出爆款
  - 输出下一轮选品建议 (next_research_strategy)
  - **不自动修改核心评分权重** — 权重修改需人工审核

输入:
  - 历史商品 (won/lost)
  - 销售数据
  - 利润数据

输出:
  - next_research_strategy
  - 品类建议
  - 价格区间建议
  - 应停止测试的商品
"""

import json
import logging
from datetime import datetime
from typing import Optional

from openai import OpenAI

from core.config.settings import deepseek
from core.database.db import Database

logger = logging.getLogger(__name__)


# ============================================================
# 复盘结果模型
# ============================================================


class ReviewResult:
    """AI 复盘结果"""

    def __init__(
        self,
        top_categories: list[str] = None,
        best_price_range: str = "",
        winner_patterns: list[str] = None,
        loser_patterns: list[str] = None,
        stop_testing: list[str] = None,
        next_keywords: list[str] = None,
        strategy_summary: str = "",
    ):
        self.top_categories = top_categories or []
        self.best_price_range = best_price_range
        self.winner_patterns = winner_patterns or []
        self.loser_patterns = loser_patterns or []
        self.stop_testing = stop_testing or []
        self.next_keywords = next_keywords or []
        self.strategy_summary = strategy_summary

    def to_dict(self) -> dict:
        return {
            "top_categories": self.top_categories,
            "best_price_range": self.best_price_range,
            "winner_patterns": self.winner_patterns,
            "loser_patterns": self.loser_patterns,
            "stop_testing": self.stop_testing,
            "next_keywords": self.next_keywords,
            "strategy_summary": self.strategy_summary,
        }


# ============================================================
# 复盘 Agent
# ============================================================


class ReviewAgent:
    """
    AI 复盘 Agent

    定期分析历史商品表现，输出下一轮选品策略建议。
    LLM 仅提供分析建议，不自动修改评分权重。
    """

    def __init__(self, db: Optional[Database] = None, llm_client=None):
        self.db = db or Database()
        self.db.init()
        self.llm = llm_client
        if self.llm is None and deepseek.API_KEY:
            self.llm = OpenAI(
                base_url=deepseek.BASE_URL,
                api_key=deepseek.API_KEY,
            )

    # ---- 数据收集 ----

    def _gather_data(self) -> dict:
        """
        收集复盘所需数据：
          - Winner 商品列表（含特征）
          - Loser 商品列表（含特征）
          - 测试中商品
          - 品类分布
          - 价格区间分布
        """
        conn = self.db.connect()

        # Winner 商品
        winners = conn.execute(
            """SELECT sp.source_title, sp.score, sp.price_min, sp.price_max,
                      pp.profit_net_margin, pp.profit_roi, pp.notes
               FROM product_pool pp
               JOIN scanned_products sp ON pp.scanned_id = sp.id
               WHERE pp.pool_type='winner'
               ORDER BY pp.created_at DESC LIMIT 20"""
        ).fetchall()

        # Loser 商品
        losers = conn.execute(
            """SELECT sp.source_title, sp.score, sp.price_min, sp.price_max,
                      pp.profit_net_margin, pp.profit_roi, pp.notes
               FROM product_pool pp
               JOIN scanned_products sp ON pp.scanned_id = sp.id
               WHERE pp.pool_type='loser'
               ORDER BY pp.created_at DESC LIMIT 20"""
        ).fetchall()

        # 品类分布 (从 scanned_products 的 title 中提取关键词)
        cat_dist = conn.execute(
            """SELECT sp.source_title, sp.score, sp.lifecycle_stage,
                      COALESCE(SUM(sd.total_price), 0) as revenue
               FROM scanned_products sp
               LEFT JOIN sales_data sd ON sd.product_id = CAST(sp.id AS TEXT)
               WHERE sp.lifecycle_stage IN ('winner', 'loser', 'testing')
               GROUP BY sp.id
               ORDER BY revenue DESC LIMIT 30"""
        ).fetchall()

        return {
            "winners": [dict(r) for r in winners],
            "losers": [dict(r) for r in losers],
            "performance": [dict(r) for r in cat_dist],
            "pool_stats": self._get_pool_stats(),
        }

    def _get_pool_stats(self) -> dict:
        """获取池统计"""
        conn = self.db.connect()
        rows = conn.execute(
            "SELECT pool_type, COUNT(*) as cnt FROM product_pool GROUP BY pool_type"
        ).fetchall()
        return {r["pool_type"]: r["cnt"] for r in rows}

    # ---- LLM 分析 ----

    def analyze(self) -> ReviewResult:
        """
        执行复盘分析

        LLM 分析历史数据，输出策略建议。
        所有评分权重修改需保留人工审核，LLM 不能自动更改。
        """
        data = self._gather_data()
        winners_count = len(data["winners"])
        losers_count = len(data["losers"])

        logger.info(
            f"复盘分析: {winners_count} 个赢家, {losers_count} 个输家, "
            f"池统计: {data['pool_stats']}"
        )

        if not self.llm:
            # 无 LLM 时返回基于规则的简单分析
            return self._rule_based_analysis(data)

        # LLM 分析
        try:
            prompt = self._build_prompt(data)
            resp = self.llm.chat.completions.create(
                model=deepseek.MODEL,
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "你是一位跨境电商选品策略分析师。基于实际销售数据和商品表现，"
                            "分析什么类型的商品更容易成功。\n\n"
                            "输出格式 (JSON):\n"
                            "{\n"
                            '  "top_categories": ["表现最好的品类"],\n'
                            '  "best_price_range": "最佳价格区间",\n'
                            '  "winner_patterns": ["赢家共同特征"],\n'
                            '  "loser_patterns": ["输家共同特征"],\n'
                            '  "stop_testing": ["建议停止测试的商品"],\n'
                            '  "next_keywords": ["下一轮建议搜索的关键词"],\n'
                            '  "strategy_summary": "整体策略总结"\n'
                            "}\n\n"
                            "注意: 只提供分析建议，不要要求修改系统评分权重。"
                        ),
                    },
                    {"role": "user", "content": prompt},
                ],
                temperature=0.4,
                max_tokens=2000,
                response_format={"type": "json_object"},
            )

            result_text = resp.choices[0].message.content
            if result_text:
                result_dict = json.loads(result_text)
                return ReviewResult(
                    top_categories=result_dict.get("top_categories", []),
                    best_price_range=result_dict.get("best_price_range", ""),
                    winner_patterns=result_dict.get("winner_patterns", []),
                    loser_patterns=result_dict.get("loser_patterns", []),
                    stop_testing=result_dict.get("stop_testing", []),
                    next_keywords=result_dict.get("next_keywords", []),
                    strategy_summary=result_dict.get("strategy_summary", ""),
                )

        except Exception as e:
            logger.warning(f"LLM 复盘分析失败: {e}")

        return self._rule_based_analysis(data)

    def _build_prompt(self, data: dict) -> str:
        """构建 LLM prompt"""
        prompt_parts = ["## 当前商品表现数据\n"]

        if data["winners"]:
            prompt_parts.append("### 赢家商品:")
            for w in data["winners"]:
                prompt_parts.append(
                    f"- {w.get('source_title','?')[:50]} | "
                    f"评分:{w.get('score',0)} | "
                    f"利润率:{w.get('profit_net_margin',0):.1f}% | "
                    f"ROI:{w.get('profit_roi',0):.1f}%"
                )

        if data["losers"]:
            prompt_parts.append("\n### 输家商品:")
            for l in data["losers"]:
                prompt_parts.append(
                    f"- {l.get('source_title','?')[:50]} | "
                    f"评分:{l.get('score',0)} | "
                    f"备注:{l.get('notes','')[:60]}"
                )

        prompt_parts.append(f"\n池统计: {json.dumps(data['pool_stats'], ensure_ascii=False)}")
        prompt_parts.append("\n请分析以上数据并输出 JSON 格式的策略建议。")
        return "\n".join(prompt_parts)

    def _rule_based_analysis(self, data: dict) -> ReviewResult:
        """无 LLM 时的规则分析"""
        winners = data.get("winners", [])
        losers = data.get("losers", [])

        # 简单规则分析
        avg_winner_score = sum(w.get("score", 0) for w in winners) / max(len(winners), 1)
        avg_loser_score = sum(l.get("score", 0) for l in losers) / max(len(losers), 1)

        patterns = []
        if avg_winner_score > avg_loser_score:
            patterns.append(f"高分商品 (评分>{avg_winner_score:.0f}) 更可能成为赢家")

        if len(winners) > len(losers):
            patterns.append(f"当前选品策略有效，赢家率 {len(winners)/(len(winners)+len(losers))*100:.0f}%")
        else:
            patterns.append("选品策略需调整，输家比例偏高")

        return ReviewResult(
            winner_patterns=patterns or ["数据不足，建议继续采集"],
            next_keywords=[],
            strategy_summary=f"分析了 {len(winners)} 个赢家, {len(losers)} 个输家。平均赢家评分 {avg_winner_score:.0f}, 平均输家评分 {avg_loser_score:.0f}。",
        )

    # ---- 输出 ----

    def generate_report(self) -> str:
        """生成复盘报告文本"""
        result = self.analyze()
        data = self._gather_data()
        stats = data["pool_stats"]

        lines = [
            "=" * 50,
            "  AI 跨境电商复盘报告",
            f"  生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M')}",
            "=" * 50,
            "",
            f"📊 数据概览",
            f"  Winner: {stats.get('winner', 0)} | Loser: {stats.get('loser', 0)}",
            f"  Testing: {stats.get('testing', 0)} | Candidate: {stats.get('candidate', 0)}",
            "",
            f"🏆 赢家特征",
        ]
        for p in result.winner_patterns:
            lines.append(f"  ✅ {p}")

        lines.extend([
            "",
            f"❌ 输家特征",
        ])
        for p in result.loser_patterns:
            lines.append(f"  ⛔ {p}")

        if result.top_categories:
            lines.extend(["", "📈 推荐品类"])
            for c in result.top_categories[:5]:
                lines.append(f"  • {c}")

        if result.next_keywords:
            lines.extend(["", "🔍 下一轮搜索关键词"])
            for kw in result.next_keywords[:10]:
                lines.append(f"  • {kw}")

        if result.stop_testing:
            lines.extend(["", "⏹️ 建议停止测试"])
            for s in result.stop_testing[:5]:
                lines.append(f"  • {s}")

        lines.extend([
            "",
            f"📋 策略总结",
            f"  {result.strategy_summary}",
            "",
            "⚠️ 注意: 以上建议由 AI 生成，评分权重修改需人工审核。",
            "=" * 50,
        ])

        return "\n".join(lines)
