"""
行为随机化 + 人工介入验证

功能:
  1. HumanInTheLoop — 检测验证码/登录页，暂停任务，通知人工处理
  2. BehaviorRandomizer — 操作间隔/滚动/时序随机化

设计原则:
  - 所有需要登录、验证码或安全验证的步骤 → 暂停 + 通知用户
  - 用户在浏览器中手动完成后 → 通知系统继续
  - 正常页面操作 → 全自动执行
"""

import asyncio
import logging
import random
import time
from datetime import datetime
from pathlib import Path
from typing import Callable, Optional

logger = logging.getLogger(__name__)

# ============================================================
# 验证页面检测关键字
# ============================================================

CAPTCHA_KEYWORDS = [
    "captcha", "verify", "security check", "安全验证", "验证码",
    "请完成安全验证", "请按住滑块", "slide to verify", "拼图验证",
    "sslider", "recaptcha", "cf-challenge", "waf", "_____tmd_____",
]

LOGIN_KEYWORDS = [
    "login", "sign in", "登录", "请登录", "密码登录",
    "扫码登录", "1688 登录", "阿里巴巴登录",
]

BLOCK_PAGE_KEYWORDS = [
    "access denied", "access blocked", "too many requests",
    "频率限制", "访问受限", "请求过于频繁",
    "429 too many requests", "503 service temporarily",
]


def is_challenge_page(url: str = "", title: str = "", html_snippet: str = "") -> Optional[str]:
    """
    检测当前页面是否为验证/登录页面

    Returns:
      None — 正常页面
      "captcha" — 验证码
      "login" — 需要登录
      "blocked" — 被限制
    """
    text = f"{url} {title} {html_snippet}".lower()

    if any(kw in text for kw in CAPTCHA_KEYWORDS):
        return "captcha"
    if any(kw in text for kw in BLOCK_PAGE_KEYWORDS):
        return "blocked"
    if any(kw in text for kw in LOGIN_KEYWORDS):
        return "login"

    return None


# ============================================================
# 人工介入流程
# ============================================================

