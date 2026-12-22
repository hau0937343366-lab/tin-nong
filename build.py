import json, os, re, html, urllib.request, urllib.parse, xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime

VN = timezone(timedelta(hours=7))
V, T, D, TN = "https://vnexpress.net/rss/", "https://tuoitre.vn/rss/", "https://dantri.com.vn/rss/", "https://thanhnien.vn/rss/"
NAMES = {"vnexpress.net": "VnExpress", "tuoitre.vn": "Tuổi Trẻ", "dantri.com.vn": "Dân trí", "thanhnien.vn": "Thanh Niên"}
XE = [V+"oto-xe-may.rss", T+"xe.rss", D+"o-to-xe-may.rss", TN+"xe.rss"]
KT = [V+"kinh-doanh.rss", T+"kinh-doanh.rss", D+"kinh-doanh.rss", TN+"kinh-te.rss"]
BDS = [D+"bat-dong-san.rss", V+"bat-dong-san.rss", T+"kinh-doanh.rss"]
CN = [V+"so-hoa.rss", T+"nhip-song-so.rss", D+"suc-manh-so.rss", TN+"cong-nghe-game.rss"]
GT = [V+"giai-tri.rss", T+"giai-tri.rss", D+"giai-tri.rss", TN+"giai-tri.rss"]
I = lambda x: f"(?i:{x})"
POL = "quy chuẩn|tiêu chuẩn|quy định|nghị định|thông tư|chính sách|luật"

# (tên mục, truy vấn Google News, số ngày, báo qua RSS trực tiếp, regex lọc bài RSS)
TOPICS = {
 "Trụ sạc, xe điện": [
  ("Chính sách, tiêu chuẩn", f'"trạm sạc" ({POL.replace("|"," OR ")})', 7, XE, I(f"({POL}).*sạc|sạc.*({POL})")),
  ("Công nghệ sạc", '"sạc nhanh" xe điện OR OCPP', 7, XE, I("sạc nhanh|OCPP|công nghệ sạc|sạc không dây|pin")),
  ("Thị trường, trạm sạc", '"trạm sạc" OR "ô tô điện" VinFast OR V-Green', 2, XE, I("trạm sạc|trụ sạc|xe điện|ô tô điện|VinFast|V-Green")),
  ("Thế giới", '"EV charging" OR "electric vehicle"', 1, [], None)],
 "Tài chính": [
  ("Giá vàng", '"giá vàng"', 1, KT, I("giá vàng|vàng miếng|vàng nhẫn|SJC")),
  ("Bất động sản", '"bất động sản"', 1, BDS, I("bất động sản|nhà đất|chung cư|đất nền|căn hộ"))],
 "Công nghệ, giải trí": [
  ("AI", '"trí tuệ nhân tạo" OR ChatGPT OR Gemini', 1, CN, r"\bAI\b|" + I("trí tuệ nhân tạo|ChatGPT|Gemini|Claude|OpenAI")),
  ("Công nghệ mới", 'công nghệ mới ra mắt', 1, CN, None),
  ("Giải trí", 'giải trí showbiz phim nhạc', 1, GT, None)],
}

# Chỉ nhận tin Google News từ các nguồn này. Muốn thêm/bớt nguồn thì sửa ở đây.
TRUSTED = """baochinhphu.vn nhandan.vn vov.vn vtv.vn vnexpress.net tuoitre.vn thanhnien.vn dantri.com.vn vietnamnet.vn
laodong.vn tienphong.vn zingnews.vn vneconomy.vn cafef.vn congthuong.vn moit.gov.vn mt.gov.vn tinnhanhchungkhoan.vn
nhipcaudautu.vn baodautu.vn thesaigontimes.vn tapchicongthuong.vn tinhte.vn ictnews.vn
reuters.com bloomberg.com bbc.com cnbc.com apnews.com techcrunch.com theverge.com wired.com electrek.co insideevs.com""".split()

def trusted(it):
    src = it.find("source")
    host = (urllib.parse.urlparse(src.get("url", "")).hostname or "").removeprefix("www.") if src is not None else ""
    return any(host == d or host.endswith("." + d) for d in TRUSTED)

def get(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=30).read()

