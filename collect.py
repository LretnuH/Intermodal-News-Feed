"""IANA Daily Brief collector.

Reads feeds.yaml, pulls every active feed, filters and groups the stories,
remembers what it has already seen (data/seen.json), and writes
site/candidates.json for the review page.

Run locally:   python collect.py
Test offline:  python collect.py --fixtures tests/fixtures --now 2026-12-07T11:00:00Z
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse
from zoneinfo import ZoneInfo

import feedparser
import requests
import yaml

ROOT = Path(__file__).resolve().parent
EASTERN = ZoneInfo("America/New_York")
BROWSER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36 IANA-Daily-Brief"
)
USER_AGENT = (
    "Mozilla/5.0 (compatible; IANA-Daily-Brief/1.0; "
    "+https://www.intermodal.org) feedparser"
)
STOPWORDS = set(
    "a an the and or of to in on for with at by from as is are was were be "
    "after over into amid its it this that new says say said will".split()
)
TRACKING_PARAMS = ("utm_", "mc_", "fbclid", "gclid", "cmpid", "ocid")


# ---------- helpers ----------------------------------------------------------

def clean_text(raw: str | None) -> str:
    """Strip HTML tags and entities, collapse whitespace."""
    if not raw:
        return ""
    text = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", raw, flags=re.S | re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def truncate(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    cut = text[:limit].rsplit(" ", 1)[0].rstrip(",;:-–—")
    return cut + "…"


def unwrap_link(link: str) -> str:
    """Google Alerts (google.com/url?...&url=) and Bing News
    (bing.com/news/apiclick.aspx?...&url=) put the real link in a url= parameter."""
    parsed = urlparse(link)
    host = parsed.netloc.lower()
    wrapped = (host.endswith("google.com") and parsed.path == "/url") or (
        host.endswith("bing.com") and "apiclick" in parsed.path.lower()
    )
    if wrapped:
        real = parse_qs(parsed.query).get("url")
        if real and real[0].startswith("http"):
            return real[0]
    return link


def normalize_url(link: str) -> str:
    """Key used to recognise the same story across runs."""
    parsed = urlparse(link.strip())
    query = [
        (k, v)
        for k, v in parse_qs(parsed.query, keep_blank_values=True).items()
        if not k.lower().startswith(TRACKING_PARAMS)
    ]
    path = parsed.path.rstrip("/") or "/"
    return urlunparse(
        (
            parsed.scheme.lower() or "https",
            parsed.netloc.lower().removeprefix("www."),
            path,
            "",
            urlencode(sorted(query), doseq=True),
            "",
        )
    )


def keyword_pattern(words: list[str]) -> re.Pattern | None:
    words = [w.strip().lower() for w in words or [] if w and w.strip()]
    if not words:
        return None
    alts = "|".join(re.escape(w) for w in sorted(words, key=len, reverse=True))
    # whole words, with an optional plural ending
    return re.compile(rf"\b(?:{alts})(?:s|es)?\b", re.I)


def matched_words(words: list[str], text: str) -> list[str]:
    """Which of the configured keywords appear in the text (as configured, not as written)."""
    found = []
    for w in words or []:
        w = w.strip().lower()
        if w and w not in found and re.search(rf"\b{re.escape(w)}(?:s|es)?\b", text, re.I):
            found.append(w)
    return found


def load_topics(config: dict) -> list[dict]:
    """Topics from feeds.yaml, highest weight first. A topic marked
    modifier: true (e.g. a region) only adds to the score of a story that
    already matches a real topic, and isn't offered as a filter."""
    topics = []
    for t in config.get("topics") or []:
        words = [w.strip().lower() for w in t.get("keywords") or [] if w and w.strip()]
        if t.get("name") and words:
            topics.append(
                {
                    "name": t["name"],
                    "weight": float(t.get("weight", 1)),
                    "modifier": bool(t.get("modifier", False)),
                    "pattern": keyword_pattern(words),
                }
            )
    return sorted(topics, key=lambda t: -t["weight"])