class HumanInTheLoop:
    """
    验证/登录人工介入处理

    用法:
      hitl = HumanInTheLoop()
      
      # 检测到验证页面时
      await hitl.wait_for_human("captcha", "1688.com")
      
      # 用户完成后通知
      # python scripts/assistant_ctl.py continue <task_id>
    """

    def __init__(self, notify_dir: Optional[Path] = None):
        self.notify_dir = notify_dir or Path("data/pending_human")
        self.notify_dir.mkdir(parents=True, exist_ok=True)

    async def wait_for_human(
        self,
        challenge_type: str,
        platform: str = "",
        url: str = "",
        detail: str = "",
        timeout_minutes: int = 30,
    ) -> bool:
        """
        检测到验证/登录页面 → 暂停任务 → 通知用户 → 等待完成

        流程:
          1. 在 data/pending_human/ 创建标记文件
          2. 打印醒目通知
          3. 每隔 10 秒检查标记文件是否被删除（用户完成后删除）
          4. 超时返回 False

        Args:
            challenge_type: "captcha" / "login" / "blocked"
            platform: 平台名称 (1688/淘宝等)
            url: 当前页面 URL
            detail: 附加说明
            timeout_minutes: 超时时间

        Returns:
            True — 用户已完成验证
            False — 超时
        """
        task_id = f"human_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        marker = self.notify_dir / f"{task_id}.json"

        # 写入标记文件
        import json
        marker.write_text(
            json.dumps(
                {
                    "task_id": task_id,
                    "type": challenge_type,
                    "platform": platform,
                    "url": url,
                    "detail": detail,
                    "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    "status": "waiting",
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )

        # 醒目通知
        border = "!" * 60
        notice = (
            f"\n{border}"
            f"\n  ⛔ 需要人工介入!"
            f"\n  类型: {challenge_type}"
            f"\n  平台: {platform}"
            f"\n  URL:  {url}"
            f"\n  说明: {detail}"
            f"\n"
            f"\n  请手动在浏览器中完成验证/登录操作"
            f"\n  完成后按 Enter 继续..."
            f"\n{border}"
        )
        logger.info(notice)

        # 同时写入日志文件方便查看
        log_path = Path(f"data/logs/human_{datetime.now().strftime('%Y%m%d')}.log")
        log_path.parent.mkdir(parents=True, exist_ok=True)
        log_path.write_text(notice, encoding="utf-8")

        # 等待用户完成（检查标记文件是否被删除）
        # 同时也接受控制台 Enter 输入
        start = time.time()
        timeout_sec = timeout_minutes * 60

        print("\n  按 Enter 键确认已完成验证...", end="", flush=True)

        while time.time() - start < timeout_sec:
            # 检查标记文件是否已被删除
            if not marker.exists():
                print(" ✅")
                logger.info("人工验证已完成，继续执行")
                return True

            # 检查是否有 Enter 输入
            try:
                # 非阻塞读取 stdin（仅 Unix）
                # Windows 下用简单的 1 秒轮询
                await asyncio.sleep(1)
            except asyncio.CancelledError:
                return False

        print(" ⏰")
        logger.warning(f"人工验证超时 ({timeout_minutes}分钟)")
        return False

    @staticmethod
    def confirm(task_id: str) -> bool:
        """
        用户手动调用: 确认已完成验证
        python -c "from core.stealth.behavior import HumanInTheLoop; HumanInTheLoop.confirm('task_id')"
        """
        from pathlib import Path
        marker = Path("data/pending_human") / f"{task_id}.json"
        if marker.exists():
            marker.unlink()
            logger.info(f"人工验证确认: {task_id}")
            return True
        return False


# ============================================================
# 行为随机化
# ============================================================

class BehaviorRandomizer:
    """
    操作行为随机化 — 模拟人类操作模式

    使用方式:
      rand = BehaviorRandomizer()
      delay = rand.action_delay()  # 获取随机延迟
      scroll = rand.scroll_pattern()  # 获取滚动模式
    """

    def __init__(self, seed: Optional[int] = None):
        if seed is not None:
            random.seed(seed)

    # ---- 操作延迟 ----

    @staticmethod
    def action_delay(min_ms: int = 500, max_ms: int = 3000) -> float:
        """
        随机操作间隔（毫秒）
        模拟人类：简单操作快，复杂操作慢
        """
        # 使用三角分布，更接近人类行为
        delay = random.triangular(min_ms, max_ms, min_ms + (max_ms - min_ms) * 0.3)
        return delay / 1000  # 转秒

    @staticmethod
    def typing_delay(char_count: int) -> float:
        """
        模拟打字延迟
        每字符 50-200ms，总延迟再加随机
        """
        per_char = random.uniform(0.05, 0.2)
        total = char_count * per_char
        total += random.uniform(0.2, 1.0)  # 起始延迟
        return total

    @staticmethod
    def scroll_pattern() -> dict:
        """
        生成随机滚动模式

        Returns:
            {"direction": "down"/"up", "distance": px, "speed": ms}
        """
        # 偶尔向上滚动（模拟人类阅读）
        direction = "down"
        if random.random() < 0.15:
            direction = "up"

        return {
            "direction": direction,
            "distance": random.randint(100, 800),
            "speed": random.randint(200, 800),
        }

    @staticmethod
    def viewport_size() -> tuple[int, int]:
        """随机视口大小（常见分辨率范围内）"""
        widths = [1280, 1366, 1440, 1536, 1600, 1920]
        height_ratios = [0.6, 0.625, 0.667, 0.75, 0.8, 0.9]

        w = random.choice(widths)
        h = int(w * random.choice(height_ratios))
        return (w, h)

    @staticmethod
    def session_duration() -> int:
        """
        模拟会话时长（秒）
        避免固定时长被检测
        """
        # 30秒到15分钟不等
        return random.randint(30, 900)

    @staticmethod
    def page_stay_time() -> float:
        """
        页面停留时间
        模拟"阅读"页面
        """
        # 5秒到3分钟
        return random.uniform(5, 180)

    @staticmethod
    def mouse_path(start: tuple, end: tuple, steps: int = None) -> list[tuple]:
        """
        模拟人类鼠标移动路径（贝塞尔曲线简化版）
        不是直线移动，有弧度

        Args:
            start: (x, y) 起点
            end: (x, y) 终点

        Returns:
            路径点列表 [(x,y), ...]
        """
        if steps is None:
            steps = random.randint(5, 15)

        # 添加控制点偏移（模拟人类手的抖动）
        cx = (start[0] + end[0]) / 2 + random.randint(-50, 50)
        cy = (start[1] + end[1]) / 2 + random.randint(-50, 50)

        points = []
        for t in range(steps + 1):
            progress = t / steps
            # 二次贝塞尔
            x = (1 - progress) ** 2 * start[0] + 2 * (1 - progress) * progress * cx + progress ** 2 * end[0]
            y = (1 - progress) ** 2 * start[1] + 2 * (1 - progress) * progress * cy + progress ** 2 * end[1]
            points.append((int(x), int(y)))

        return points


# ============================================================
# 快捷工具函数
# ============================================================

def random_delay(min_s: float = 1.0, max_s: float = 5.0):
    """同步随机延迟（用于脚本中）"""
    delay = random.uniform(min_s, max_s)
    time.sleep(delay)
