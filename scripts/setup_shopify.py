"""
修复版：Shopify 店铺配置脚本
修复：Dawn安装方式 / 导航菜单API / 运费 MoneyInput 格式
"""
import httpx, os, json, sys, time, zipfile, io, tempfile, shutil
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"))
TOKEN = os.getenv("SHOPIFY_ACCESS_TOKEN")
SHOP = os.getenv("SHOPIFY_SHOP_NAME")
API_VER = "2024-07"
BASE = f"https://{SHOP}/admin/api/{API_VER}"
H = {"X-Shopify-Access-Token": TOKEN, "Content-Type": "application/json"}
results = []

def log(task, status, detail=""):
    icon = {"ok":"✅","skip":"⏭️","fail":"❌","info":"ℹ️"}.get(status,"❓")
    print(f"  {icon} [{task}] {detail}")
    results.append((task, status, detail))

def gql(query):
    r = httpx.post(f"{BASE}/graphql.json", headers=H, json={"query": query}, timeout=30)
    return r.json()

# ═══════════════════════════════════════════════════════════
# 工具：通过 themeFilesUpsert (GraphQL) 安装 Dawn 主题
# ═══════════════════════════════════════════════════════════
def install_dawn_via_files_upsert():
    """下载 Dawn 源码，通过 themeFilesUpsert 逐批上传文件到空主题"""
    import zipfile, io, tempfile, shutil, base64
    from pathlib import Path
    
    tmp = tempfile.mkdtemp()
    try:
        # 获取最新 release
        rr = httpx.get("https://api.github.com/repos/Shopify/dawn/releases/latest", timeout=15)
        tag = rr.json()["tag_name"] if rr.status_code == 200 else "v15.5.0"
        log("主题/安装", "info", f"Dawn 最新版: {tag}")

        # 下载 ZIP
        zip_url = f"https://github.com/Shopify/dawn/archive/refs/tags/{tag}.zip"
        r = httpx.get(zip_url, timeout=60, follow_redirects=True)
        if r.status_code != 200:
            log("主题/安装", "fail", f"下载失败: HTTP {r.status_code}")
            return None

        # 解压
        z = zipfile.ZipFile(io.BytesIO(r.content))
        extract_dir = Path(tmp) / "extract"
        z.extractall(extract_dir)
        z.close()
        src_dir = [d for d in extract_dir.iterdir() if d.is_dir()][0]

        # 收集文件
        text_exts = {'.liquid', '.json', '.css', '.js', '.md', '.yml', '.yaml', '.txt', '.html', '.svg'}
        files = []
        for fpath in sorted(src_dir.rglob("*")):
            if fpath.is_file():
                arcname = str(fpath.relative_to(src_dir)).replace("\\", "/")
                content = fpath.read_bytes()
                try:
                    text = content.decode("utf-8")
                    files.append((arcname, "TEXT", text))
                except:
                    files.append((arcname, "BASE64", base64.b64encode(content).decode()))

        log("主题/安装", "info", f"共 {len(files)} 个文件待上传")

        # 创建空主题
        r = httpx.post(f"{BASE}/themes.json", headers=H, json={
            "theme": {"name": "Dawn", "role": "unpublished"}
        }, timeout=30)
        if r.status_code != 201:
            log("主题/安装", "fail", f"创建空主题失败: {r.status_code} {r.text[:200]}")
            return None
        tid = r.json()["theme"]["id"]
        log("主题/安装", "info", f"空主题已创建 ID={tid}")

        # 批量上传
        batch_size = 20
        successful = 0
        for i in range(0, len(files), batch_size):
            batch = files[i:i+batch_size]
            files_input = [{"filename": fn, "body": {"type": ft, "value": fv}} for fn, ft, fv in batch]
            mut = """mutation($themeId: ID!, $files: [OnlineStoreThemeFilesUpsertFileInput!]!) {
                themeFilesUpsert(themeId: $themeId, files: $files) {
                    upsertedThemeFiles { filename }
                    userErrors { field message }
                }
            }"""
            resp = httpx.post(f"{BASE}/graphql.json", headers=H, json={
                "query": mut,
                "variables": {"themeId": f"gid://shopify/OnlineStoreTheme/{tid}", "files": files_input}
            }, timeout=120)
            d = resp.json()
            if "errors" not in d:
                upserted = d.get("data", {}).get("themeFilesUpsert", {}).get("upsertedThemeFiles", [])
                successful += len(upserted)
            if (i // batch_size + 1) % 5 == 0:
                log("主题/安装", "info", f"  进度: {successful}/{len(files)}")
            time.sleep(0.3)

        log("主题/安装", "ok", f"上传完成: {successful}/{len(files)} 文件")
        return tid
    except Exception as e:
        log("主题/安装", "fail", f"安装 Dawn 异常: {e}")
        return None
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ═══════════════════════════════════════════════════════════
# 任务一：安装/配置 Dawn 主题
# ═══════════════════════════════════════════════════════════
def task_theme():
    r = httpx.get(f"{BASE}/themes.json", headers=H, timeout=30)
    themes = r.json()["themes"]
    existing_dawn = [t for t in themes if "dawn" in t["name"].lower()]

    dawn_id = None
    if existing_dawn:
        dawn_id = existing_dawn[0]["id"]
        if existing_dawn[0]["role"] == "main":
            log("主题/安装", "skip", f"Dawn 已是主主题 (ID={dawn_id})")
        else:
            log("主题/安装", "info", f"Dawn 已存在但未发布 (ID={dawn_id})，尝试删除后重新上传...")
            # 删除旧的未发布 Dawn
            httpx.delete(f"{BASE}/themes/{dawn_id}.json", headers=H, timeout=30)
            time.sleep(2)
            dawn_id = None  # 重新安装

    if not dawn_id:
        log("主题/安装", "info", "正在通过 themeFilesUpsert 安装 Dawn...")
        dawn_id = install_dawn_via_files_upsert()
        if not dawn_id:
            return
        time.sleep(3)

    # 发布为 main
    if dawn_id:
        log("主题/发布", "info", "正在发布...")
        r = httpx.get(f"{BASE}/themes.json", headers=H, timeout=30)
        current_role = next((t["role"] for t in r.json()["themes"] if t["id"] == dawn_id), None)
        
        if current_role == "main":
            log("主题/发布", "skip", "Dawn 已是主主题")
        else:
            time.sleep(5)
            r = httpx.put(f"{BASE}/themes/{dawn_id}.json", headers=H,
                json={"theme": {"id": dawn_id, "role": "main"}}, timeout=30)
            if r.status_code == 200:
                log("主题/发布", "ok", "Dawn 已设为主主题")
                time.sleep(2)
            else:
                log("主题/发布", "fail", f"发布失败: {r.status_code} {r.text[:200]}")
                return

    # 修改配色
    r = httpx.get(f"{BASE}/themes/{dawn_id}/assets.json?asset[key]=config/settings_data.json", headers=H, timeout=30)
    if r.status_code != 200:
        log("主题/设置", "fail", f"读取设置失败: {r.status_code}")
        return
    settings = r.json()["asset"]
    raw = json.loads(settings["value"])
    current = raw.get("current", raw)

    color_map = {
        "colors_accent_1": "#1a1a2e",
        "colors_accent_2": "#e94560",
        "colors_background_1": "#ffffff",
        "color_button_bg": "#1a1a2e",
        "color_button_text": "#ffffff",
        "color_accent": "#e94560",
        "colors_solid_button_labels": "#ffffff",
    }
    modified = []
    for key, val in color_map.items():
        if key in current and current[key] != val:
            old = current[key]
            current[key] = val
            modified.append(f"{key}: {old}→{val}")

    # Dawn v15+ 使用 color_schemes 系统
    if "color_schemes" in current:
        cs = current["color_schemes"]
        # scheme-1: 导航/按钮主色调
        if "scheme-1" in cs:
            cs["scheme-1"]["settings"]["button"] = "#1a1a2e"
            cs["scheme-1"]["settings"]["button_label"] = "#ffffff"
            modified.append("color_schemes.scheme-1.button → #1a1a2e")
        # scheme-3: 强调色/促销标签
        if "scheme-3" in cs:
            cs["scheme-3"]["settings"]["background"] = "#e94560"
            cs["scheme-3"]["settings"]["text"] = "#ffffff"
            cs["scheme-3"]["settings"]["button"] = "#ffffff"
            cs["scheme-3"]["settings"]["button_label"] = "#e94560"
            modified.append("color_schemes.scheme-3.bg → #e94560")
        # 设置 sale badge 使用强调色方案
        current["sale_badge_color_scheme"] = "scheme-3"

    if modified:
        raw["current"] = current
        r = httpx.put(f"{BASE}/themes/{dawn_id}/assets.json", headers=H, json={
            "asset": {"key": "config/settings_data.json", "value": json.dumps(raw)}
        }, timeout=30)
        if r.status_code in (200, 201):
            log("主题/设置", "ok", f"配色已更新: {'; '.join(modified[:5])}")
        else:
            log("主题/设置", "fail", f"保存配色失败: {r.status_code} {r.text[:200]}")
    else:
        log("主题/设置", "skip", "配色无需修改")

    # 修改首页模板
    r = httpx.get(f"{BASE}/themes/{dawn_id}/assets.json?asset[key]=templates/index.json", headers=H, timeout=30)
    if r.status_code != 200:
        log("主题/首页", "skip", "无 templates/index.json")
    else:
        index = json.loads(r.json()["asset"]["value"])
        sections = index.get("sections", {})
        banner_updated = False

        for sid, section in sections.items():
            if not isinstance(section, dict):
                continue
            stype = section.get("type", "")
            settings = section.get("settings", {})
            if any(kw in stype for kw in ["image-banner", "slideshow", "banner"]):
                updates = {}
                for k, v in settings.items():
                    if k in ("heading", "title", "banner_heading", "slide_heading") and v:
                        updates[k] = "Quality finds, shipped worldwide"
                    elif k in ("subheading", "subtitle", "paragraph", "banner_subtext", "slide_subheading") and v:
                        updates[k] = "Curated small goods, fast and reliable delivery"
                    elif "button" in k or "link_text" in k and v:
                        updates[k] = "Shop now"
                if updates:
                    section["settings"].update(updates)
                    banner_updated = True
                    log("主题/首页", "ok", f"  Section {sid} 文案已更新")

        # 调整 order
        desired = []
        for sid, section in sections.items():
            st = section.get("type", "")
            if any(kw in st for kw in ["image-banner", "slideshow", "banner"]):
                desired.insert(0, sid)
            elif "featured-collection" in st:
                desired.append(sid)
            elif "rich-text" in st:
                desired.append(sid)
            elif "testimonial" in st or "customer-review" in st:
                desired.append(sid)
            elif "newsletter" in st:
                desired.append(sid)
        if desired and "order" in index:
            index["order"] = [s for s in desired if s in index["order"]]

        if banner_updated or desired:
            r = httpx.put(f"{BASE}/themes/{dawn_id}/assets.json", headers=H, json={
                "asset": {"key": "templates/index.json", "value": json.dumps(index)}
            }, timeout=30)
            if r.status_code in (200, 201):
                log("主题/首页", "ok", "首页模板已更新")
            else:
                log("主题/首页", "fail", f"保存失败: {r.status_code} {r.text[:200]}")

    log("主题", "ok", "主题配置完成")


# ═══════════════════════════════════════════════════════════
# 任务二：导航菜单 (GraphQL)
# ═══════════════════════════════════════════════════════════
def task_navigation():
    r = gql("""{ menus(first:10) { nodes { id title handle } } }""")
    if "errors" in r:
        log("导航", "fail", f"查询失败: {r['errors'][0]['message']}")
        return

    menus = r.get("data", {}).get("menus", {}).get("nodes", [])
    main_menu = None
    for m in menus:
        if m["handle"] == "main-menu":
            main_menu = m
            break
    if not main_menu:
        log("导航", "fail", "未找到 Main menu")
        return

    menu_id = main_menu["id"]

    # GraphQL 菜单更新: title 和 items 是顶层参数, 不是嵌套在 menu 里
    mut = f"""mutation {{
        menuUpdate(id: "{menu_id}", title: "Main menu", items: [
            {{title: "Home", type: FRONTPAGE, url: "/"}}
            {{title: "All products", type: CATALOG, url: "/collections/all"}}
            {{title: "About", type: HTTP, url: "/pages/about"}}
            {{title: "Contact", type: HTTP, url: "/pages/contact"}}
            {{title: "FAQ", type: HTTP, url: "/pages/faq"}}
        ]) {{
            menu {{ id title items {{ title url type }} }}
            userErrors {{ field message }}
        }}
    }}"""
    r2 = gql(mut)
    if "errors" in r2:
        log("导航", "fail", f"GraphQL 错误: {r2['errors'][0]['message']}")
        return
    errs = r2.get("data", {}).get("menuUpdate", {}).get("userErrors", [])
    if errs:
        log("导航", "fail", f"菜单错误: {errs}")
        return
    items = r2["data"]["menuUpdate"]["menu"]["items"]
    log("导航", "ok", f"主导航已更新: {[i['title'] for i in items]}")


# ═══════════════════════════════════════════════════════════
# 任务三：基础页面
# ═══════════════════════════════════════════════════════════
def task_pages():
    r = httpx.get(f"{BASE}/pages.json?limit=250", headers=H, timeout=30)
    existing = {p["handle"]: p for p in r.json()["pages"]}
    log("页面", "info", f"已有页面: {list(existing.keys())}")

    shop_r = httpx.get(f"{BASE}/shop.json", headers=H, timeout=30)
    shop_data = shop_r.json()["shop"] if shop_r.status_code == 200 else {}
    shop_email = shop_data.get("email", "support@bendystore.com")
    shop_name = shop_data.get("name", "Bendy's Store")

    pages = [
        {
            "handle": "about", "title": "About Us",
            "body_html": f"""<h2>Our Story</h2>
<p>Welcome to {shop_name}! We are a curated independent e-commerce platform dedicated to bringing you carefully selected small goods from around the world. Our team scours global markets to find unique, high-quality products that combine functionality with style.</p>
<p>From everyday essentials to lifestyle accessories, every item in our collection is handpicked for its quality, design, and value. We work directly with trusted manufacturers and artisans to ensure you receive products that exceed expectations.</p>
<p>We believe great products should be accessible to everyone, anywhere. That is why we offer worldwide shipping with fast, reliable delivery, and a hassle-free return policy.</p>
<p><em>Thank you for shopping with us — your satisfaction is our top priority.</em></p>"""
        },
        {
            "handle": "shipping-delivery", "title": "Shipping & Delivery",
            "body_html": """<h2>Shipping Information</h2>
<p>We offer worldwide shipping with multiple delivery options. All orders are processed within 1-2 business days after payment confirmation.</p>
<h3>Southeast Asia</h3>
<p><strong>Standard Shipping:</strong> $4.00 — Delivery within 7-15 business days</p>
<p>Countries: Singapore, Malaysia, Thailand, Vietnam, Philippines, Indonesia</p>
<h3>North America</h3>
<p><strong>Standard Shipping:</strong> $8.00 — Delivery within 7-15 business days</p>
<p><strong>Express Shipping:</strong> $25.00 — Delivery within 3-5 business days (DHL/UPS)</p>
<p>Countries: United States, Canada</p>
<h3>Europe</h3>
<p><strong>Standard Shipping:</strong> $18.00 — Delivery within 10-20 business days</p>
<p><strong>Express Shipping:</strong> $35.00 — Delivery within 5-8 business days</p>
<p>Countries: United Kingdom, Germany, France, Spain, Italy, Netherlands</p>
<h3>International (Rest of World)</h3>
<p><strong>Standard Shipping:</strong> $15.00 — Delivery within 15-25 business days</p>
<p>Once your order is shipped, you will receive a confirmation email with tracking information.</p>"""
        },
        {
            "handle": "returns-refunds", "title": "Returns & Refunds",
            "body_html": """<h2>Return Policy</h2>
<p>We want you to love your purchase! If you are not completely satisfied, we offer a 30-day return policy from the date of delivery.</p>
<h3>Conditions</h3>
<ul><li>Items must be unused and in original packaging.</li><li>Proof of purchase (order number) is required.</li><li>Return shipping costs are the customer's responsibility unless the item arrived damaged.</li></ul>
<h3>Refund Process</h3>
<ol><li>Contact us with your order number and reason for return.</li><li>We will provide a return address.</li><li>Once received, we process refunds within 5-7 business days.</li></ol>"""
        },
        {
            "handle": "faq", "title": "FAQ",
            "body_html": """<h2>Frequently Asked Questions</h2>
<h3>1. How long does shipping take?</h3>
<p>Southeast Asia: 7-15 days | North America: 7-15 days (standard) / 3-5 days (express) | Europe: 10-20 days (standard) / 5-8 days (express) | Rest of World: 15-25 days</p>
<h3>2. What payment methods do you accept?</h3>
<p>Major credit/debit cards (Visa, Mastercard, Amex), PayPal, and Shopify Payments.</p>
<h3>3. What is your return policy?</h3>
<p>30-day return policy from delivery date. Items must be unused and in original packaging.</p>
<h3>4. How can I track my order?</h3>
<p>You will receive an email with a tracking number once your order is shipped.</p>
<h3>5. Do you ship worldwide?</h3>
<p>Yes! We ship to most countries worldwide. Rates are calculated at checkout.</p>
<h3>6. Will I be charged customs fees?</h3>
<p>Customs fees and import duties are the customer's responsibility.</p>
<h3>7. How do I contact customer support?</h3>
<p>Via our Contact page or email us at """ + shop_email + """. We respond within 24 hours.</p>"""
        },
    ]

    for page in pages:
        if page["handle"] in existing:
            log("页面", "skip", f"\"{page['title']}\" 已存在")
            continue
        r = httpx.post(f"{BASE}/pages.json", headers=H, json={
            "page": {"title": page["title"], "handle": page["handle"],
                      "body_html": page["body_html"], "published": True}
        }, timeout=30)
        if r.status_code == 201:
            log("页面", "ok", f"\"{page['title']}\" 已创建 (ID={r.json()['page']['id']})")
        else:
            log("页面", "fail", f"\"{page['title']}\" 失败: {r.status_code} {r.text[:150]}")
    log("页面", "ok", "页面配置完成")


# ═══════════════════════════════════════════════════════════
# 任务四：运费区域 (GraphQL + MoneyInput 格式)
# ═══════════════════════════════════════════════════════════
def task_shipping():
    r = gql("""{ deliveryProfiles(first:5) { nodes { id name } } }""")
    if "errors" in r:
        log("运费", "fail", f"查询失败: {r['errors'][0]['message']}")
        return
    profiles = r["data"]["deliveryProfiles"]["nodes"]
    gp = next((p for p in profiles if p["name"] == "General profile"), None)
    if not gp:
        log("运费", "fail", "未找到 General profile")
        return

    pid = gp["id"]
    loc_id = "gid://shopify/Location/117751775604"

    # 检查现有 zones
    r2 = gql("""{ deliveryProfiles(first:5) { nodes { id profileLocationGroups {
      locationGroupZones(first:10) { nodes { zone { id name } } } } } } }""")
    existing_zones = set()
    if "errors" not in r2:
        for p in r2["data"]["deliveryProfiles"]["nodes"]:
            if p["id"] == pid:
                for lg in p.get("profileLocationGroups", []):
                    for z in lg.get("locationGroupZones", {}).get("nodes", []):
                        existing_zones.add(z["zone"]["name"])

    zones = [
        ("Southeast Asia", ["SG","MY","TH","VN","PH","ID"],
         [("Standard", 4.00)]),
        ("North America", ["US","CA"],
         [("Standard", 8.00), ("Express", 25.00)]),
        ("Europe", ["GB","DE","FR","ES","IT","NL"],
         [("Standard", 18.00), ("Express", 35.00)]),
        ("International", [],
         [("Standard", 15.00)]),
    ]

    for zname, countries, rates in zones:
        if zname in existing_zones:
            log("运费", "skip", f"\"{zname}\" 已存在")
            continue

        # 构建 MoneyInput: {amount: X, currencyCode: "USD"}
        methods = []
        for rname, rprice in rates:
            methods.append(f'{{name: "{zname} {rname}", rateDefinition: {{price: {{amount: {rprice:.2f}, currencyCode: USD}}}}}}')

        if countries:
            # includeAllProvinces:true 避免 "must have at least one province" 错误
            countries_str = ", ".join([f'{{code: {c}, includeAllProvinces: true}}' for c in countries])
            countries_block = f"[{countries_str}]"
        else:
            countries_block = "[{restOfWorld: true}]"

        methods_str = ", ".join(methods)
        mut = f"""mutation {{
            deliveryProfileUpdate(id: "{pid}", profile: {{
                locationGroupsToCreate: [{{
                    locationsToAdd: ["{loc_id}"]
                    zonesToCreate: [{{
                        name: "{zname}"
                        countries: {countries_block}
                        methodDefinitionsToCreate: [{methods_str}]
                    }}]
                }}]
            }}) {{
                profile {{ id name }}
                userErrors {{ field message }}
            }}
        }}"""
        r3 = gql(mut)
        if "errors" in r3:
            log("运费", "fail", f"\"{zname}\" 创建失败: {r3['errors'][0]['message'][:200]}")
        else:
            errs = r3.get("data", {}).get("deliveryProfileUpdate", {}).get("userErrors", [])
            if errs:
                log("运费", "fail", f"\"{zname}\" 错误: {errs[0].get('message', errs[0])[:200]}")
            else:
                log("运费", "ok", f"\"{zname}\" 已创建")
    log("运费", "ok", "运费配置完成")


# ═══════════════════════════════════════════════════════════
# 执行
# ═══════════════════════════════════════════════════════════
print("=" * 60)
print(" Shopify 店铺自动化配置 (修复版)")
print("=" * 60)

for name, fn in [("主题", task_theme), ("导航", task_navigation),
                 ("页面", task_pages), ("运费", task_shipping)]:
    print(f"\n── 任务：{name} ──")
    try:
        fn()
    except Exception as e:
        log(name, "fail", f"异常: {e}")

print("\n" + "=" * 60)
print(" 配置结果汇总")
print("=" * 60)
ok = sum(1 for _, s, _ in results if s == "ok")
skip = sum(1 for _, s, _ in results if s == "skip")
fail = sum(1 for _, s, _ in results if s == "fail")
for t, s, d in results:
    print(f"  {{'ok':'✅','skip':'⏭️','fail':'❌','info':'ℹ️'}}[s]}} {t}: {d}")
print(f"\n  ✅ {ok}  ⏭️ {skip}  ❌ {fail}  总计 {len(results)}")
print("=" * 60)