def topic_hits(topics: list[dict], text: str) -> tuple[list[str], float]:
    """(names of the topics the text matches, sum of their weights)."""
    names, score, modifiers = [], 0.0, 0.0
    for t in topics:
        if t["pattern"].search(text):
            if t["modifier"]:
                modifiers += t["weight"]
            else:
                names.append(t["name"])
                score += t["weight"]
    if names:
        score += modifiers
    return names, score


def title_tokens(title: str) -> set[str]:
    words = re.findall(r"[a-z0-9]+", title.lower())
    return {w for w in words if w not in STOPWORDS and len(w) > 2}


def similar(a: set[str], b: set[str]) -> bool:
    if not a or not b:
        return False
    overlap = len(a & b)
    if overlap < 3:
        return False
    # Same headline with extra words around it ("Rail News - ... For Professionals")
    contained = min(len(a), len(b)) >= 4 and overlap / min(len(a), len(b)) >= 0.8
    return contained or overlap / len(a | b) >= 0.45


def entry_date(entry) -> datetime | None:
    for key in ("published_parsed", "updated_parsed", "created_parsed"):
        value = entry.get(key)
        if value:
            return datetime(*value[:6], tzinfo=timezone.utc)
    return None


def iso(dt: datetime | None) -> str | None:
    return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z") if dt else None


def parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def load_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return default


# ---------- summaries from the publisher's page ------------------------------

META_PATTERNS = [
    re.compile(r'<meta[^>]+(?:property|name)=["\'](?:og:description|description|twitter:description)["\'][^>]*>', re.I),
]


def fetch_page(url: str) -> tuple[str, str]:
    """Return (the publisher's own short description from its meta tags,
    the article page's visible text). Empty strings if the page can't be read."""
    try:
        resp = requests.get(
            url,
            headers={"User-Agent": BROWSER_AGENT, "Accept": "text/html"},
            timeout=12,
        )
        if resp.status_code >= 400 or "html" not in resp.headers.get("content-type", ""):
            return "", ""
        page = resp.text[:400_000]
    except requests.RequestException:
        return "", ""
    best = ""
    for tag in META_PATTERNS[0].findall(page):
        m = re.search(r'content\s*=\s*(["\'])(.*?)\1', tag, re.I | re.S)
        text = clean_text(m.group(2)) if m else ""
        if len(text) > len(best):
            best = text
    return best, article_text(page)


class _BodyFinder(HTMLParser):
    """Collects the text of each element that looks like a story's body:
    <article>, <main>, or a div/section whose id or class reads like
    "storybody", "article-content", "post-body", "entry-content" or "article".
    Navigation, sidebars, headers, footers, forms and scripts are left out."""

    BODY = re.compile(
        r"^(article|story|post|entry)[-_]?(body|content|text)$|^(storybody|articlebody|article|story)$",
        re.I,
    )
    SKIP = {"script", "style", "noscript", "nav", "aside", "footer", "header", "form", "svg", "figure"}
    VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack: list[tuple[str, int | None, bool]] = []
        self.blocks: list[list[str]] = []
        self.open: list[int] = []
        self.skipping = 0

    def handle_starttag(self, tag, attrs):
        if tag in self.VOID:
            return
        attrs = dict(attrs)
        tokens = [attrs.get("id") or ""] + (attrs.get("class") or "").split()
        is_body = tag in ("article", "main") or (
            tag in ("div", "section") and any(self.BODY.match(t) for t in tokens if t)
        )
        index = None
        if is_body:
            index = len(self.blocks)
            self.blocks.append([])
            self.open.append(index)
        skip = tag in self.SKIP
        self.skipping += skip
        self.stack.append((tag, index, skip))

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                for _, index, skip in self.stack[i:]:
                    if index is not None and index in self.open:
                        self.open.remove(index)
                    self.skipping -= skip
                del self.stack[i:]
                return

    def handle_data(self, data):
        if self.open and not self.skipping:
            for index in self.open:
                self.blocks[index].append(data)


def article_text(page: str) -> str:
    """The story itself, not the site around it, so a "related stories" link
    elsewhere on the page doesn't count as a mention. Empty when the page has
    no recognizable story body (then only the headline and summary are checked)."""
    finder = _BodyFinder()
    try:
        finder.feed(page)
        finder.close()
    except Exception:
        return ""
    texts = [" ".join(b) for b in finder.blocks]
    return clean_text(max(texts, key=len)) if texts else ""


