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
        "google": f"https://www.google.com/search?q={q}%20%E7%94%A8%E6%B3%95",
    }

def fetch_rss(feed_cfg):
    req = urllib.request.Request(
        feed_cfg["url"],
        headers={"User-Agent": "Mozilla/5.0 (compatible; EnglishLittleGame/1.0)"},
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
                link_el = entry.find("atom:link", ns)
                link = link_el.attrib.get("href", "") if link_el is not None else ""
                summary = entry.findtext("atom:summary", "", ns) or entry.findtext("atom:content", "", ns)
                if not title:
                    continue
                items.append({
                    "expression": title,
                    "type": feed_cfg["type"],
                    "source": feed_cfg["name"],
                    "sourceUrl": link,
                    "quote": extract_snippet(summary),
                    "definition": "",
                    "tip": "",
                    "usage": "",
                    "dictExample": "",
                    **build_query_links(title),
                })
            return items

        for node in channel_items[: feed_cfg["max"]]:
            title = clean_text(node.findtext("title", ""))
            link = clean_text(node.findtext("link", ""))
            desc = node.findtext("description", "")
            if not title:
                continue
            items.append({
                "expression": title,
                "type": feed_cfg["type"],
                "source": feed_cfg["name"],
                "sourceUrl": link,
                "quote": extract_snippet(desc),
                "definition": "",
                "tip": "",
                "usage": "",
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

    os.makedirs("data", exist_ok=True)
    payload = {
        "updatedAt": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "items": all_items,
    }
    with open("data/latest.json", "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    print(f"Saved {len(all_items)} items to data/latest.json")

if __name__ == "__main__":
    main()
