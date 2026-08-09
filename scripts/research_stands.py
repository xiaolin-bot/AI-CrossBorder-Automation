"""
市场调研: 手机支架相关爆款品类采集
筛选标准: 白底/已抠图商品图 + 价格合理 + 标题特征
"""
import os,sys,json,re,time,httpx,sqlite3
from pathlib import Path
from datetime import datetime

os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0,os.getcwd())
from dotenv import load_dotenv; load_dotenv(".env")
from search1688api import Sync1688Session

IMG_DIR = Path("research_images"); IMG_DIR.mkdir(exist_ok=True)

def log(m): print(f"[{time.strftime('%H:%M:%S')}] {m}")

def is_white_bg(img_bytes):
    """检查图片是否已抠图/白底: 分析四角像素是否接近白色或透明"""
    try:
        from PIL import Image
        import io
        img = Image.open(io.BytesIO(img_bytes)).convert("RGBA")
        w,h = img.size
        if w < 50 or h < 50: return False, 0
        # 采样四角和中心
        corners = [(5,5),(w-6,5),(5,h-6),(w-6,h-6),(w//2,5),(w//2,h-6),(5,h//2),(w-6,h//2)]
        white_pts = 0
        for (x,y) in corners:
            px = img.getpixel((x,y))
            # 透明或接近白色
            if px[3] < 30 or (px[0]>235 and px[1]>235 and px[2]>235):
                white_pts += 1
        ratio = white_pts/len(corners)
        # 中间区域也需要接近白(排除边框白但中心有内容的情况 → 其实中心是产品，这不算)
        return ratio >= 0.75, round(ratio,2)
    except Exception as e:
        return False, 0

def analyze_image_white(url, offer_id):
    """下载图片并检测是否是白底/抠图"""
    try:
        r = httpx.get(url, timeout=15, follow_redirects=True)
        if r.status_code==200 and len(r.content)>2048:
            ok, ratio = is_white(r.content)
            if ok:
                # 保存拷贝供后续使用
                fname = f"white_{offer_id}.jpg"
                (IMG_DIR/fname).write_bytes(r.content)
                return True, ratio
            return False, ratio
    except: pass
    return False, 0

# ── 爆款关键词: 手机支架周边 ──
keywords = [
    "磁吸手机支架 桌面",
    "手机支架 无线充电",
    "手机支架 车载",
    "手机支架 三脚架 直播",
    "手机平板支架 铝合金",
    "手机指环支架 磁吸",
    "桌面手机支架 折叠",
    "手机支架 床头 懒人",
    "平板支架 旋转",
    "magsafe 磁吸 车载",
]

session = Sync1688Session()
session.start()

all_products = []
seen = set()

for kw in keywords:
    log(f"=== 搜索: {kw} ===")
    try:
        results = session.search_by_text(kw)
        if not results: 
            log("  无结果")
            continue
        for item in results[:6]:
            data = item.get("data",{})
            if not data or not data.get("title"): continue
            title = re.sub(r'<[^>]+>','',data.get("title","")).strip()
            oid = str(data.get("offerId",""))
            if not title or oid in seen: continue
            seen.add(oid)
            
            pi = data.get("priceInfo",{})
            ps = pi.get("price","0") if isinstance(pi,dict) else str(pi)
            nums = re.findall(r'[\d.]+',ps)
            price = float(nums[0]) if nums else 0
            
            img = data.get("offerPicUrl","") or data.get("odPicUrl","")
            sales = data.get("bookedCount",0) or 0
            # bookedCount 可能是 {"text":...} 形式
            if isinstance(sales,dict): sales = 0
            
            all_products.append({
                "offer_id": oid,
                "title": title,
                "price": price,
                "image": img,
                "sales": int(sales) if isinstance(sales,int) else 0,
                "url": data.get("linkUrl","") or f"https://detail.1688.com/offer/{oid}.html",
                "kw": kw,
            })
            log(f"  [{len(all_products):2d}] ¥{price:>5.1f} | {title[:45]}")
    except Exception as e:
        log(f"  出错: {e}")
    time.sleep(1)

session.close()
log(f"\n共采集 {len(all_products)} 个品(去重后)")

# === 白底检测 ===
log("\n=== 白底/抠图检测 ===")
for p in all_products:
    if not p["image"]:
        p["white_bg"] = False
        p["white_ratio"] = 0
        continue
    ok, ratio = analyze_image_white(p["image"], p["offer_id"])
    p["white_bg"] = ok
    p["white_ratio"] = ratio
    flag = "✅白底" if ok else "❌非白底"
    log(f"  {flag} ¥{p['price']:>5.1f} {p['title'][:40]}")

# === 综合排序: 白底优先 + 价格合理 + 销量 + 标题特征 ===
log("\n=== 综合评分 ===")
def score(p):
    s = 50
    if p.get("white_bg"): s += 25
    if 15 <= p["price"] <= 80: s += 10
    elif p["price"] < 15: s += 3
    title = p["title"]
    for kw_pos in ["磁吸","magsafe","MagSafe","铝合金","折叠","旋转","无线充","升降"]:
        if kw_pos in title: s += 3
    if p["sales"] > 100: s += 8
    elif p["sales"] > 20: s += 4
    return min(s, 95)

for p in all_products:
    p["score"] = score(p)

all_products.sort(key=lambda x: (-x["score"], -p.get("white_ratio",0), x["price"]))

# === 输出 ===
log("\n" + "="*70)
log("TOP 20 推荐(白底优先)")
log("="*70)
for i,p in enumerate(all_products[:20],1):
    wb = "🟩" if p.get("white_bg") else "⬜"
    log(f"{i:2d}. {wb} 分{p['score']:2d} ¥{p['price']:>5.1f} 销量{p['sales']:>4d} {p['title'][:45]}")

# 保存结果
report = {
    "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
    "total": len(all_products),
    "white_bg_count": sum(1 for p in all_products if p.get("white_bg")),
    "products": all_products
}
report_path = Path("data/reports/phone_stand_research.json")
report_path.parent.mkdir(parents=True, exist_ok=True)
report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
log(f"\n✅ 调研报告已保存: {report_path}")