SCAN_VERSION = 3  # raise to re-read cached article pages after changing how they're read


class IanaMatcher:
    """Finds mentions of IANA, its programs, and its people."""

    def __init__(self, config: dict):
        self.terms = [t for t in config.get("iana_terms", []) if t]
        self.programs = [t for t in config.get("iana_programs", []) if t]
        self.people = [t for t in config.get("iana_people", []) if t]
        self.ignore = [t.lower() for t in config.get("iana_ignore_if", []) if t]

    @staticmethod
    def _found(term: str, text: str) -> bool:
        if term.isupper() and len(term) <= 6:  # acronyms: exact case, whole word
            return re.search(rf"\b{re.escape(term)}\b", text) is not None
        return re.search(rf"\b{re.escape(term)}\b", text, re.I) is not None

    def hits(self, text: str) -> list[str]:
        if not text:
            return []
        if any(w in text.lower() for w in self.ignore):  # e.g. the internet IANA
            return []
        found = []
        if any(self._found(t, text) for t in self.terms):
            found.append("IANA")
        found += [p for p in self.programs if self._found(p, text)]
        found += [p for p in self.people if self._found(p, text)]
        return found


def enrich(stories: list[dict], seen: dict, matcher: IanaMatcher, limit: int) -> tuple[int, int]:
    """Read each direct-link article page once: fill in a missing summary from
    the publisher's description, and look for IANA mentions and quotes in the
    full text. Results are cached in seen.json. Google News links can't be read."""
    todo = [
        s for s in stories
        if seen[s["key"]].get("scanned", 0) < SCAN_VERSION and "news.google.com" not in s["link"]
    ][:limit]
    if todo:
        from concurrent.futures import ThreadPoolExecutor

        with ThreadPoolExecutor(max_workers=6) as pool:
            pages = list(pool.map(lambda s: fetch_page(s["link"]), todo))
        for s, (desc, text) in zip(todo, pages):
            record = seen[s["key"]]
            record["scanned"] = SCAN_VERSION
            record["desc"] = desc
            record["iana"] = matcher.hits(text)
    filled = 0
    for s in stories:
        record = seen[s["key"]]
        if not s["summary"] and record.get("desc"):
            s["summary"] = record["desc"]
            filled += 1
        found = matcher.hits(f"{s['title']} {s['summary']}") + record.get("iana", [])
        s["iana"] = list(dict.fromkeys(found))
    return len(todo), filled


# ---------- fetching ---------------------------------------------------------

def fetch_feed(source: dict, fixtures: Path | None):
    """Return (parsed feed, error message or None)."""
    try:
        if fixtures:
            slug = re.sub(r"[^a-z0-9]+", "-", source["name"].lower()).strip("-")
            path = fixtures / f"{slug}.xml"
            if not path.exists():
                return None, "no fixture file"
            content = path.read_bytes()
        else:
            resp = requests.get(
                source["url"],
                headers={"User-Agent": USER_AGENT, "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml, */*"},
                timeout=25,
            )
            if resp.status_code >= 400:
                return None, f"HTTP {resp.status_code}"
            content = resp.content
        parsed = feedparser.parse(content)
        if not parsed.entries and parsed.bozo:
            return None, f"couldn't read the feed ({type(parsed.bozo_exception).__name__})"
        return parsed, None
    except requests.RequestException as exc:
        return None, type(exc).__name__
    except Exception as exc:  # keep one bad feed from stopping the run
        return None, f"{type(exc).__name__}: {exc}"[:120]


# ---------- main -------------------------------------------------------------

