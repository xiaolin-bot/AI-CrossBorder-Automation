"""恢复原风格: 还原配色 + 还原 premium CSS"""
import os,httpx,json
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dotenv import load_dotenv; load_dotenv(".env")
t=os.environ["SHOPIFY_ACCESS_TOKEN"]
s=os.environ["SHOPIFY_SHOP_NAME"]
h={"X-Shopify-Access-Token":t,"Content-Type":"application/json"}
b=f"https://{s}/admin/api/2024-07"

r=httpx.get(f"{b}/themes.json",headers=h)
tid=[x["id"] for x in r.json()["themes"] if x["role"]=="main"][0]

# ═══ 1. 恢复原配色 (深蓝按钮白底方案) ═══
r2=httpx.get(f"{b}/themes/{tid}/assets.json?asset[key]=config/settings_data.json",headers=h)
sd=json.loads(r2.json()["asset"]["value"])
cur=sd["current"]
schemes=cur["color_schemes"]

schemes["scheme-1"]={"settings":{"background":"#FFFFFF","background_gradient":"","text":"#121212","button":"#1a1a2e","button_label":"#ffffff","secondary_button_label":"#121212","shadow":"#121212"}}
schemes["scheme-2"]={"settings":{"background":"#F3F3F3","background_gradient":"","text":"#121212","button":"#121212","button_label":"#F3F3F3","secondary_button_label":"#121212","shadow":"#050505"}}
schemes["scheme-3"]={"settings":{"background":"#1e1e1e","background_gradient":"","text":"#ffffff","button":"#ffffff","button_label":"#1e1e1e","secondary_button_label":"#ffffff","shadow":"#ffffff"}}
schemes["scheme-4"]={"settings":{"background":"#FFFFFF","background_gradient":"","text":"#121212","button":"#1a1a2e","button_label":"#ffffff","secondary_button_label":"#121212","shadow":"#121212"}}

# 恢复卡片默认
cur["card_color_scheme"]="scheme-1"
cur["collection_card_color_scheme"]="scheme-1"
cur["blog_card_color_scheme"]="scheme-1"
cur["sale_badge_color_scheme"]="scheme-4"
cur["sold_out_badge_color_scheme"]="scheme-3"
cur["cart_color_scheme"]="scheme-1"

r3=httpx.put(f"{b}/themes/{tid}/assets.json",headers=h,json={
    "asset":{"key":"config/settings_data.json","value":json.dumps(sd,ensure_ascii=False,indent=2)}
},timeout=30)
print(f"settings_data.json: HTTP {r3.status_code}")

# ═══ 2. 恢复 premium CSS ═══
css="""
/* ===== Premium Store Custom CSS ===== */

/* Typography */
body {
  font-family: 'Helvetica Neue', Helvetica, Arial, sans-serif;
}

/* Hero enhancements */
.image-banner .banner__heading {
  letter-spacing: -0.02em;
  text-transform: none;
  font-weight: 600;
  line-height: 1.1;
}

/* Trust badges */
.multicolumn .multicolumn-card__info .rte {
  color: rgba(18, 18, 18, 0.6);
  font-size: 1.4rem;
}

/* Product cards */
.card--standard .card__inner {
  border-radius: 12px;
  overflow: hidden;
}

.card--standard .card__inner .card__media {
  transition: transform 0.4s ease;
}

.card--standard:hover .card__inner .card__media {
  transform: scale(1.03);
}

.card__information .card__heading {
  font-size: 1.5rem;
  letter-spacing: -0.01em;
  line-height: 1.3;
}

/* Price */
.price__regular .price-item {
  font-weight: 600;
  font-size: 1.6rem;
}

/* Buttons */
.button {
  border-radius: 4px;
  letter-spacing: 0.02em;
  font-weight: 500;
}

/* Section headings */
.section-header__title {
  letter-spacing: -0.02em;
  font-weight: 700;
}

/* Newsletter */
.newsletter__wrapper {
  padding-top: 6rem;
  padding-bottom: 6rem;
}

/* Footer */
.footer {
  border-top: 1px solid rgba(18, 18, 18, 0.08);
}

/* Announcement bar */
.announcement-bar__message {
  font-size: 1.2rem;
  letter-spacing: 0.08em;
  font-weight: 500;
}

/* Smooth reveal */
@keyframes fadeUp {
  from { opacity: 0; transform: translateY(20px); }
  to { opacity: 1; transform: translateY(0); }
}

.image-banner {
  animation: fadeUp 0.8s ease-out;
}
"""

r4=httpx.put(f"{b}/themes/{tid}/assets.json",headers=h,json={
    "asset":{"key":"assets/custom-premium.css","value":css}
},timeout=30)
print(f"custom-premium.css: HTTP {r4.status_code}")
print("\n✅ 已恢复原风格")