"""Fix store for LianLian - footer menu, policy placeholders, contact"""
import httpx, os

os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dotenv import load_dotenv
load_dotenv(".env")
t = os.environ["SHOPIFY_ACCESS_TOKEN"]
s = os.environ["SHOPIFY_SHOP_NAME"]
b = f"https://{s}/admin/api/2024-07"
h = {"X-Shopify-Access-Token": t, "Content-Type": "application/json"}

# 1. Update shop contact info - full address
print("=== 1. Updating shop contact info ===")
r = httpx.put(f"{b}/shop.json", headers=h, json={
    "shop": {
        "address1": "Room 301, Building 5, Longgang District",
        "city": "Shenzhen",
        "province": "Guangdong",
        "zip": "518112",
        "country": "CN",
        "phone": "+86 13823237314",
        "email": "bendylin123@gmail.com",
        "customer_email": "bendylin123@gmail.com"
    }
}, timeout=15)
print(f"  Shop update: HTTP {r.status_code}")

# 2. Create footer menu
print("\n=== 2. Creating Footer Menu ===")
r = httpx.get(f"{b}/menus.json", headers=h)
existing_menus = {m["handle"]: m for m in r.json().get("menus", [])}

footer_items = [
    {"title": "Home", "url": "/", "type": "link"},
    {"title": "Shop All", "url": "/collections/all", "type": "link"},
    {"title": "About Us", "url": "/pages/about-us", "type": "link"},
    {"title": "Contact Us", "url": "/pages/contact", "type": "link"},
    {"title": "Privacy Policy", "url": "/policies/privacy-policy", "type": "link"},
    {"title": "Refund Policy", "url": "/policies/refund-policy", "type": "link"},
    {"title": "Terms of Service", "url": "/policies/terms-of-service", "type": "link"},
    {"title": "Shipping & Delivery", "url": "/pages/shipping-delivery", "type": "link"},
    {"title": "FAQ", "url": "/pages/faq", "type": "link"},
]

if "footer" in existing_menus:
    mid = existing_menus["footer"]["id"]
    r = httpx.put(f"{b}/menus/{mid}.json", headers=h, json={
        "menu": {"id": mid, "items": footer_items}
    }, timeout=15)
    print(f"  Footer menu updated: HTTP {r.status_code}")
else:
    r = httpx.post(f"{b}/menus.json", headers=h, json={
        "menu": {"handle": "footer", "title": "Footer menu", "items": footer_items}
    }, timeout=15)
    print(f"  Footer menu created: HTTP {r.status_code}")

# 3. Also create main menu if not exists
if "main-menu" not in existing_menus and "mainmenu" not in existing_menus:
    main_items = [
        {"title": "Home", "url": "/", "type": "link"},
        {"title": "Shop All", "url": "/collections/all", "type": "link"},
        {"title": "About Us", "url": "/pages/about-us", "type": "link"},
        {"title": "Contact", "url": "/pages/contact", "type": "link"},
    ]
    r = httpx.post(f"{b}/menus.json", headers=h, json={
        "menu": {"handle": "main-menu", "title": "Main menu", "items": main_items}
    }, timeout=15)
    print(f"  Main menu created: HTTP {r.status_code}")

# 4. Try to update Refund Policy via GraphQL (replace [INSERT RETURN ADDRESS])
print("\n=== 3. Fixing policy placeholders via GraphQL ===")
gql = """
mutation policyUpdate($input: ShopPolicyInput!) {
  shopPolicyUpdate(input: $input) {
    shopPolicy {
      id
      title
      body
    }
    userErrors {
      field
      message
    }
  }
}
"""

# Get policy IDs via GraphQL
query_policies = """
{
  shop {
    privacyPolicy {
      id
      title
      body
    }
    refundPolicy {
      id
      title
      body
    }
    termsOfService {
      id
      title
      body
    }
  }
}
"""
r = httpx.post(f"{b}/graphql.json", headers=h, json={"query": query_policies}, timeout=15)
if r.status_code == 200:
    data = r.json()
    print(f"  GraphQL response: {str(data)[:500]}")
    if "data" in data and data["data"]["shop"]:
        shop_policies = data["data"]["shop"]
        print(f"    Privacy policy ID: {shop_policies.get('privacyPolicy',{}).get('id','N/A')}")
        print(f"    Refund policy ID: {shop_policies.get('refundPolicy',{}).get('id','N/A')}")
        print(f"    Terms ID: {shop_policies.get('termsOfService',{}).get('id','N/A')}")
        
        # Fix refund policy - replace [INSERT RETURN ADDRESS]
        refund = shop_policies.get("refundPolicy", {})
        if refund and "id" in refund:
            fixed_body = refund["body"].replace("[INSERT RETURN ADDRESS]", "Room 301, Building 5, Longgang District, Shenzhen, Guangdong, China 518112")
            r2 = httpx.post(f"{b}/graphql.json", headers=h, json={
                "query": "mutation policyUpdate($input: ShopPolicyInput!) { shopPolicyUpdate(input: $input) { shopPolicy { id title } userErrors { field message } } }",
                "variables": {
                    "input": {
                        "id": refund["id"],
                        "body": fixed_body
                    }
                }
            }, timeout=15)
            print(f"    Refund policy update: HTTP {r2.status_code}, {r2.text[:200]}")
else:
    print(f"  GraphQL policies query failed: {r.status_code} {r.text[:200]}")

# 5. Add products to "Phone Accessories" collection
print("\n=== 4. Assigning products to Phone Accessories collection ===")
r = httpx.get(f"{b}/products.json?limit=20", headers=h)
products = [p for p in r.json()["products"] if p["status"] == "active"]

r = httpx.get(f"{b}/custom_collections.json?limit=50", headers=h)
cids = {}
for c in r.json().get("custom_collections", []):
    cids[c["id"]] = c["title"]

phone_coll_id = None
for cid, title in cids.items():
    if "phone" in title.lower() or "accessor" in title.lower():
        phone_coll_id = cid
        break

if phone_coll_id:
    for p in products:
        r = httpx.post(f"{b}/collects.json", headers=h, json={
            "collect": {"product_id": p["id"], "collection_id": phone_coll_id}
        }, timeout=15)
        status = "✅" if r.status_code in (200, 201) else "⚠️"
        print(f"  {status} {p['title'][:40]} -> Phone Accessories (HTTP {r.status_code})")

# 6. Verify
print("\n=== Final verification ===")
r = httpx.get(f"{b}/menus.json", headers=h)
for m in r.json().get("menus", []):
    print(f"  Menu: {m['title']} ({m.get('handle','')}) - {len(m.get('items',[]))} items")

r = httpx.get(f"{b}/shop.json", headers=h)
shop = r.json()["shop"]
print(f"  Address: {shop.get('address1','N/A')}, {shop.get('city','N/A')}, {shop.get('province','N/A')}")
print(f"  Phone: {shop.get('phone','N/A')}")
print(f"  Email: {shop.get('email','N/A')}")

print("\n✅ Done! Try submitting to LianLian again.")
print("💡 Still failing? Then buy a custom domain (e.g., nexusmount.com) and connect it.")