def run(now: datetime, fixtures: Path | None) -> dict:
    config = yaml.safe_load((ROOT / "feeds.yaml").read_text(encoding="utf-8"))
    settings = config.get("settings", {})
    max_age = timedelta(days=settings.get("max_age_days", 4))
    keep = timedelta(days=settings.get("keep_days", 5))
    summary_chars = settings.get("summary_chars", 320)
    exclude = keyword_pattern(config.get("exclude_keywords", []))
    highlight_words = config.get("highlight_keywords", [])
    topics = load_topics(config)
    exclude_domains = {d.lower().removeprefix("www.") for d in config.get("exclude_domains", [])}

    data_dir = ROOT / "data"
    data_dir.mkdir(exist_ok=True)
    seen = load_json(data_dir / "seen.json", {})
    runs = load_json(data_dir / "runs.json", [])

    run_stamp = iso(now)
    feed_status = []
    stories = []
    added: set[str] = set()

    for source in config.get("sources", []):
        if source.get("active", True) is False:
            continue
        name = source["name"]
        parsed, error = fetch_feed(source, fixtures)
        if error:
            feed_status.append({"source": name, "ok": False, "error": error, "new": 0})
            print(f"  ✗ {name}: {error}")
            continue

        require = keyword_pattern(source.get("require_any", []))
        new_count = 0
        for entry in parsed.entries:
            title = clean_text(entry.get("title"))
            link = unwrap_link(entry.get("link") or "")
            if not title or not link:
                continue
            content = entry.get("content") or [{}]
            summary = clean_text(
                entry.get("summary") or entry.get("description") or content[0].get("value")
            )

            # Aggregators such as Google News name the real publisher in <source>,
            # add " - Publisher" to the headline, and repeat the headline as the summary.
            src = entry.get("source")
            publisher = clean_text(src.get("title")) if isinstance(src, dict) else ""
            publisher = publisher or clean_text(entry.get("news_source"))
            publisher = re.sub(r" on MSN$", "", publisher)
            if not publisher and source.get("name_from_link"):
                publisher = urlparse(link).netloc.lower().removeprefix("www.")
            if publisher and title.endswith(f" - {publisher}"):
                title = title[: -(len(publisher) + 3)].rstrip()
            if summary and (summary.startswith(title) or summary == publisher):
                summary = ""
            text = f"{title} {summary}"
            published = entry_date(entry)

            if published and now - published > max_age:
                continue
            if urlparse(link).netloc.lower().removeprefix("www.") in exclude_domains:
                continue
            if exclude and exclude.search(text):
                continue
            if require and not require.search(text):
                continue

            key = normalize_url(link)
            if key in added:  # the same link from two searches
                continue
            added.add(key)
            record = seen.get(key)
            if record is None:
                record = {"first_seen": run_stamp, "title": title[:140]}
                seen[key] = record
                new_count += 1
            first_seen = parse_iso(record["first_seen"])
            if now - first_seen > keep:
                continue

            stories.append(
                {
                    "id": hashlib.sha1(key.encode()).hexdigest()[:12],
                    "key": key,
                    "title": title,
                    "link": link,
                    "source": publisher or name,
                    "published": iso(published),
                    "first_seen": record["first_seen"],
                    "summary": truncate(summary, summary_chars),
                    "tags": matched_words(highlight_words, text),
                }
            )
        feed_status.append({"source": name, "ok": True, "error": None, "new": new_count})
        print(f"  ✓ {name}: {len(parsed.entries)} items, {new_count} new")

    # ----- summaries for stories whose feed had none ------------------------
    matcher = IanaMatcher(config)
    read, filled = enrich(stories, seen, matcher, limit=int(settings.get("page_fetch_limit", 80)))
    print(f"  Article pages read: {read}; summaries filled in: {filled}; "
          f"IANA mentions: {sum(bool(s['iana']) for s in stories)}")
    for s in stories:
        s["summary"] = truncate(s["summary"], summary_chars)
        s["tags"] = matched_words(highlight_words, f"{s['title']} {s['summary']}")
        s["topics"], s["topic_score"] = topic_hits(topics, f"{s['title']} {s['summary']}")

    # ----- which stories count as "today" ------------------------------------
    # "New today" = first seen after the picking time (10 a.m. ET by default)
    # on the previous weekday. Monday therefore covers the weekend, a story
    # that arrives after the team has picked shows up again the next day, and
    # it doesn't matter how many runs happen or how late GitHub starts them.
    today_et = now.astimezone(EASTERN).date()
    prev = today_et - timedelta(days=1)
    while prev.weekday() >= 5:  # Saturday or Sunday
        prev -= timedelta(days=1)
    pick_hour = int(settings.get("pick_hour_et", 10))
    cutoff = datetime(prev.year, prev.month, prev.day, pick_hour, tzinfo=EASTERN)
    for s in stories:
        s["batch"] = "today" if parse_iso(s["first_seen"]) > cutoff else "earlier"

    # ----- group the same story from different outlets -----------------------
    # The first story in a group becomes its headline: prefer a direct publisher
    # link over a Google News redirect, then one with a summary, then the newest.
    stories.sort(
        key=lambda s: (
            "news.google.com" not in s["link"],
            bool(s["summary"]),
            s["published"] or s["first_seen"],
        ),
        reverse=True,
    )
    groups: list[dict] = []
    for s in stories:
        tokens = title_tokens(s["title"])
        home = next((g for g in groups if similar(tokens, g["_tokens"])), None)
        if home:
            # The same publisher reached through another search isn't another outlet.
            if s["source"] != home["source"] and all(a["source"] != s["source"] for a in home["also"]):
                home["also"].append({"source": s["source"], "link": s["link"], "title": s["title"]})
            home["tags"] = sorted(set(home["tags"]) | set(s["tags"]))
            home["_text"] += f" {s['title']} {s['summary']}"
            home["iana"] = list(dict.fromkeys(home["iana"] + s["iana"]))
            if s["batch"] == "today":
                home["batch"] = "today"
            if not home["summary"] and s["summary"]:
                home["summary"] = s["summary"]
            home["_tokens"] |= tokens
        else:
            groups.append({**s, "also": [], "_tokens": set(tokens), "_text": f"{s['title']} {s['summary']}"})

    for g in groups:
        g.pop("_tokens")
        # Every outlet's headline counts toward the group's topics.
        g["topics"], g["topic_score"] = topic_hits(topics, g.pop("_text"))
        g.pop("key", None)
    groups.sort(
        key=lambda g: (
            g["batch"] == "today",
            bool(g["summary"]),  # stories with a summary first
            g["topic_score"],  # then by the reader-interest weights in feeds.yaml
            len(g["also"]),
            len(g["tags"]),
            g["published"] or g["first_seen"],
        ),
        reverse=True,
    )

    # ----- save state --------------------------------------------------------
    seen = {k: v for k, v in seen.items() if now - parse_iso(v["first_seen"]) <= timedelta(days=30)}
    (data_dir / "seen.json").write_text(json.dumps(seen, indent=1, sort_keys=True), encoding="utf-8")
    runs.append(
        {
            "at": run_stamp,
            "stories": len(groups),
            "today": sum(g["batch"] == "today" for g in groups),
            "feeds_ok": sum(f["ok"] for f in feed_status),
            "feeds_total": len(feed_status),
        }
    )
    (data_dir / "runs.json").write_text(json.dumps(runs[-60:], indent=1), encoding="utf-8")

    output = {
        "generated_at": run_stamp,
        "date_label": now.astimezone(EASTERN).strftime("%A, %B %-d, %Y"),
        "date_key": today_et.isoformat(),
        "new_since": cutoff.strftime("%A %-I a.m.") if pick_hour < 12 else cutoff.strftime("%A %-I p.m."),
        "feeds": feed_status,
        "topics": [{"name": t["name"], "weight": t["weight"]} for t in topics if not t["modifier"]],
        "stories": groups,
    }
    site_dir = ROOT / "site"
    site_dir.mkdir(exist_ok=True)
    (site_dir / "candidates.json").write_text(json.dumps(output, indent=1), encoding="utf-8")
    return output


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixtures", type=Path, help="read feeds from local XML files instead of the web")
    parser.add_argument("--now", help="pretend the run happens at this UTC time (ISO 8601), for testing")
    args = parser.parse_args()
    now = parse_iso(args.now) if args.now else datetime.now(timezone.utc).replace(microsecond=0)

    print(f"Collecting stories at {iso(now)}")
    out = run(now, args.fixtures)
    ok = sum(f["ok"] for f in out["feeds"])
    today = sum(s["batch"] == "today" for s in out["stories"])
    print(f"Done: {ok}/{len(out['feeds'])} feeds read, {today} new stories today, {len(out['stories'])} on the page.")
    # Fail the run only if every feed failed, so one bad source never blocks the page.
    return 0 if ok or not out["feeds"] else 1


if __name__ == "__main__":
    sys.exit(main())
