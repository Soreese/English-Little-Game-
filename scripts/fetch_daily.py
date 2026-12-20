import html
import json
import os
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

FEEDS = [
    {"name": "The Tim Ferriss Show", "type": "spoken", "url": "https://rss.art19.com/tim-ferriss-show", "max": 2},
    {"name": "Freakonomics Radio", "type": "spoken", "url": "https://feeds.simplecast.com/Y8lFbOT4", "max": 2},
    {"name": "This American Life", "type": "spoken", "url": "https://www.thisamericanlife.org/podcast/rss.xml", "max": 2},
    {"name": "NPR", "type": "spoken", "url": "https://feeds.npr.org/1001/rss.xml", "max": 2},
    {"name": "Huberman Lab", "type": "spoken", "url": "https://feeds.megaphone.fm/hubermanlab", "max": 2},
    {"name": "The Guardian Opinion", "type": "written", "url": "https://www.theguardian.com/commentisfree/rss", "max": 2},
    {"name": "The Atlantic", "type": "written", "url": "https://www.theatlantic.com/feed/all/", "max": 2},
    {"name": "The Economist", "type": "written", "url": "https://www.economist.com/leaders/rss.xml", "max": 2},
]

def clean_text(raw: str) -> str:
    if not raw:
        return ""
    text = html.unescape(raw)
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", text).strip()

def valid_url(url: str) -> str:
    u = (url or "").strip()
    return u if u.startswith("http://") or u.startswith("https://") else ""

def normalize_phrase(expr: str) -> str:
    s = re.sub(r"\([^)]*\)", " ", expr)
    s = re.sub(r"\b(someone|somebody|something|somewhere)\b", " ", s, flags=re.I)
    return re.sub(r"\s+", " ", s).strip() or expr

def build_query_links(expr: str):
    core = normalize_phrase(expr)
    q_core = urllib.parse.quote(core)
    short_core = urllib.parse.quote(" ".join(core.split()[:5]))
    q_full = urllib.parse.quote(expr)
    return {
        "youglish": f"https://youglish.com/pronounce/{q_core}/english",
        "playphrase": f"https://www.playphrase.me/#/search?q={short_core}",
        "google": f"https://www.google.com/search?q={q_full}%20%E7%94%A8%E6%B3%95",
    }

def extract_audio(node):
    enc = node.find("enclosure")
    if enc is not None:
        return valid_url(enc.attrib.get("url", ""))
    return ""

def fetch_rss_entries():
    entries = []
    for cfg in FEEDS:
        try:
            req = urllib.request.Request(
                cfg["url"],
                headers={"User-Agent": "Mozilla/5.0 (compatible; EnglishLittleGame/4.0)"},
            )
            with urllib.request.urlopen(req, timeout=12) as resp:
                root = ET.fromstring(resp.read())
            for node in root.findall(".//item")[: cfg["max"]]:
                title = clean_text(node.findtext("title", ""))
                desc = clean_text(node.findtext("description", ""))[:500]
                link = valid_url(clean_text(node.findtext("link", ""))) or valid_url(clean_text(node.findtext("guid", "")))
                audio = extract_audio(node)
                if title or desc:
                    entries.append({
                        "source": cfg["name"],
                        "type": cfg["type"],
                        "title": title,
                        "text": desc,
                        "sourceUrl": link,
                        "audioUrl": audio,
                    })
        except Exception as e:
            print(f"[WARN] Skip {cfg['name']}: {e}")
    return entries

def load_recent_expressions(days_limit=30):
    used = set()
    if not os.path.isdir("data"):
        return used
    files = sorted(
        [f for f in os.listdir("data") if re.match(r"^\d{4}-\d{2}-\d{2}\.json$", f)],
        reverse=True,
    )[:days_limit]
    for fn in files:
        try:
            with open(os.path.join("data", fn), "r", encoding="utf-8") as f:
                data = json.load(f)
            for it in data.get("items", []):
                expr = it.get("expression", "").strip().lower()
                if expr:
                    used.add(expr)
        except Exception:
            pass
    return used