def when(s):
    try:
        d = parsedate_to_datetime(s)
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except Exception:
        return datetime.now(timezone.utc)

def mk(t, u, s, d, img, desc):
    return {"t": t, "u": u, "s": s, "d": when(d), "img": (img or "").replace("http://", "https://") or None, "desc": desc}

def gnews(q, days, en):
    loc = "hl=en-US&gl=US&ceid=US:en" if en else "hl=vi&gl=VN&ceid=VN:vi"
    xml = get(f"https://news.google.com/rss/search?q={urllib.parse.quote(f'{q} when:{days}d')}&{loc}")
    out = []
    for it in ET.fromstring(xml).iter("item"):
        if not trusted(it): continue
        s = it.findtext("source", "")
        out.append(mk(it.findtext("title", "").removesuffix(" - " + s), it.findtext("link"), s, it.findtext("pubDate"), None, ""))
    return out

_feeds = {}
def feed(url):
    if url not in _feeds:
        host = urllib.parse.urlparse(url).hostname.removeprefix("www.")
        out = []
        for it in ET.fromstring(get(url)).iter("item"):
            raw = it.findtext("description") or ""
            img = next((e.get("url") for e in it if e.tag.split("}")[-1] in ("enclosure", "content", "thumbnail")
                        and e.get("url") and e.get("type", "image").startswith("image")), None)
            if not img:
                m = re.search(r'<img[^>]+src="([^"]+)"', raw); img = m and m.group(1)
            text = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", raw))).strip()[:400]
            out.append(mk(html.unescape(it.findtext("title", "")).strip(), it.findtext("link"), NAMES.get(host, host), it.findtext("pubDate"), img, text))
        _feeds[url] = out
    return _feeds[url]

def words(t): return {w for w in re.findall(r"\w+", t.lower()) if len(w) > 1}
def score(i): return 2 * bool(i["img"]) + bool(i["desc"])

def cluster(items):  # gộp tin trùng, xếp theo số báo đưa tin rồi đến độ mới
    groups = []
    for it in sorted(items, key=lambda x: x["d"], reverse=True):
        w = words(it["t"])
        for g in groups:
            if len(w & g["w"]) / max(1, len(w | g["w"])) > 0.4:
                g["srcs"].add(it["s"])
                if score(it) > score(g["rep"]): g["rep"] = it
                break
        else:
            groups.append({"w": w, "rep": it, "srcs": {it["s"]}})
    groups.sort(key=lambda g: (len(g["srcs"]), g["rep"]["d"]), reverse=True)
    return [dict(g["rep"], n=len(g["srcs"])) for g in groups]

def collect(q, days, feeds, rx, en):
    items = gnews(q, days, en)
    cut = datetime.now(timezone.utc) - timedelta(days=days)
    for f in feeds:
        for it in safe(feed, f) or []:
            if it["d"] >= cut and (not rx or re.search(rx, it["t"] + " " + it["desc"])): items.append(it)
    return cluster(items)[:5]

def gold():
    raw = json.loads(get("http://api.btmc.vn/api/BTMCAPI/getpricebtmc?key=3kd8ub1llcg9t45hnoh8hmn7t5kc2v"))
    rows = {}
    for x in raw["DataList"]["Data"]:
        i = x["@row"]; name = x[f"@n_{i}"]
        key = datetime.strptime(x[f"@d_{i}"], "%d/%m/%Y %H:%M")
        if ("SJC" in name or "NHẪN" in name.upper()) and (name not in rows or key > rows[name][0]):
            rows[name] = (key, {"n": name, "mua": int(x[f"@pb_{i}"]) * 10, "ban": int(x[f"@ps_{i}"]) * 10})
    return [r[1] for r in rows.values()][:4]

def world():
    usd = json.loads(get("https://api.gold-api.com/price/XAU"))["price"]
    rate = json.loads(get("https://open.er-api.com/v6/latest/USD"))["rates"]["VND"]
    return {"usd": usd, "vnd": round(usd * rate * 37.5 / 31.1035)}

