# AI 跨境电商自动化工作流

> 从 1688 选品 → AI 翻译/定价 → 本地仪表盘审核 → Shopify 独立站发布，全流程自动化。

一个面向跨境电商卖家/工厂的一站式工具链：**采集 1688 商品 → AI 生成英文 Listing → 本地仪表盘人工审核 → 一键发布 Shopify**，并附带独立的 Shopify 店铺自动化配置能力（主题、页面、导航、政策、运费）。

---

## ✨ 核心能力

| 模块 | 说明 |
|------|------|
| 🔍 **1688 采集** | 基于 `search1688api` 直连搜索接口，无需浏览器/登录，支持多关键词批量抓取 |
| 🤖 **AI 内容生成** | 调用 Agnes AI（OpenAI 兼容接口）生成英文标题、卖点、描述，低温度保证翻译准确 |
| 📊 **本地仪表盘** | `http://localhost:8088` 可视化审核：评分、利润计算、运费预估、一键发布/删除 |
| 🧮 **自动定价** | 成本 × 汇率 × 利润率 → 保留 0.99 尾数，全链路不亏钱 |
| ⭐ **客观评分** | 基于标题特征/价格区间/图片/销量多重因子计算（非 AI 随便打分） |
| 🛍️ **Shopify 发布** | 本地图片自动上传 CDN 后随商品发布，含变体、库存、SEO、标签 |
| 🎨 **店铺搭建** | 主题资产 API 直接改首页结构/配色/自定义 CSS，实现品牌化页面 |
| 🌍 **跨境合规** | 政策（Refund/Privacy/Terms）自动写入，护航收款渠道审核 |

---

## 🚀 快速开始

### 环境要求

- Python 3.11+
- 一个 Shopify 店铺（含 Admin API 权限）
- Agnes AI API Key（[platform.agnes-ai.cn](https://platform.agnes-ai.cn)）

### 安装

```bash
# 1. 克隆
git clone https://github.com/xiaolin-bot/crossborder-automation.git && cd crossborder-automation

# 2. 创建虚拟环境并安装依赖
python -m venv .venv
.venv\Scripts\activate        # Windows
source .venv/bin/activate     # macOS/Linux
pip install -r requirements.txt

# 3. 配置环境变量
cp .env.example .env          # 填入你的 key
```

### 配置 `.env`

```ini
# AI 服务 (Agnes AI)
AGNES_API_KEY=sk-xxx
AGNES_BASE_URL=https://api.agnes-ai.cn/v1
AGNES_MODEL=agnes-2.5-flash
AGNES_IMAGE_MODEL=agnes-image-2.1-flash

# Shopify
SHOPIFY_SHOP_NAME=your-store.myshopify.com
SHOPIFY_ACCESS_TOKEN=shpat_xxx
SHOPIFY_API_VERSION=2024-07

# 发布渠道
PUBLISH_CHANNEL=shopify
```

### 启动仪表盘

```bash
python server.py
# 浏览器打开 http://localhost:8088
```

### 跑一遍完整采集

```bash
python scripts/collect_pipeline.py
```

---

## 📁 项目结构

```
├── server.py                 # 本地仪表盘 HTTP 服务 (:8088)
├── core/
│   ├── acquisition/          # 采集层
│   │   ├── sources/          #   ├─ source_1688.py  (search1688api 直连)
│   │   │                     #   └─ source_1688cli.py (1688-cli 浏览器版)
│   │   └── normalizer.py     #   数据标准化/价格解析
│   ├── analysis/             # 分析层 (利润计算、池管理)
│   ├── sync/                 # 发布层
│   │   └── shopify.py        #   PublishFlow / PendingQueue / ShopifyClient
│   ├── database/             # SQLite 数据层
│   └── config/               # .env 配置管理
├── scripts/
│   ├── shipify_exchange_token.py  # Shopify token 刷新
│   ├── setup_shopify.py           # 全店初始化 (页面/导航/运费/政策)
│   └── ...                        # 其他工具脚本
├── data/
│   ├── crossborder.db        # SQLite 主库 (自动生成)
│   └── reports/              # 仪表盘 HTML、调研报告
├── docs/                     # 文档
└── tests/                    # 测试
```

---

## 🔄 核心工作流

```
1688 搜索 ──► scanned_products (中文+价格)
     │
     ▼
AI 翻译/评分/定价 ──► pending_products (英文Listing + 图片)
     │
     ▼
本地仪表盘审核 ──► 人工确认 (利润预览/改价/删品)
     │
     ▼
Shopify 发布 ──► 图片自动上传CDN + 商品创建 + 库存
```

### 关键表结构

- **scanned_products** — 采集原始数据（中文标题、采购价、来源链接），是利润计算的采购价依据
- **pending_products** — AI 处理后的待审商品（英文标题、卖点、售价、评分），仪表盘展示这张表
- **product_pool** — 赢家/输家池，供选品决策

> ⚠️ `pending_products.source_title` 与 `scanned_products.source_title` 必须严格一致（仪表盘按此关联算利润）。

---

## 🐛 常见问题

| 问题 | 解决 |
|------|------|
| 仪表盘发布 401 | Token 过期 → 运行 `scripts/shopify_exchange_token.py` 换新 token 并重启仪表盘 |
| 发布 422 "Image URL is invalid" | 商品图必须先用 API 上传至 Shopify CDN（已内置自动处理） |
| 1688 搜索无结果 | 接口有风控，多试几次或更换关键词 |

---

## 📄 License

MIT License — 自由使用、修改、商用。

## 🙌 贡献

欢迎提 Issue / PR。有任何跨境自动化需求或合作，也可以直接联系作者。