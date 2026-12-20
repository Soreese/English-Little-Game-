import html
import json
import os
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

FEEDS = [
    {"name": "The Tim Ferriss Show", "type": "spoken", "url": "https://rss.art19.com/tim-ferriss-show", "max": 3},
    {"name": "Freakonomics Radio", "type": "spoken", "url": "https://feeds.simplecast.com/Y8lFbOT4", "max": 3},
    {"name": "This American Life", "type": "spoken", "url": "https://www.thisamericanlife.org/podcast/rss.xml", "max": 3},
    {"name": "NPR", "type": "spoken", "url": "https://feeds.npr.org/1001/rss.xml", "max": 3},
    {"name": "Huberman Lab", "type": "spoken", "url": "https://feeds.megaphone.fm/hubermanlab", "max": 2},
    {"name": "The Guardian Opinion", "type": "written", "url": "https://www.theguardian.com/commentisfree/rss", "max": 3},
    {"name": "The Atlantic", "type": "written", "url": "https://www.theatlantic.com/feed/all/", "max": 3},
    {"name": "The Economist", "type": "written", "url": "https://www.economist.com/leaders/rss.xml", "max": 3},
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
    s = re.sub(r"\b(someone|somebody|something|somewhere|X|Y)\b", " ", s, flags=re.I)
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

def fetch_mw_entry(expr: str):
    """通过 Merriam-Webster Learner's API 抓取真实短例句；未配置 Key 或未收录时诚实留空。"""
    core = normalize_phrase(expr)
    slug = urllib.parse.quote(core.lower().strip())
    mw_url = f"https://www.merriam-webster.com/dictionary/{slug}"
    api_key = os.environ.get("MW_API_KEY", "").strip()
    if not api_key:
        return mw_url, ""
    api_url = (
        f"https://www.dictionaryapi.com/api/v3/references/learners/json/"
        f"{slug}?key={urllib.parse.quote(api_key)}"
    )
    try:
        req = urllib.request.Request(api_url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=8) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        if isinstance(payload, list) and payload and isinstance(payload[0], dict):
            raw_dump = json.dumps(payload[0], ensure_ascii=False)
            m = re.search(r'"t"\s*:\s*"([^"]+)"', raw_dump)
            if m:
                ex = clean_text(re.sub(r"\{[^}]*\}", " ", m.group(1)))
                if len(ex.split()) >= 4:
                    return mw_url, ex
    except Exception:
        pass
    return mw_url, ""

def gemini_request(prompt: str, api_key: str, model: str, json_mode: bool = True) -> str:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
    gen_cfg = {"temperature": 0.4}
    if json_mode:
        gen_cfg["responseMimeType"] = "application/json"
    body = json.dumps({
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": gen_cfg,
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
    return res_json["candidates"][0]["content"]["parts"][0]["text"]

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
                headers={"User-Agent": "Mozilla/5.0 (compatible; EnglishLittleGame/4.2)"},
            )
            with urllib.request.urlopen(req, timeout=12) as resp:
                root = ET.fromstring(resp.read())
            for node in root.findall(".//item")[: cfg["max"]]:
                title = clean_text(node.findtext("title", ""))
                desc = clean_text(node.findtext("description", ""))[:600]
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

def translate_mw_examples(items, api_key: str, model: str):
    """抓到真实 Merriam-Webster 例句就只做翻译；没抓到的短语让 Gemini 补一条地道例句+中文，直接显示在网页上。"""
    mw_targets = [(i, it["_mw_en"]) for i, it in enumerate(items) if it.get("_mw_en")]
    if mw_targets:
        lines = [f"[{idx}] {sent}" for idx, sent in mw_targets]
        prompt = (
            "请把下面每条英文词典例句翻译成自然流畅的简体中文，严格按 JSON 对象返回 "
            '{"translations": {"编号字符串": "中文翻译"}}，不要改写英文，不要添加多余解释。\n'
            + "\n".join(lines)
        )
        try:
            raw = gemini_request(prompt, api_key, model, json_mode=True)
            trans_map = json.loads(raw).get("translations", {})
            for idx, sent in mw_targets:
                zh = (trans_map.get(str(idx)) or "").strip()
                if zh:
                    items[idx]["dictExample"] = f"{sent} {zh} — Merriam-Webster · AI 译"
                else:
                    items[idx]["dictExample"] = f"{sent} — Merriam-Webster"
        except Exception as e:
            print(f"[WARN] Translation skipped: {e}")
            for idx, sent in mw_targets:
                items[idx]["dictExample"] = f"{sent} — Merriam-Webster"

    # 词典没收录的短语：由 Gemini 直接补一条简短自然例句 + 中文，避免只能跳外链
    missing_targets = [(i, it["expression"]) for i, it in enumerate(items) if not it.get("_mw_en")]
    if missing_targets:
        lines = [f"[{idx}] {expr}" for idx, expr in missing_targets]
        prompt = (
            "下面这些英文短语/句式在词典里未单独收录。请为每条写 1 个简短、地道、日常的英文例句并附简体中文翻译。"
            '严格按 JSON 对象返回 {"examples": {"编号字符串": {"en": "英文例句", "zh": "中文翻译"}}}。\n'
            + "\n".join(lines)
        )
        try:
            raw = gemini_request(prompt, api_key, model, json_mode=True)
            ex_map = json.loads(raw).get("examples", {})
            for idx, _ in missing_targets:
                pair = ex_map.get(str(idx)) or {}
                en = (pair.get("en") or "").strip()
                zh = (pair.get("zh") or "").strip()
                if en:
                    items[idx]["dictExample"] = f"{en} {zh} — AI 补充例句" if zh else f"{en} — AI 补充例句"
        except Exception as e:
            print(f"[WARN] Fallback example skipped: {e}")

def main():
    api_key = os.environ.get("LLM_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("Missing LLM_API_KEY secret.")
    model = (os.environ.get("LLM_MODEL") or "gemini-3.5-flash-lite").strip().removeprefix("models/")

    entries = fetch_rss_entries()
    if not entries:
        raise RuntimeError("No RSS entries fetched.")

    recent_used = load_recent_expressions()
    context_lines = [
        f"[{i}] type={e['type']} | source={e['source']} | title={e['title']} | text={e['text']}"
        for i, e in enumerate(entries, 1)
    ]
    avoid_list = ", ".join(sorted(list(recent_used))[:60])

    prompt = f"""你是一位严格的英语教学编辑。下面是从热门播客和外刊 RSS 抓取的真实素材（编号 [1]~[{len(entries)}]）。
请从中**严格挑选出 12 到 15 条**高质量英文表达（口语 spoken 和书面 written 大致各半），**绝对不要**把整期节目标题当成表达！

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

素材如下：
""" + "\n".join(context_lines)

    raw_text = gemini_request(prompt, api_key, model, json_mode=True)
    raw_items = json.loads(raw_text).get("items", [])

    items = []
    seen = set()
    for raw in raw_items:
        expr = (raw.get("expression") or "").strip()
        if not expr or expr.lower() in seen or expr.lower() in recent_used:
            continue
        seen.add(expr.lower())

        idx = raw.get("sourceIndex")
        ent = entries[idx - 1] if isinstance(idx, int) and 1 <= idx <= len(entries) else entries[0]

        mw_url, mw_ex = fetch_mw_entry(expr)
        items.append({
            "expression": expr,
            "type": raw.get("type") if raw.get("type") in ("spoken", "written") else ent["type"],
            "source": ent["source"],
            "sourceUrl": ent["sourceUrl"],
            "audioUrl": ent["audioUrl"],
            # 预留动态时间戳字段；RSS 无时间轴时留空，绝不编造
            "audioStart": None,
            "audioEnd": None,
            "quote": (raw.get("quote") or ent["text"] or ent["title"]).strip(),
            "definition": (raw.get("definition") or "").strip(),
            "tip": (raw.get("tip") or "").strip(),
            "usage": (raw.get("usage") or "").strip(),
            "synonyms": (raw.get("synonyms") or "").strip(),
            "dictExample": "词典未单独收录",
            "dictUrl": mw_url,
            "_mw_en": mw_ex,
            **build_query_links(expr),
        })

    if not items:
        raise RuntimeError("LLM returned no valid new expressions.")

    translate_mw_examples(items, api_key, model)
    for it in items:
        it.pop("_mw_en", None)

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
