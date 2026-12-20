import html
import json
import os
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

FEEDS = [
    {"name": "Laugh But Not Least", "type": "spoken", "url": "https://feeds.buzzsprout.com/2341578.rss", "max": 2},
    {"name": "The Tim Ferriss Show", "type": "spoken", "url": "https://rss.art19.com/tim-ferriss-show", "max": 2},
    {"name": "Freakonomics Radio", "type": "spoken", "url": "https://feeds.simplecast.com/Y8lFbOT4", "max": 2},
    {"name": "This American Life", "type": "spoken", "url": "https://www.thisamericanlife.org/podcast/rss.xml", "max": 2},
    {"name": "NPR", "type": "spoken", "url": "https://feeds.npr.org/1001/rss.xml", "max": 2},
    {"name": "Huberman Lab", "type": "spoken", "url": "https://feeds.megaphone.fm/hubermanlab", "max": 2},
    {"name": "The Guardian Opinion", "type": "written", "url": "https://www.theguardian.com/commentisfree/rss", "max": 2},
    {"name": "The Atlantic", "type": "written", "url": "https://www.theatlantic.com/feed/all/", "max": 2},
    {"name": "The Economist", "type": "written", "url": "https://www.economist.com/leaders/rss.xml", "max": 2},
]

# 句式框架、习语与高频搭配词典（用于从真实文本中抽取 + 兜底）
CURATED_BANK = [
    {
        "expression": "preach to the choir",
        "type": "spoken",
        "source": "Laugh But Not Least",
        "quote": "You're preaching to the choir when you tell creators that consistency beats virality.",
        "definition": "to try to convince people who already agree with you",
        "tip": "字面是“向唱诗班布道”，用来吐槽对着已经赞同的人讲道理、做动员。",
        "usage": "在圈内聚会、团队复盘或和同频朋友聊观点时，顺口点出大家已经共识的事。",
        "synonyms": "singing to the choir · preaching to the converted",
        "dictExample": "Advocating for public transit at an urbanist meetup is preaching to the choir. (Merriam-Webster · 风格参考)",
        "dictUrl": "https://www.merriam-webster.com/dictionary/preach%20to%20the%20choir",
    },
    {
        "expression": "give it back to someone with interest",
        "type": "spoken",
        "source": "Curated Collocation",
        "quote": "When they pushed back hard in the Q&A, she gave it right back to them with interest.",
        "definition": "to repay criticism, trouble, or a blow even harder than received",
        "tip": "借用金融里的“带利息偿还”，强调加倍奉还、怼回去更有分量。",
        "usage": "辩论、谈判、职场交锋或体育对抗中，描述反击力度超过对方。",
        "synonyms": "pay someone back in kind · return the favor tenfold",
        "dictExample": "He waited all match for his chance and gave it back to them with interest. (搭配参考)",
        "dictUrl": "",
    },
    {
        "expression": "not so much X as Y",
        "type": "written",
        "source": "The Economist / Essays",
        "quote": "The slowdown is not so much a collapse in demand as a pause in capital spending.",
        "definition": "less X than Y; used to refine a claim rather than flatly deny X",
        "tip": "比直接说“不是 X，是 Y”更克制、更有论证层次，外刊社论高频框架。",
        "usage": "写评论、分析报告或做深度复盘时，用来纠偏常见误判。",
        "synonyms": "less X than Y · more Y than X",
        "dictExample": "Her objection was not so much to the goal as to the timeline. (Merriam-Webster · 风格参考)",
        "dictUrl": "https://www.merriam-webster.com/dictionary/not%20so%20much",
    },
    {
        "expression": "so much for X",
        "type": "spoken",
        "source": "This American Life",
        "quote": "The train was canceled and the hotel lost our booking—so much for a relaxing weekend.",
        "definition": "used to dismiss something as a failure or no longer worth discussing",
        "tip": "带一点无奈或自嘲的收尾句式，常接“计划/承诺/好运”落空的场景。",
        "usage": "事情突然翻车、预期落空时，用来干脆地划句号。",
        "synonyms": "forget about X · that settles X",
        "dictExample": "So much for his promise to arrive on time. (Merriam-Webster · 风格参考)",
        "dictUrl": "https://www.merriam-webster.com/dictionary/so%20much%20for",
    },
    {
        "expression": "to say nothing of",
        "type": "written",
        "source": "The Atlantic",
        "quote": "The commute drains two hours a day, to say nothing of the stress on weekends.",
        "definition": "without even mentioning (something even more significant or surprising)",
        "tip": "递进加强语气的书面/半正式短语，常放在句尾补最重的一击。",
        "usage": "列举成本、风险或优势时，顺带把最夸张的那一项压轴。",
        "synonyms": "not to mention · let alone",
        "dictExample": "It's too expensive for me, to say nothing of the maintenance costs. (搭配参考)",
        "dictUrl": "",
    },
    {
        "expression": "if anything",
        "type": "written",
        "source": "The Guardian Opinion",
        "quote": "The new policy didn't simplify compliance; if anything, it added another layer.",
        "definition": "used to suggest the opposite or a stronger version of what was just said",
        "tip": "非常实用的转折修正词，既能反转也能加码，比 however 更自然。",
        "usage": "否定前文的温和推测，或指出实际情况比表面更极端。",
        "synonyms": "on the contrary · if anything at all",
        "dictExample": "There was no sign of panic; if anything, people seemed calmer. (Merriam-Webster · 风格参考)",
        "dictUrl": "https://www.merriam-webster.com/dictionary/if%20anything",
    },
    {
        "expression": "for all X",
        "type": "written",
        "source": "NPR / Essays",
        "quote": "For all its ambition, the pilot program struggled to retain first-time users.",
        "definition": "in spite of X; despite having a particular quality",
        "tip": "相当于 despite + 名词短语，但更偏文学与评论质感。",
        "usage": "先肯定对方优点或声势，再转折指出短板。",
        "synonyms": "despite · notwithstanding",
        "dictExample": "For all his experience, he still missed the deadline. (搭配参考)",
        "dictUrl": "",
    },
    {
        "expression": "throw everything but the kitchen sink at something",
        "type": "spoken",
        "source": "The Tim Ferriss Show",
        "quote": "They threw everything but the kitchen sink at the launch, yet retention stayed flat.",
        "definition": "to use every possible resource or tactic to solve a problem",
        "tip": "夸张形容“能上的招全上了”，口语里有时会被顺口说成 in。",
        "usage": "复盘项目冲刺、备考或危机公关时形容全力以赴。",
        "synonyms": "pull out all the stops · leave no stone unturned",
        "dictExample": "We threw everything but the kitchen sink at the bug before release. (搭配参考)",
        "dictUrl": "",
    },
]

