"""
商品生命周期池管理

商品状态流转:
  DISCOVERED → ANALYZED → CANDIDATE → TESTING → WINNER / LOSER

池类型:
  - candidate: 候选池 (AI 评分通过, 等待人工决定是否测试)
  - testing: 测试池 (已经在 Shopify 上发布测试)
  - winner: 赢家池 (验证为爆款)
  - loser: 输家池 (验证为失败)

Winner 判定必须基于真实销售数据，而非 AI 预测。
"""

import logging
from datetime import datetime
from typing import Optional

from core.database.db import Database

logger = logging.getLogger(__name__)


# 商品生命周期阶段
STAGE_DISCOVERED = "discovered"
STAGE_ANALYZED = "analyzed"
STAGE_CANDIDATE = "candidate"
STAGE_TESTING = "testing"
STAGE_WINNER = "winner"
STAGE_LOSER = "loser"

# 池类型
POOL_CANDIDATE = "candidate"
POOL_TESTING = "testing"
POOL_WINNER = "winner"
POOL_LOSER = "loser"


class PoolManager:
    """
    商品池管理器

    管理商品从发现到赢家/输家的完整生命周期。
    所有判定基于真实数据（销售数据、利润数据）。
    """

    def __init__(self, db: Optional[Database] = None):
        self.db = db or Database()
        self.db.init()

    def add_to_pool(
        self,
        scanned_id: int,
        pool_type: str = POOL_CANDIDATE,
        title: str = "",
        score: int = 0,
        verdict: str = "",
        source_url: str = "",
        source_platform: str = "",
    ) -> int:
        """
        添加商品到池

        Args:
            scanned_id: scanned_products ID
            pool_type: 池类型
            title: 商品标题
            score: AI 评分
            verdict: 评分结论
            source_url: 来源 URL
            source_platform: 来源平台

        Returns:
            记录 ID
        """
        conn = self.db.connect()
        # 检查是否已存在
        existing = conn.execute(
            "SELECT id, pool_type FROM product_pool WHERE scanned_id=?",
            (scanned_id,),
        ).fetchone()
        if existing:
            logger.info(f"商品已在 {existing['pool_type']} 池中 (scanned_id={scanned_id})")
            if existing["pool_type"] != pool_type:
                conn.execute(
                    "UPDATE product_pool SET pool_type=?, stage=? WHERE id=?",
                    (pool_type, pool_type, existing["id"]),
                )
                conn.commit()
                logger.info(f"  池类型已更新: {existing['pool_type']} → {pool_type}")
            return existing["id"]

        cur = conn.execute(
            """INSERT INTO product_pool
               (scanned_id, pool_type, stage, title, score, verdict, source_url, source_platform)
               VALUES (?,?,?,?,?,?,?,?)""",
            (scanned_id, pool_type, STAGE_DISCOVERED, title, score, verdict, source_url, source_platform),
        )
        conn.commit()
        logger.info(f"商品已加入 {pool_type} 池 (scanned_id={scanned_id})")
        return cur.lastrowid

    def promote(
        self,
        scanned_id: int,
        new_stage: str,
        profit_net_margin: float = 0.0,
        profit_roi: float = 0.0,
        notes: str = "",
    ) -> bool:
        """
        推进商品到下一个生命周期阶段

        Args:
            scanned_id: scanned_products ID
            new_stage: 目标阶段
            profit_net_margin: 净利润率
            profit_roi: ROI
            notes: 备注
        """
        conn = self.db.connect()
        pool_type_map = {
            STAGE_ANALYZED: POOL_CANDIDATE,
            STAGE_CANDIDATE: POOL_CANDIDATE,
            STAGE_TESTING: POOL_TESTING,
            STAGE_WINNER: POOL_WINNER,
            STAGE_LOSER: POOL_LOSER,
        }
        pool_type = pool_type_map.get(new_stage, POOL_CANDIDATE)
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        conn.execute(
            """UPDATE product_pool
               SET stage=?, pool_type=?, profit_net_margin=?, profit_roi=?, notes=?, promoted_at=?
               WHERE scanned_id=?""",
            (new_stage, pool_type, profit_net_margin, profit_roi, notes, now, scanned_id),
        )
        conn.commit()

        # 同步更新 scanned_products 的 lifecycle_stage
        conn.execute(
            "UPDATE scanned_products SET lifecycle_stage=? WHERE id=?",
            (new_stage, scanned_id),
        )
        conn.commit()

        logger.info(f"商品 (scanned_id={scanned_id}) → {new_stage}")
        return True

    # ---- 赢家判定 ----

    def evaluate_winner(
        self,
        scanned_id: int,
        total_units: int,
        total_revenue: float,
        net_profit: float,
        net_margin: float,
        roi: float,
        ad_spend: float = 0.0,
    ) -> tuple[bool, str]:
        """
        基于真实销售数据判定是否为赢家

        判定标准:
          - 至少卖出 10 件
          - 净利率 > 15%
          - ROI > 50%
          - 总收入 > 成本

        Args:
            scanned_id: 商品 ID
            total_units: 总销量
            total_revenue: 总收入
            net_profit: 净利润
            net_margin: 净利率
            ad_spend: 广告花费

        Returns:
            (is_winner, reason)
        """
        reasons = []

        if total_units < 10:
            reasons.append(f"销量不足: {total_units}/10")
        if net_margin < 15:
            reasons.append(f"净利率不足: {net_margin:.1f}%/15%")
        if roi < 50:
            reasons.append(f"ROI 不足: {roi:.1f}%/50%")
        if total_revenue <= 0:
            reasons.append("无收入")

        if not reasons:
            # 判定为赢家
            self.promote(
                scanned_id,
                STAGE_WINNER,
                profit_net_margin=net_margin,
                profit_roi=roi,
                notes=f"自动判定: 销量{total_units}件, 收入${total_revenue:.0f}, 利润率{net_margin:.1f}%",
            )
            # 更新 winner_score
            conn = self.db.connect()
            conn.execute(
                "UPDATE scanned_products SET winner_score=? WHERE id=?",
                (min(100, int(net_margin * 2 + roi * 0.3)), scanned_id),
            )
            conn.commit()
            return (True, f"赢家! 销量{total_units}, 利润率{net_margin:.1f}%")

        # 判定为输家
        loser_reason = "; ".join(reasons)
        self.promote(
            scanned_id,
            STAGE_LOSER,
            profit_net_margin=net_margin,
            profit_roi=roi,
            notes=f"未达标: {loser_reason}",
        )
        return (False, loser_reason)

    # ---- 查询 ----

    def get_pool(self, pool_type: str) -> list:
        """获取指定池的商品列表"""
        conn = self.db.connect()
        return conn.execute(
            """SELECT pp.*, sp.source_title, sp.source_url
               FROM product_pool pp
               LEFT JOIN scanned_products sp ON pp.scanned_id = sp.id
               WHERE pp.pool_type=?
               ORDER BY pp.created_at DESC""",
            (pool_type,),
        ).fetchall()

    def get_winners(self) -> list:
        """获取所有赢家商品"""
        return self.get_pool(POOL_WINNER)

    def get_losers(self) -> list:
        """获取所有输家商品"""
        return self.get_pool(POOL_LOSER)

    def get_testing(self) -> list:
        """获取所有测试中的商品"""
        return self.get_pool(POOL_TESTING)

    def get_stats(self) -> dict:
        """获取池统计"""
        conn = self.db.connect()
        rows = conn.execute(
            """SELECT pool_type, COUNT(*) as cnt FROM product_pool GROUP BY pool_type"""
        ).fetchall()
        stats = {r["pool_type"]: r["cnt"] for r in rows}
        return {
            "candidate": stats.get(POOL_CANDIDATE, 0),
            "testing": stats.get(POOL_TESTING, 0),
            "winner": stats.get(POOL_WINNER, 0),
            "loser": stats.get(POOL_LOSER, 0),
        }
