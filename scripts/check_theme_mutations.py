"""
Check themeCreate and themeFilesUpsert input schema
"""
import httpx, os, json
from dotenv import load_dotenv
load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"))
TOKEN = os.getenv("SHOPIFY_ACCESS_TOKEN")
SHOP = os.getenv("SHOPIFY_SHOP_NAME")
BASE = f"https://{SHOP}/admin/api/2024-07"
H = {"X-Shopify-Access-Token": TOKEN}

# Check themeCreate args
q = """{ __type(name: "ThemeCreateInput") {
  name inputFields { name type { name kind ofType { name kind } } }
} }"""
r = httpx.post(f"{BASE}/graphql.json", headers=H, json={"query": q}, timeout=30)
print("ThemeCreateInput:")
if "errors" in r.json():
    print(f"  Error: {r.json()['errors']}")
else:
    for f in r.json()["data"]["__type"]["inputFields"]:
        print(f"  {f['name']}: {f['type'].get('name') or f['type']['kind']}")

# Check themeFilesUpsertInput
q2 = """{ __type(name: "ThemeFilesUpsertInput") {
  name inputFields { name type { name kind ofType { name kind } } }
} }"""
r = httpx.post(f"{BASE}/graphql.json", headers=H, json={"query": q2}, timeout=30)
print("\nThemeFilesUpsertInput:")
if "errors" in r.json():
    print(f"  Error: {r.json()['errors']}")
else:
    for f in r.json()["data"]["__type"]["inputFields"]:
        print(f"  {f['name']}: {f['type'].get('name') or f['type']['kind']}")

# Check ThemeFileInput / OnlineStoreThemeFileInput
q3 = """{ __type(name: "OnlineStoreThemeFileInput") {
  name inputFields { name type { name kind ofType { name kind } } }
} }"""
r = httpx.post(f"{BASE}/graphql.json", headers=H, json={"query": q3}, timeout=30)
print("\nOnlineStoreThemeFileInput:")
if "errors" in r.json():
    print(f"  Error: {r.json()['errors']}")
else:
    for f in r.json()["data"]["__type"]["inputFields"]:
        print(f"  {f['name']}: {f['type'].get('name') or f['type']['kind']}")

# Check OnlineStoreThemeFileBody - could be a union for different content types
q4 = """{ __type(name: "OnlineStoreThemeFileBody") {
  name possibleTypes { name }
} }"""
r = httpx.post(f"{BASE}/graphql.json", headers=H, json={"query": q4}, timeout=30)
print("\nOnlineStoreThemeFileBody:")
if "errors" in r.json():
    print(f"  Error: {r.json()['errors']}")
else:
    for t in r.json()["data"]["__type"]["possibleTypes"]:
        print(f"  - {t['name']}")