def history(g):  # lịch sử giá lấy lại từ bản web đã đăng lần trước
    hist = []
    try:
        o, r = os.environ["GITHUB_REPOSITORY"].split("/")
        hist = json.loads(get(f"https://{o.lower()}.github.io/{r}/data.json")).get("hist", [])
    except Exception as e:
        print("Chưa có lịch sử cũ:", e)
    if g:
        row = next((x for x in g if "SJC" in x["n"]), g[0])
        today = datetime.now(VN).strftime("%Y-%m-%d")
        hist = [h for h in hist if h["d"] != today] + [{"d": today, "v": row["ban"], "n": row["n"]}]
    return hist[-30:]

PROMPT = """Bạn là biên tập viên tin tức. Dưới đây là các tin (tiêu đề và mô tả ngắn lấy từ báo). Trả về JSON:
{"digest":[{"ref":"<id>","text":"<ý ngắn dưới 20 từ>"}],
 "items":{"<id>":{"b":["gạch 1","gạch 2","gạch 3"],"f":["Nhãn: giá trị"]}},
 "kw":{"<tên mục>":["từ khóa 1","từ khóa 2"]}}
Quy tắc: digest gồm đúng 5 ý quan trọng nhất trong ngày, mỗi ý một tin khác nhau. Chỉ dùng thông tin có trong tiêu đề và mô tả, tuyệt đối không bịa số liệu. Mỗi gạch dưới 15 từ, bọc từ khóa quan trọng bằng ** **. Nếu mô tả trống chỉ viết 1 gạch từ tiêu đề. "f" chỉ ghi dữ kiện được nêu rõ (ngày áp dụng, số văn bản, mức giá, mức phạt), không có thì []. kw: 3 đến 5 từ khóa nóng mỗi mục.
Tin: """

def ai(topics):
    ids, sent = {}, {}
    for ti, secs in enumerate(topics.values()):
        for si, s in enumerate(secs):
            for k, it in enumerate(s["items"][:3]):
                i = f"t{ti}s{si}i{k}"; ids[i] = it
                sent[i] = {"muc": s["name"], "tieu_de": it["t"], "mo_ta": it["desc"]}
    body = {"contents": [{"parts": [{"text": PROMPT + json.dumps(sent, ensure_ascii=False)}]}],
            "generationConfig": {"responseMimeType": "application/json"}}
    req = urllib.request.Request("https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash-lite:generateContent",
        json.dumps(body).encode(), {"Content-Type": "application/json", "x-goog-api-key": os.environ["GEMINI_API_KEY"]})
    out = json.loads(json.loads(urllib.request.urlopen(req, timeout=90).read())["candidates"][0]["content"]["parts"][0]["text"])
    for i, v in out.get("items", {}).items():
        if i in ids: ids[i]["b"] = [str(x) for x in v.get("b", [])][:3]; ids[i]["f"] = [str(x) for x in v.get("f", [])][:3]
    for secs in topics.values():
        for s in secs: s["kw"] = out.get("kw", {}).get(s["name"], [])[:5]
    return [{"text": d["text"], "u": ids[d["ref"]]["u"], "s": ids[d["ref"]]["s"]} for d in out.get("digest", []) if d.get("ref") in ids][:5]

def safe(f, *a):
    try: return f(*a)
    except Exception as e:
        print("Lỗi:", f.__name__, a[:1], e); return None

if __name__ == "__main__":
    topics = {k: [{"name": n, "items": safe(collect, q, d, f, rx, n == "Thế giới") or []} for n, q, d, f, rx in v] for k, v in TOPICS.items()}
    if not any(s["items"] for v in topics.values() for s in v):
        raise SystemExit("Không lấy được tin nào, giữ bản cũ")
    g = safe(gold)
    digest = safe(ai, topics) or [{"text": s["items"][0]["t"], "u": s["items"][0]["u"], "s": s["items"][0]["s"]}
                                  for v in topics.values() for s in v if s["items"]][:5]
    for v in topics.values():
        for s in v:
            for it in s["items"]: it["d"] = it["d"].astimezone(timezone.utc).isoformat(); it.pop("desc", None)
    json.dump({"time": datetime.now(VN).strftime("%H:%M %d/%m/%Y"), "gold": g, "world": safe(world), "hist": history(g),
               "digest": digest, "topics": topics}, open("data.json", "w"), ensure_ascii=False)
