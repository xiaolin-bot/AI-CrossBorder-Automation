# n8n 启动脚本
# 需要先安装 Docker Desktop (https://www.docker.com/products/docker-desktop/)

Write-Host "=== n8n 工作流引擎启动 ===" -ForegroundColor Green
Write-Host ""
Write-Host "方式 1: Docker (推荐)" -ForegroundColor Yellow
Write-Host "  在项目根目录执行:"
Write-Host "  docker compose up -d"
Write-Host "  然后访问: http://localhost:5678"
Write-Host ""
Write-Host "方式 2: npx 直接运行" -ForegroundColor Yellow
Write-Host "  npx n8n start"
Write-Host ""
Write-Host "方式 3: npm (本地安装)" -ForegroundColor Yellow
Write-Host "  cd n8n && npx n8n start"
Write-Host ""

# 检测 Docker
if (Get-Command docker -ErrorAction SilentlyContinue) {
    Write-Host "Docker 已安装，尝试启动..." -ForegroundColor Green
    docker compose -f ..\docker-compose.yml up -d
    Write-Host "访问 http://localhost:5678 打开 n8n 编辑器" -ForegroundColor Cyan
}
else {
    Write-Host "Docker 未安装" -ForegroundColor Red
    Write-Host "请先安装 Docker Desktop: https://www.docker.com/products/docker-desktop/" -ForegroundColor Red
}
