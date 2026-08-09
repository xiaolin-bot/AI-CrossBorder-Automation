# 跨境电商自动化系统 - 快速启动测试脚本
param(
    [string]$Keyword = "无线蓝牙耳机",
    [string]$Market = "US",
    [string]$Platform = "Amazon",
    [int]$MaxProducts = 2
)

$ProjectRoot = "D:\BaiduNetdiskDownload\crossborder"
$VenvPython = "$ProjectRoot\.venv\Scripts\python.exe"

Write-Host "==========================================" -ForegroundColor Cyan
Write-Host "  跨境电商自动化系统 - 快速测试启动" -ForegroundColor Cyan
Write-Host "==========================================" -ForegroundColor Cyan
Write-Host ""
Write-Host "参数:" -ForegroundColor Yellow
Write-Host "  关键词:     $Keyword"
Write-Host "  目标市场:   $Market"
Write-Host "  目标平台:   $Platform"
Write-Host "  最大商品数: $MaxProducts"
Write-Host ""

# 检查 .env 是否配置
$envFile = "$ProjectRoot\.env"
if (-not (Test-Path $envFile)) {
    Write-Host "[!] .env 文件不存在，请先创建!" -ForegroundColor Red
    Write-Host "    复制 .env.example 并填写 API Key" -ForegroundColor Red
    exit 1
}

Write-Host "[1/4] 环境检查通过" -ForegroundColor Green

# 检查虚拟环境
if (-not (Test-Path $VenvPython)) {
    Write-Host "[!] Python 虚拟环境未找到" -ForegroundColor Red
    exit 1
}

Write-Host "[2/4] 虚拟环境就绪" -ForegroundColor Green

# 创建测试脚本
$testScript = @"
import asyncio
import sys
sys.path.insert(0, r'$ProjectRoot')

from core.workflow.pipeline import CrossBorderPipeline

async def test():
    pipeline = CrossBorderPipeline()
    try:
        results = await pipeline.run_from_1688(
            keyword="$Keyword",
            target_market="$Market",
            platform="$Platform",
            max_products=$MaxProducts,
        )
        print(f"\n处理完成! 处理了 {len(results)} 个商品")
        for i, r in enumerate(results):
            print(f"\n--- 商品 {i+1} ---")
            print(f"标题: {r.listing.title_en}")
            print(f"售价: \${r.listing.target_price_usd}")
            print(f"测试建议: {r.market.verdict.value}")
        print(f"\n下一步: python scripts/publish_product.py list")
    finally:
        await pipeline.close()

asyncio.run(test())
"@

$testScriptPath = "$ProjectRoot\scripts\_test_run.py"
$testScript | Set-Content -Path $testScriptPath -Encoding UTF8

Write-Host "[3/4] 测试脚本就绪" -ForegroundColor Green
Write-Host "[4/4] 启动流水线..." -ForegroundColor Green
Write-Host ""
Write-Host "注意: 首次运行会打开浏览器，请确保已登录 1688" -ForegroundColor Magenta
Write-Host ""

# 运行测试
& $VenvPython $testScriptPath

# 清理
Remove-Item $testScriptPath -Force -ErrorAction SilentlyContinue
