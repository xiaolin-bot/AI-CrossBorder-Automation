# AI Cross-Border E-commerce Automation

**Source 1688 products → AI writes the English listing → you approve in a local dashboard → publish to your Shopify store.**

A working pipeline for cross-border sellers and factories that removes the manual work from
launching products on an overseas store.

---

## The problem it solves

Listing products on an overseas store is mostly busywork:

1. Find a product on 1688, copy the Chinese title and price
2. Rewrite the title, bullets and description in English
3. Work out a selling price that still leaves margin after shipping and fees
4. Upload the product and its images to Shopify by hand
5. Repeat for every product

Do that for a few hundred SKUs and it stops being a business and becomes data entry. Most
automation attempts fail in one of two ways: they publish garbage and you find out when a
customer complains, or they price products at a loss because nobody modelled the margin.

**This pipeline keeps a human in the loop at exactly the one place it matters — the approval
step — and automates everything around it.**

---

## How it works

```
1688 search ──► scanned_products (Chinese title + purchase price)
     │
     ▼
AI translate / score / price ──► pending_products (English listing + images)
     │
     ▼
Local dashboard review ──► you approve, adjust price, or reject
     │
     ▼
Shopify publish ──► images uploaded to CDN, product created, inventory set
```

### 1. Sourcing
Talks directly to the 1688 search API (`search1688api`) — no browser automation, no login
state to break. Supports batch queries across multiple keywords.

### 2. AI content generation
Calls an OpenAI-compatible endpoint to generate the English title, bullet points and
description. Temperature is kept low so translations stay faithful to the source rather than
getting "improved" into something that misrepresents the product.

### 3. Objective scoring
Products are scored on multiple factors — title characteristics, price band, image presence,
sales volume — so ranking is explainable and reproducible. This is deliberately not an LLM
"rate this 1-10" call, which produces noise you cannot debug.

### 4. Pricing that cannot lose money
`cost × exchange rate × target margin`, with pricing snapped to `.99` endings. The purchase
price is carried through from the scan step, so the margin shown in the dashboard is computed
from real numbers.

### 5. Local approval dashboard (`localhost:8088`)
Review every AI-generated listing before it goes live. Shows profit estimate, shipping
estimate and score side by side. Approve, edit the price, or delete — per product.

### 6. Shopify publish
Local images are uploaded to the Shopify CDN first (posting local paths directly returns
`422 Image URL is invalid`), then the product is created with variants, inventory, SEO fields
and tags.

### 7. Store setup
Theme assets API writes homepage structure, colours and custom CSS. Shipping rates and
compliance policies (Refund / Privacy / Terms) are written automatically — which matters
because payment providers review a store before releasing funds.

---

## Stack

Python 3.11+ · SQLite · HTTP API client · OpenAI-compatible LLM endpoint · Shopify Admin
API · local HTTP dashboard

## Scale

| | |
|---|---|
| Python modules | 83 |
| Lines of Python | ~10,100 |
| Test files | 20 |
| License | MIT |

---

## Running it

**Requirements:** Python 3.11+, a Shopify store with Admin API access, an LLM API key.

```bash
git clone https://github.com/xiaolin-bot/AI-CrossBorder-Automation.git
cd AI-CrossBorder-Automation

python -m venv .venv
.venv\Scripts\activate        # Windows
source .venv/bin/activate     # macOS / Linux
pip install -r requirements.txt

cp .env.example .env          # add your keys
```

```ini
# LLM endpoint (OpenAI-compatible)
AGNES_API_KEY=sk-xxx
AGNES_BASE_URL=https://api.agnes-ai.cn/v1
AGNES_MODEL=agnes-2.5-flash
AGNES_IMAGE_MODEL=agnes-image-2.1-flash

# Shopify
SHOPIFY_SHOP_NAME=your-store.myshopify.com
SHOPIFY_ACCESS_TOKEN=shpat_xxx
SHOPIFY_API_VERSION=2024-07

PUBLISH_CHANNEL=shopify
```

```bash
python server.py                      # dashboard at http://localhost:8088
python scripts/collect_pipeline.py    # run a full sourcing → AI pass
```

## Layout

```
├── server.py                 # local dashboard HTTP service (:8088)
├── core/
│   ├── acquisition/          #   sources/  — 1688 API + browser variant
│   │                         #   normalizer.py — field + price parsing
│   ├── analysis/             # margin calculation, product pools
│   ├── sync/                 #   shopify.py — PublishFlow, PendingQueue, client
│   ├── database/             # SQLite layer
│   └── config/               # .env handling
├── scripts/
│   ├── shopify_exchange_token.py  # token refresh
│   └── setup_shopify.py           # store init: pages, navigation, shipping, policies
├── data/                     # crossborder.db (auto-created), reports
└── tests/
```

### Tables

- **`scanned_products`** — raw scan output; Chinese title and purchase price. The purchase
  price here is what every margin calculation is based on.
- **`pending_products`** — AI-processed listings awaiting review. This is what the dashboard
  renders.
- **`product_pool`** — winners/losers for sourcing decisions.

> `pending_products.source_title` must match `scanned_products.source_title` exactly — the
> dashboard joins on it to compute margin.

## Operational notes

| Symptom | Cause / fix |
|---|---|
| Dashboard publish returns 401 | Access token expired → run `scripts/shopify_exchange_token.py`, restart the dashboard |
| Publish returns 422 "Image URL is invalid" | Images must be uploaded to the Shopify CDN first (handled automatically) |
| 1688 search returns nothing | The upstream endpoint rate-limits; retry or vary keywords |

---

## License

MIT — free to use, modify and ship commercially.