"""单元测试: 爆款评分 (不依赖 LLM)"""
import sys
sys.path.insert(0, r'D:\BaiduNetdiskDownload\crossborder')

from core.analysis.models import ProductScoreReport, DimensionScore


class TestProductScoreReport:
    def test_create_valid_report(self):
        """ProductScoreReport 可正常创建"""
        report = ProductScoreReport(
            product_name="测试商品",
            market_demand=DimensionScore(score=80, reason="需求高"),
            competition=DimensionScore(score=50, reason="竞争中等"),
            profit_margin=DimensionScore(score=70, reason="利润不错"),
            overseas_fit=DimensionScore(score=60, reason="适配性一般"),
            visual_appeal=DimensionScore(score=75, reason="视觉好"),
            total_score=67,
            advantages=["需求大", "利润高"],
            risks=["竞争激烈"],
            verdict="值得测试",
            verdict_reason="综合评分中等偏上",
        )
        assert report.total_score == 67
        assert len(report.advantages) == 2
        assert report.verdict == "值得测试"

    def test_score_range_validation(self):
        """评分在 0-100 范围内"""
        score = DimensionScore(score=50, reason="测试")
        assert 0 <= score.score <= 100

    def test_dimension_in_report(self):
        report = ProductScoreReport(
            product_name="测试",
            market_demand=DimensionScore(score=90, reason="高需求"),
            competition=DimensionScore(score=30, reason="低竞争"),
            profit_margin=DimensionScore(score=50, reason="中等"),
            overseas_fit=DimensionScore(score=70, reason="好"),
            visual_appeal=DimensionScore(score=60, reason="一般"),
            total_score=60,
            advantages=[],
            risks=[],
            verdict="测试",
            verdict_reason="测试",
        )
        assert report.market_demand.score == 90
        assert report.competition.score == 30
        assert report.profit_margin.score == 50
