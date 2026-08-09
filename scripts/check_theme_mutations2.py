"""
Find the correct input type names for theme mutations
"""
import httpx, os, json
from dotenv import load_dotenv
load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"))
TOKEN = os.getenv("SHOPIFY_ACCESS_TOKEN")
SHOP = os.getenv("SHOPIFY_SHOP_NAME")
BASE = f"https://{SHOP}/admin/api/2024-07"
H = {"X-Shopify-Access-Token": TOKEN}

# Find all types matching patterns
q = """{ __schema { types { name kind } } }"""
r = httpx.post(f"{BASE}/graphql.json", headers=H, json={"query": q}, timeout=30)
all_types = [t["name"] for t in r.json()["data"]["__schema"]["types"]]

# Search for theme-related types
for kw in ["ThemeCreate", "ThemeFiles", "FileInput", "FileBody", "OnlineStoreTheme"]:
    matching = [n for n in all_types if kw.lower() in n.lower() and "connection" not in n.lower() and "edge" not in n.lower()]
    if matching:
        print(f"\nTypes with '{kw}':")
        for name in matching:
            print(f"  {name}")

# Check themeCreate mutation args
q2 = """{ __schema { mutationType { fields { name args { name type { name kind ofType { name kind } } } } } } }"""
r = httpx.post(f"{BASE}/graphql.json", headers=H, json={"query": q2}, timeout=30)
for f in r.json()["data"]["__schema"]["mutationType"]["fields"]:
    if f["name"] in ("themeCreate", "themeFilesUpsert"):
        print(f"\n{f['name']} args:")
        for a in f["args"]:
            t = a["type"]
            type_str = t.get("name") or t["kind"]
            if t.get("ofType"):
                type_str += f"<{t['ofType'].get('name') or t['ofType']['kind']}>"
            print(f"  {a['name']}: {type_str}")

# Look for OnlineStoreThemeFileBody types
q3 = """{ __type(name: "OnlineStoreThemeFileBody") {
  name possibleTypes { name fields { name type { name } } }
} }"""
r = httpx.post(f"{BASE}/graphql.json", headers=H, json={"query": q3}, timeout=30)
d = r.json()
if "errors" not in d and d.get("data",{}).get("__type"):
    print(f"\nOnlineStoreThemeFileBody possible types:")
    for pt in d["data"]["__type"]["possibleTypes"]:
        print(f"  {pt['name']}")
        for fd in pt.get("fields",[]):
            print(f"    {fd['name']}: {fd['type'].get('name','?')}")