PATTERN_REGEXES = [
    r"\bnot so much .{1,40}? as .{1,40}?\b",
    r"\bso much for .{1,35}?\b",
    r"\bto say nothing of .{1,35}?\b",
    r"\bif anything\b",
    r"\bfor all (?:his|her|their|its|my|our|the) .{1,30}?\b",
    r"\bpreach(?:ing)? to the choir\b",
    r"\bpull(?:ing)? out all the stops\b",
    r"\bleave no stone unturned\b",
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

def normalize_query_phrase(expr: str) -> str:
    # 去掉括号内可选词和 someone/something，方便 YouGlish / PlayPhrase 命中真实片段
    s = re.sub(r"\([^)]*\)", " ", expr)
    s = re.sub(r"\b(someone|somebody|something|somewhere)\b", " ", s, flags=re.I)
    s = re.sub(r"\s+", " ", s).strip()
    return s or expr

def build_query_links(expr: str):
    core = normalize_query_phrase(expr)
    q_core = urllib.parse.quote(core)
    short_core = urllib.parse.quote(" ".join(core.split()[:5]))
    q_full = urllib.parse.quote(expr)
    return {
        "youglish": f"https://youglish.com/pronounce/{q_core}/english",
        "playphrase": f"https://www.playphrase.me/#/search?q={short_core}",
        "google": f"https://www.google.com/search?q={q_full}%20%E8%AE%B2%E8%A7%A3",
    }

def extract_snippet(desc: str, max_len: int = 240) -> str:
    text = clean_text(desc)
    if not text or len(text) <= max_len:
        return text
    cut = text[:max_len]
    m = re.search(r"[.!?](?!.*[.!?])", cut)
    return cut[:m.end()].strip() if m and m.start() > 80 else cut.rsplit(" ", 1)[0] + "..."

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

def fetch_rss_context(feed_cfg):
    req = urllib.request.Request(
        feed_cfg["url"],
        headers={"User-Agent": "Mozilla/5.0 (compatible; EnglishLittleGame/3.0)"},
    )
    entries = []
    try:
        with urllib.request.urlopen(req, timeout=12) as resp:
            xml_bytes = resp.read()
        root = ET.fromstring(xml_bytes)
        channel_items = root.findall(".//item")
        for node in channel_items[: feed_cfg["max"]]:
            title = clean_text(node.findtext("title", ""))
            link = valid_url(clean_text(node.findtext("link", ""))) or valid_url(clean_text(node.findtext("guid", "")))
            desc = extract_snippet(node.findtext("description", ""))
            audio = extract_audio(node)
            if title or desc:
                entries.append({
                    "source": feed_cfg["name"],
                    "type": feed_cfg["type"],
                    "title": title,
                    "quote": desc,
                    "sourceUrl": link,
                    "audioUrl": audio,
                })
    except Exception as e:
        print(f"[WARN] RSS skip {feed_cfg['name']}: {e}")
    return entries

def mine_expressions_from_entries(entries):
    mined = []
    seen = set()
    for ent in entries:
        blob = f"{ent['title']} {ent['quote']}"
        for pat in PATTERN_REGEXES:
            for m in re.finditer(pat, blob, flags=re.I):
                expr = re.sub(r"\s+", " ", m.group(0)).strip(" ,.;:-")
                key = expr.lower()
                if len(expr) < 6 or key in seen:
                    continue
                seen.add(key)
                mined.append({
                    "expression": expr,
                    "type": ent["type"],
                    "source": ent["source"],
                    "sourceUrl": ent["sourceUrl"],
                    "audioUrl": ent["audioUrl"],
                    "quote": ent["quote"] or ent["title"],
                    "definition": "Extracted from authentic feed context",
                    "tip": "从真实节目摘要中捕获的搭配/句式，建议结合下方原声与 YouGlish 核对语境。",
                    "usage": "适合在评论、复盘或深度对话中自然嵌入。",
                    "synonyms": "",
                    "dictExample": "",
                    "dictUrl": "",
                    **build_query_links(expr),
                })
                if len(mined) >= 6:
                    return mined
    return mined

def main():
    live_entries = []