def call_llm(entries, recent_used):
    api_key = os.environ.get("LLM_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("Missing LLM_API_KEY secret.")
    model = (os.environ.get("LLM_MODEL") or "gemini-3.5-flash-lite").strip()

    context_lines = []
    for i, e in enumerate(entries, 1):
        context_lines.append(
            f"[{i}] type={e['type']} | source={e['source']} | title={e['title']} | text={e['text']}"
        )
    avoid_list = ", ".join(sorted(list(recent_used))[:60])

    prompt = f"""你是一位严格的英语教学编辑。下面是从热门播客和外刊 RSS 抓取的真实素材（编号 [1]~[{len(entries)}]）。
请从中挑选出 **8 到 12 条** 高质量英文表达（口语 spoken 和书面 written 都要有），**绝对不要**把整期节目标题当成表达！

优先挑选：习语、短语动词、地道搭配、句式框架（如 so much for X, not so much X as Y, to say nothing of, if anything, for all X）、话语标记。
避免重复这些近期已发过的表达：{avoid_list or '无'}

每条必须返回以下字段的 JSON 数组（只输出合法 JSON 对象 {{"items": [...]}}，不要 markdown 代码块）：
- sourceIndex: 对应素材编号整数 (1~{len(entries)})
- expression: 精炼的英文表达/搭配/句式
- type: "spoken" 或 "written"
- quote: 从对应素材 text/title 中逐字摘录的原句片段
- definition: 一句简短的斜体风格英文释义
- tip: 一两句中文讲解（解释字面含义与地道用法）
- usage: 一句中文说明使用场景
- synonyms: 1~3个近义英文说法，用 " · " 分隔（不确定就留空字符串）
- dictExample: 词典未核对时请留空字符串 "词典未单独收录"，不要编造权威词典例句

素材如下：
""" + "\n".join(context_lines)

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
    body = json.dumps({
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.4,
            "responseMimeType": "application/json",
        },
    }).encode("utf-8")

    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            res_json = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        err_body = e.read().decode("utf-8", errors="replace")
        print(f"[ERROR] Gemini API HTTP {e.code} | model={model}")
        print(f"[ERROR] Response: {err_body}")
        raise

    content = res_json["candidates"][0]["content"]["parts"][0]["text"]
    parsed = json.loads(content)
    return parsed.get("items", [])

def main():
    entries = fetch_rss_entries()
    if not entries:
        raise RuntimeError("No RSS entries fetched.")

    recent_used = load_recent_expressions()
    raw_items = call_llm(entries, recent_used)

    items = []
    seen = set()
    for raw in raw_items:
        expr = (raw.get("expression") or "").strip()
        if not expr or expr.lower() in seen or expr.lower() in recent_used:
            continue
        seen.add(expr.lower())

        idx = raw.get("sourceIndex")
        ent = entries[idx - 1] if isinstance(idx, int) and 1 <= idx <= len(entries) else entries[0]

        items.append({
            "expression": expr,
            "type": raw.get("type") if raw.get("type") in ("spoken", "written") else ent["type"],
            "source": ent["source"],
            "sourceUrl": ent["sourceUrl"],
            "audioUrl": ent["audioUrl"],
            "quote": (raw.get("quote") or ent["text"] or ent["title"]).strip(),
            "definition": (raw.get("definition") or "").strip(),
            "tip": (raw.get("tip") or "").strip(),
            "usage": (raw.get("usage") or "").strip(),
            "synonyms": (raw.get("synonyms") or "").strip(),
            "dictExample": (raw.get("dictExample") or "词典未单独收录").strip(),
            "dictUrl": "",
            **build_query_links(expr),
        })

    if not items:
        raise RuntimeError("LLM returned no valid new expressions.")

    now = datetime.now(timezone.utc)
    today = now.strftime("%Y-%m-%d")
    os.makedirs("data", exist_ok=True)
    payload = {
        "date": today,
        "updatedAt": now.strftime("%Y-%m-%d %H:%M UTC"),
        "items": items,
    }
    with open("data/latest.json", "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    with open(f"data/{today}.json", "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    dates = sorted(
        {fn[:-5] for fn in os.listdir("data") if re.match(r"^\d{4}-\d{2}-\d{2}\.json$", fn)},
        reverse=True,
    )
    with open("data/index.json", "w", encoding="utf-8") as f:
        json.dump({"dates": dates}, f, ensure_ascii=False, indent=2)

    print(f"Successfully generated {len(items)} items for {today}")

if __name__ == "__main__":
    main()
