"""
任务调度器 - 定时执行每日任务

支持:
  - 固定时间执行 (每天 6:00)
  - 手动触发
  - 基于 schedule 库 (轻量，无外部依赖)

如果 schedule 未安装，使用简单的 time 循环实现
"""

import logging
import time
import json
from datetime import datetime
from pathlib import Path
from typing import Optional

from core.tasks.daily_runner import DailyTaskRunner, load_categories

logger = logging.getLogger(__name__)

CONFIG_PATH = Path("config/categories.json")


class TaskScheduler:
    """
    任务调度器

    用法:
      scheduler = TaskScheduler()
      scheduler.start()        # 后台循环，每天 6:00 执行
      scheduler.run_now()      # 立即执行一次
    """

    def __init__(self):
        self.runner = DailyTaskRunner()
        self._running = False

    # ---- 立即执行 ----

    def run_now(self, categories: list[dict] = None):
        """立即执行一次每日任务"""
        logger.info("🔄 手动触发每日任务")
        self.runner.run_all(categories)
        logger.info("✅ 每日任务完成")

    # ---- 定时执行 ----

    def start(self):
        """启动调度器 (每分钟检查一次)"""
        schedule_time = self._get_schedule_time()
        logger.info(f"调度器启动, 每日执行时间: {schedule_time}")
        self._running = True

        last_run_date = ""

        while self._running:
            now = datetime.now()
            today = now.strftime("%Y-%m-%d")
            current_time = now.strftime("%H:%M")

            if current_time == schedule_time and last_run_date != today:
                logger.info(f"⏰ 到达预定时间 {schedule_time}, 开始执行每日任务")
                try:
                    self.runner.run_all()
                except Exception as e:
                    logger.error(f"每日任务执行失败: {e}", exc_info=True)
                last_run_date = today

            time.sleep(30)  # 每 30 秒检查一次

    def stop(self):
        """停止调度器"""
        self._running = False
        logger.info("调度器已停止")

    @staticmethod
    def _get_schedule_time() -> str:
        """从配置读取调度时间"""
        try:
            if CONFIG_PATH.exists():
                config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
                return config.get("settings", {}).get("schedule_time", "06:00")
        except Exception:
            pass
        return "06:00"
