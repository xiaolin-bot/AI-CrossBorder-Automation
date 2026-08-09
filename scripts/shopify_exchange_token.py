"""
用 client_id + client_secret 换取 Shopify Access Token（新认证流程）
敏感信息从 .env 读取, 不硬编码
"""
import httpx, sys, os
from dotenv import load_dotenv

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
load_dotenv(os.path.join(ROOT, ".env"))

shop = os.getenv("SHOPIFY_SHOP_NAME", "")
client_id = os.getenv("SHOPIFY_CLIENT_ID", "")
client_secret = os.getenv("SHOPIFY_CLIENT_SECRET", "")

if not shop or not client_id or not client_secret:
    print("❌ 请在 .env 中配置 SHOPIFY_SHOP_NAME / SHOPIFY_CLIENT_ID / SHOPIFY_CLIENT_SECRET")
    sys.exit(1)

print("[1/3] 正在换取 Access Token...")
resp = httpx.post(
    f"https://{shop}/admin/oauth/access_token",
    data={
        "grant_type": "client_credentials",
        "client_id": client_id,
        "client_secret": client_secret,
    },
    timeout=30,
)

print(f"  HTTP {resp.status_code}")
if resp.status_code != 200:
    print(f"  ❌ 换取失败: {resp.text[:500]}")
    sys.exit(1)

data = resp.json()
token = data.get("access_token", "")
print(f"  ✅ 换取成功! token={token[:20]}...{token[-8:]}")

# 更新 .env
env_path = os.path.join(ROOT, ".env")
with open(env_path, "r", encoding="utf-8") as f:
    content = f.read()

old_line = "SHOPIFY_ACCESS_TOKEN=" + client_secret
new_line = "SHOPIFY_ACCESS_TOKEN=" + token
if old_line in content:
    content = content.replace(old_line, new_line)
    with open(env_path, "w", encoding="utf-8") as f:
        f.write(content)
    print(f"  ✅ .env 已更新（替换为真实 token）")
else:
    print(f"  ⚠️  .env 中未找到旧 token 行，请手动更新")
    print(f"     将 SHOPIFY_ACCESS_TOKEN 改为: {token}")

print()
print("[2/3] 验证 API 连接...")
test = httpx.get(
    f"https://{shop}/admin/api/2024-07/shop.json",
    headers={"X-Shopify-Access-Token": token},
    timeout=15,
)
if test.status_code == 200:
    shop_data = test.json().get("shop", {})
    print(f"  ✅ Shopify API 连接成功")
    print(f"  店铺名称: {shop_data.get('name')}")
    print(f"  邮箱: {shop_data.get('email')}")
    print(f"  货币: {shop_data.get('currency')}")
else:
    print(f"  ❌ 验证失败: HTTP {test.status_code}")
    print(f"  {test.text[:300]}")

print()
print("[3/3] 获取商品列表（验证发布权限）...")
prod = httpx.get(
    f"https://{shop}/admin/api/2024-07/products.json?limit=5",
    headers={"X-Shopify-Access-Token": token},
    timeout=15,
)
if prod.status_code == 200:
    products = prod.json().get("products", [])
    print(f"  ✅ 已有商品: {len(products)} 个")
    for p in products:
        print(f"    ID={p['id']} {p['title'][:50]}")
else:
    print(f"  ⚠️  商品列表: HTTP {prod.status_code}")

print()
print("=== 完成 ===")