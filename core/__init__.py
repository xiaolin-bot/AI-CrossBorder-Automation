"""
AI 跨境电商自动化系统 - Core 整合层

/core 是整个系统的中枢，负责:
  - Agent 调度 (browser-use, crewAI)
  - 数据流转 (采集 → 分析 → 增强 → 同步)
  - API 接口 (对内调度 / 对外输出)

架构: pipeline.py 定义完整流程，各模块独立可替换
"""

__version__ = "0.1.0"
