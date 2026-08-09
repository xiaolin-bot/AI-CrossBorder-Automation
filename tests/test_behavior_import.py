"""
P0.1: 验证 behavior.py 可正常导入

确认 core.stealth.behavior 中 HumanInTheLoop、BehaviorRandomizer、is_challenge_page
不存在自引用 ImportError。
"""

import sys
sys.path.insert(0, r'D:\BaiduNetdiskDownload\crossborder')


def test_behavior_imports():
    """behavior.py 核心符号可正常导入"""
    from core.stealth.behavior import HumanInTheLoop, BehaviorRandomizer, is_challenge_page
    assert HumanInTheLoop is not None
    assert BehaviorRandomizer is not None
    assert is_challenge_page is not None


def test_is_challenge_page():
    """验证码/登录检测函数正常"""
    from core.stealth.behavior import is_challenge_page

    # 正常页面
    assert is_challenge_page(url="https://1688.com", title="商品列表") is None

    # 验证码页面
    assert is_challenge_page(url="", title="安全验证") == "captcha"
    assert is_challenge_page(url="", title="captcha") == "captcha"

    # 登录页面
    assert is_challenge_page(url="", title="login") == "login"
    assert is_challenge_page(url="", title="请登录") == "login"

    # 被限制
    assert is_challenge_page(url="", title="access denied") == "blocked"
    assert is_challenge_page(url="", title="too many requests") == "blocked"


def test_behavior_randomizer():
    """行为随机化函数正常"""
    from core.stealth.behavior import BehaviorRandomizer

    rand = BehaviorRandomizer()

    # 操作延迟
    delay = rand.action_delay(100, 500)
    assert 0.1 <= delay <= 0.5

    # 视口大小
    w, h = rand.viewport_size()
    assert 1280 <= w <= 1920
    assert h > 0

    # 鼠标路径
    path = rand.mouse_path((0, 0), (100, 100))
    assert len(path) >= 5
    assert path[0] == (0, 0)
    assert path[-1] == (100, 100)


def test_browser_agent_import():
    """browser_agent 可正常导入（不依赖浏览器启动）"""
    from core.acquisition.browser_agent import ProductBrowserAgent
    # 只验证类存在，不实例化（实例化需要浏览器）
    assert ProductBrowserAgent is not None
