import json
import os
import re
import html
import urllib.request
import urllib.parse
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
    {"name": "The Economist", "type": "written", "url": "https://www.economist.com/leaders/rss.xml", "max": 2},
]

def clean_text(raw: str) -> str:
    if not raw:
        return ""
    text = html.unescape(raw)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text

def valid_url(url: str) -> str:
    if not url:
        return ""
    u = url.strip()
    return u if u.startswith("http://") or u.startswith("https://") else ""

def extract_snippet(desc: str, max_len: int = 240) -> str:
    text = clean_text(desc)
    if not text or len(text) <= max_len:
        return text
    cut = text[:max_len]
    m = re.search(r"[.!?](?!.*[.!?])", cut)
    return cut[:m.end()].strip() if m and m.start() > 80 else cut.rsplit(" ", 1)[0] + "..."

def build_query_links(expr: str):
    q = urllib.parse.quote(expr)
    short_q = urllib.parse.quote(" ".join(expr.split()[:5]))
    return {
        "youglish": f"https://youglish.com/pronounce/{q}/english",
        "playphrase": f"https://www.playphrase.me/#/search?q={short_q}",
        "google": f"https://www.google.com/search?q={q}%20%E8%AE%B2%E8%A7%A3",
    }

def extract_audio(node, ns=None):
    if ns:
        for link_el in node.findall("atom:link", ns):
            rel = link_el.attrib.get("rel", "")
            ltype = link_el.attrib.get("type", "")
            if rel == "enclosure" or ltype.startswith("audio/"):
                return valid_url(link_el.attrib.get("href", ""))
    enc = node.find("enclosure")
    if enc is not None:
        return valid_url(enc.attrib.get("url", ""))
    return ""

def fetch_rss(feed_cfg):
    req = urllib.request.Request(
        feed_cfg["url"],
        headers={"User-Agent": "Mozilla/5.0 (compatible; EnglishLittleGame/2.0)"},
    )
    items = []
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            xml_bytes = resp.read()
        root = ET.fromstring(xml_bytes)
        channel_items = root.findall(".//item")
        if not channel_items:
            ns = {"atom": "http://www.w3.org/2005/Atom"}
            for entry in root.findall(".//atom:entry", ns)[: feed_cfg["max"]]:
                title = clean_text(entry.findtext("atom:title", "", ns))
                link = ""
                for link_el in entry.findall("atom:link", ns):
                    rel = link_el.attrib.get("rel", "alternate")
                    if rel == "alternate":
                        link = valid_url(link_el.attrib.get("href", ""))
                        if link:
                            break
                summary = entry.findtext("atom:summary", "", ns) or entry.findtext("atom:content", "", ns)
                audio = extract_audio(entry, ns)
                if not title:
                    continue
                items.append({
                    "expression": title,
                    "type": feed_cfg["type"],
                    "source": feed_cfg["name"],
                    "sourceUrl": link,
                    "audioUrl": audio,
                    "quote": extract_snippet(summary),
                    "definition": "",
                    "tip": "",
                    "usage": "",
                    "synonyms": "",
                    "dictExample": "",
                    **build_query_links(title),
                })
            return items

        for node in channel_items[: feed_cfg["max"]]:
            title = clean_text(node.findtext("title", ""))
            link = valid_url(clean_text(node.findtext("link", "")))
            if not link:
                guid = clean_text(node.findtext("guid", ""))
                link = valid_url(guid)
            desc = node.findtext("description", "")
            audio = extract_audio(node)
            if not title:
                continue
            items.append({
                "expression": title,
                "type": feed_cfg["type"],
                "source": feed_cfg["name"],
                "sourceUrl": link,
                "audioUrl": audio,
                "quote": extract_snippet(desc),
                "definition": "",
                "tip": "",
                "usage": "",
                "synonyms": "",
                "dictExample": "",
                **build_query_links(title),
            })
    except Exception as e:
        print(f"[WARN] Failed to fetch {feed_cfg['name']}: {e}")
    return items

def main():
    all_items = []
    seen = set()
    for cfg in FEEDS:
        for it in fetch_rss(cfg):
            key = it["expression"].lower()
            if key in seen:
                continue
            seen.add(key)
            all_items.append(it)

    now = datetime.now(timezone.utc)
    today = now.strftime("%Y-%m-%d")
    os.makedirs("data", exist_ok=True)
    payload = {
        "date": today,
        "updatedAt": now.strftime("%Y-%m-%d %H:%M UTC"),
        "items": all_items,
    }
    with open("data/latest.json", "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    with open(f"data/{today}.json", "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    dates = sorted(
        {
            fn[:-5]
            for fn in os.listdir("data")
            if re.match(r"^\d{4}-\d{2}-\d{2}\.json$", fn)
        },
        reverse=True,
    )
    with open("data/index.json", "w", encoding="utf-8") as f:
        json.dump({"dates": dates}, f, ensure_ascii=False, indent=2)

    print(f"Saved {len(all_items)} items for {today} (total dates: {len(dates)})")

if __name__ == "__main__":
    main()
