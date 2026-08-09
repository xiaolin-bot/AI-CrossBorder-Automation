"""验证安装完整性"""
import sys
sys.path.insert(0, r'C:\Users\林耀国\Desktop\跨境电商自动化工作流')

checks = {}

# 核心模块
try:
    from core.config.settings import deepseek
    checks['core.config'] = f'OK (model={deepseek.MODEL})'
except Exception as e:
    checks['core.config'] = f'FAIL: {e}'

try:
    from core.analysis.models import ProductAnalysis, MarketResearch, ProductListing
    checks['core.analysis.models'] = 'OK'
except Exception as e:
    checks['core.analysis.models'] = f'FAIL: {e}'

try:
    from core.analysis.crew import ECommerceCrew
    checks['core.analysis.crew'] = 'OK'
except Exception as e:
    checks['core.analysis.crew'] = f'FAIL: {e}'

try:
    from core.acquisition.browser_agent import ProductBrowserAgent
    checks['core.acquisition.browser_agent'] = 'OK'
except Exception as e:
    checks['core.acquisition.browser_agent'] = f'FAIL: {e}'

try:
    from core.enrichment.translator import Translator
    checks['core.enrichment.translator'] = 'OK'
except Exception as e:
    checks['core.enrichment.translator'] = f'FAIL: {e}'

try:
    from core.enrichment.image_processor import ImageProcessor
    checks['core.enrichment.image_processor'] = 'OK'
except Exception as e:
    checks['core.enrichment.image_processor'] = f'FAIL: {e}'

try:
    from core.sync.shopify import ShopifyClient
    checks['core.sync.shopify'] = 'OK'
except Exception as e:
    checks['core.sync.shopify'] = f'FAIL: {e}'

try:
    from core.workflow.pipeline import CrossBorderPipeline
    checks['core.workflow.pipeline'] = 'OK'
except Exception as e:
    checks['core.workflow.pipeline'] = f'FAIL: {e}'

# 三方包
try:
    from browser_use import Agent, Browser
    checks['browser-use'] = 'OK'
except Exception as e:
    checks['browser-use'] = f'FAIL: {e}'

try:
    import crewai
    checks['crewai'] = f'OK (v{crewai.__version__})'
except Exception as e:
    checks['crewai'] = f'FAIL: {e}'

try:
    import crawlee
    checks['crawlee'] = f'OK (v{crawlee.__version__})'
except Exception as e:
    checks['crawlee'] = f'FAIL: {e}'

try:
    from PIL import Image
    checks['Pillow'] = 'OK'
except Exception as e:
    checks['Pillow'] = f'FAIL: {e}'

try:
    import openai
    checks['openai'] = 'OK'
except Exception as e:
    checks['openai'] = f'FAIL: {e}'

try:
    import argostranslate
    checks['argostranslate'] = 'OK'
except Exception as e:
    checks['argostranslate'] = f'FAIL: {e}'

try:
    from search1688api import Sync1688Session
    checks['search1688api'] = 'OK'
except Exception as e:
    checks['search1688api'] = f'FAIL: {e}'

try:
    import httpx
    checks['httpx'] = 'OK'
except Exception as e:
    checks['httpx'] = f'FAIL: {e}'

# 输出
print('=' * 50)
print('  跨境电商自动化系统 - 安装验证报告')
print('=' * 50)
all_ok = True
for name, status in sorted(checks.items()):
    ok = status.startswith('OK')
    symbol = '+' if ok else 'X'
    print(f'  [{symbol}] {name}: {status}')
    if not ok:
        all_ok = False

print('-' * 50)
print(f'  总体: {"全部通过!" if all_ok else "存在问题，请检查上方 X 标记项"}')
print('=' * 50)
