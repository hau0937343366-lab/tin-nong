import json, os, re, urllib.request, urllib.parse, xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta

# Muốn đổi chủ đề: sửa từ khóa ở đây. Số cuối = lấy tin trong bao nhiêu ngày.
TOPICS = {
 "Trụ sạc, xe điện": [
  ("Chính sách, tiêu chuẩn", '"trạm sạc" (quy chuẩn OR tiêu chuẩn OR nghị định OR thông tư)', 7),
  ("Công nghệ sạc", '"sạc nhanh" xe điện OR OCPP', 7),
  ("Thị trường, trạm sạc", '"trạm sạc" OR "ô tô điện" VinFast OR V-Green', 2),
  ("Thế giới", '"EV charging" OR "electric vehicle"', 1)],
 "Tài chính": [
  ("Giá vàng", '"giá vàng"', 1),
  ("Bất động sản", '"bất động sản"', 1)],
 "Công nghệ, giải trí": [
  ("AI", '"trí tuệ nhân tạo" OR ChatGPT OR Claude OR Gemini', 1),
  ("Công nghệ mới", 'công nghệ mới ra mắt', 1),
  ("Giải trí", 'giải trí showbiz phim nhạc', 1)],
}

# Chỉ nhận tin từ các nguồn này (báo chính thống, cơ quan nhà nước, hãng tin lớn). Muốn thêm/bớt nguồn thì sửa ở đây.
TRUSTED = """baochinhphu.vn nhandan.vn vov.vn vtv.vn vnexpress.net tuoitre.vn thanhnien.vn dantri.com.vn vietnamnet.vn
laodong.vn tienphong.vn zingnews.vn vneconomy.vn cafef.vn congthuong.vn moit.gov.vn mt.gov.vn tinnhanhchungkhoan.vn
nhipcaudautu.vn baodautu.vn thesaigontimes.vn tapchicongthuong.vn tinhte.vn ictnews.vn
reuters.com bloomberg.com bbc.com cnbc.com apnews.com techcrunch.com theverge.com wired.com electrek.co insideevs.com""".split()

def trusted(item):
    src = item.find("source")
    host = urllib.parse.urlparse(src.get("url", "") if src is not None else "").hostname or ""
    host = host.removeprefix("www.")
    return any(host == d or host.endswith("." + d) for d in TRUSTED)

def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    return urllib.request.urlopen(req, timeout=30).read()

def news(q, days, en=False):
    loc = "hl=en-US&gl=US&ceid=US:en" if en else "hl=vi&gl=VN&ceid=VN:vi"
    xml = get(f"https://news.google.com/rss/search?q={urllib.parse.quote(f'{q} when:{days}d')}&{loc}")
    out, seen = [], []
    for it in ET.fromstring(xml).iter("item"):
        if not trusted(it): continue
        src = it.findtext("source", "")
        title = it.findtext("title", "").removesuffix(" - " + src)
        words = set(re.findall(r"\w+", title.lower()))
        if any(len(words & s) > 0.6 * len(words) for s in seen):
            continue  # bỏ tin trùng
        seen.append(words)
        out.append({"t": title, "u": it.findtext("link"), "s": src, "d": it.findtext("pubDate")})
        if len(out) == 5: break
    return out

def gold():
    raw = json.loads(get("http://api.btmc.vn/api/BTMCAPI/getpricebtmc?key=3kd8ub1llcg9t45hnoh8hmn7t5kc2v"))
    rows = {}
    for x in raw["DataList"]["Data"]:
        i = x["@row"]
        name, time = x[f"@n_{i}"], x[f"@d_{i}"]
        key = datetime.strptime(time, "%d/%m/%Y %H:%M")
        if ("SJC" in name or "NHẪN" in name.upper()) and (name not in rows or key > rows[name][0]):
            rows[name] = (key, {"n": name, "mua": int(x[f"@pb_{i}"]) * 10, "ban": int(x[f"@ps_{i}"]) * 10})
    return [r[1] for r in rows.values()][:4]

def world():
    usd = json.loads(get("https://api.gold-api.com/price/XAU"))["price"]
    rate = json.loads(get("https://open.er-api.com/v6/latest/USD"))["rates"]["VND"]
    return {"usd": usd, "vnd": round(usd * rate * 37.5 / 31.1035)}  # quy đổi ra 1 lượng

def ai(topics):
    secs = [s for v in topics.values() for s in v if s["items"]]
    prompt = ("Dựa CHỈ vào các tiêu đề tin dưới đây, mỗi mục viết 2 câu tiếng Việt ngắn, dễ hiểu, nêu điểm nổi bật. "
              "Không thêm chi tiết hay số liệu không có trong tiêu đề. Trả về JSON {tên mục: tóm tắt}.\n"
              + json.dumps({s["name"]: [i["t"] for i in s["items"]] for s in secs}, ensure_ascii=False))
    req = urllib.request.Request(
        "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash-lite:generateContent",
        json.dumps({"contents": [{"parts": [{"text": prompt}]}],
                    "generationConfig": {"responseMimeType": "application/json"}}).encode(),
        {"Content-Type": "application/json", "x-goog-api-key": os.environ["GEMINI_API_KEY"]})
    res = json.loads(urllib.request.urlopen(req, timeout=60).read())
    out = json.loads(res["candidates"][0]["content"]["parts"][0]["text"])
    for s in secs: s["sum"] = out.get(s["name"], "")

def safe(f, *a):
    try: return f(*a)
    except Exception as e:
        print("Lỗi:", f.__name__, e); return None

if __name__ == "__main__":
    data = {"time": datetime.now(timezone(timedelta(hours=7))).strftime("%H:%M %d/%m/%Y"),
            "gold": safe(gold), "world": safe(world),
            "topics": {k: [{"name": n, "items": safe(news, q, d, n == "Thế giới") or []} for n, q, d in v]
                       for k, v in TOPICS.items()}}
    if not any(s["items"] for v in data["topics"].values() for s in v):
        raise SystemExit("Không lấy được tin nào, giữ bản cũ")
    safe(ai, data["topics"])
    json.dump(data, open("data.json", "w"), ensure_ascii=False)
