"""Bazaar Beat: collects market news, groups reports of one event and ranks the stories.

Everything is kept in user_data/news.db. The page only reads that file, so it stays quick.
"""
import datetime as dt
import html
import json
import math
import re
import sqlite3
import threading
import urllib.request
import xml.etree.ElementTree as ET
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from email.utils import parsedate_to_datetime

import companies
import store

IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
FEEDS = [  # (outlet, subject, address)
    ("Economic Times", "markets", "https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms"),
    ("Economic Times", "companies", "https://economictimes.indiatimes.com/markets/stocks/news/rssfeeds/2146843.cms"),
    ("Economic Times", "economy", "https://economictimes.indiatimes.com/news/economy/rssfeeds/1373380680.cms"),
    ("Mint", "markets", "https://www.livemint.com/rss/markets"),
    ("Mint", "companies", "https://www.livemint.com/rss/companies"),
    ("BusinessLine", "markets", "https://www.thehindubusinessline.com/markets/feeder/default.rss"),
    ("BusinessLine", "companies", "https://www.thehindubusinessline.com/companies/feeder/default.rss"),
    ("CNBC-TV18", "markets", "https://www.cnbctv18.com/commonfeeds/v1/cne/rss/market.xml"),
    ("RBI", "economy", "https://www.rbi.org.in/pressreleases_rss.xml"),
]
SUBJECTS = {"companies": "Companies", "economy": "Economy", "markets": "Markets"}
REFRESH = dt.timedelta(minutes=15)
KEEP = dt.timedelta(days=7)
SAME_EVENT = dt.timedelta(hours=36)  # later reports count as a new story
SIMILAR = 0.5  # how alike two headlines must be, from 0 to 1
MAX_BYTES = 5_000_000
_lock = threading.Lock()


# Storage

@contextmanager
def _db():
    store.FOLDER.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(store.FOLDER / "news.db", timeout=20)
    db.row_factory = sqlite3.Row
    try:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS stories (
                id INTEGER PRIMARY KEY, headline TEXT, subject TEXT, symbols TEXT, tone TEXT,
                impact INTEGER, points TEXT DEFAULT '[]', analysed INTEGER DEFAULT 0,
                first_seen TEXT, last_seen TEXT);
            CREATE TABLE IF NOT EXISTS articles (
                url TEXT PRIMARY KEY, story INTEGER, outlet TEXT, title TEXT, summary TEXT, published TEXT);
            CREATE INDEX IF NOT EXISTS by_story ON articles (story);
            CREATE TABLE IF NOT EXISTS facts (name TEXT PRIMARY KEY, value TEXT);
        """)
        with db:  # saves everything, or nothing if there is an error
            yield db
    finally:
        db.close()


# Reading feeds

def clean(text):
    text = re.sub(r"<[^>]+>", " ", html.unescape(text or ""))
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def parse(content: bytes, outlet: str, subject: str, now: dt.datetime) -> list[dict]:
    found = []
    for item in ET.fromstring(content.strip()).iter("item"):
        title, url = clean(item.findtext("title")), (item.findtext("link") or "").strip()
        try:
            published = parsedate_to_datetime(item.findtext("pubDate"))
        except (TypeError, ValueError):
            continue
        if published.tzinfo is None:  # the RBI gives Indian time without saying so
            published = published.replace(tzinfo=IST)
        # Only web links are kept: these end up as links on the page.
        if (title and url.startswith(("https://", "http://")) and now - KEEP < published
                and not ROUTINE.search(title)):
            found.append({"url": url.split("#")[0], "outlet": outlet, "subject": subject, "title": title,
                          "summary": clean(item.findtext("description"))[:600],
                          "published": min(published, now).astimezone(dt.timezone.utc)})
    return found


def _download(feed):
    outlet, subject, url = feed
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            content = response.read(MAX_BYTES)
        return parse(content, outlet, subject, dt.datetime.now(dt.timezone.utc)), None
    except (OSError, ET.ParseError):  # one broken feed must not stop the others
        return [], f"{outlet} ({SUBJECTS[subject].lower()})"


# Grouping

COMMON = set("""a an and are as at after be by for from has have in into is it its of on or over says say said
    that the this to up with will amid what why how who which here heres today share shares stock stocks price
    rs crore lakh india indian ltd limited company new per cent percent more than vs check details""".split())


def words(title):
    found = re.findall(r"[a-z0-9][a-z0-9.&]*", title.lower().replace(",", "").replace("'s", "").replace("’s", ""))
    # Dropping a final "s" makes "wins orders" equal "win order".
    return {w[:-1] if len(w) > 3 and w.endswith("s") else w for w in (w.rstrip(".") for w in found)
            if w not in COMMON}


def likeness(a: set, b: set, weight) -> float:
    """How much of two headlines is shared, counting rare words more. 1 means the same."""
    shared = a & b
    numbers_a, numbers_b = ({w for w in x if w[0].isdigit()} for x in (a, b))
    if len(shared) < 3 or (numbers_a and numbers_b and not numbers_a & numbers_b):
        return 0.0  # "rupee falls to 93.10" and "rupee falls to 93.63" are two events
    size = math.sqrt(sum(weight(w) ** 2 for w in a) * sum(weight(w) ** 2 for w in b))
    return sum(weight(w) ** 2 for w in shared) / size


# First guess, used until Claude has read a story

GOOD = r"""surg|soar|jump|rall(y|ie)|gain|climb|rise|rising|rose|win|won|bag(s|ged)\b|secures?|record high|52-week high
    |upgrad|beat|approv|commissions?\b|boost|strong|recover|rebound|profit (up|grow)|higher|expand|clears?\b|nod\b"""
BAD = r"""fall|fell|drop|slip|slump|declin|crash|plung|tumbl|sink|sank|loss|weak|penalt|fraud|raid|probe|downgrad
    |\bcuts?\b|resign|quit|52-week low|default|lawsuit|delay|curb|pressure|lower|warn|concern|selloff|sell-off
    |outflow|\bban(s|ned)?\b|shortage|drag|threat|crisis"""
OPINION = r"""prediction|stocks? to (buy|watch)|target price|top gainers|should you|technical|trade setup|live updates
    |how to|expert|picks?\b|buy\?|own\?|multibagger|stocks in news|market highlights|top \d+|here'?s (what|why|how)|outlook|strategy|explained|things to know|q&a|interview"""
MAJOR = r"""acqui|merg|stake|takeover|fraud|raid|default|insolven|repo rate|rate (cut|hike)|gdp|inflation|results?\b
    |net profit|order|contract|sebi|resign|steps? (down|aside)|ceo|ipo|demerg|penalt|approv|tariff"""
ROUTINE = r"""own any|gold rate in india|vwap|rsi trending|breakout:|marubozu|auction|money market operations
    |treasury bills"""  # left out altogether: automatic lists and daily notices
RISES_ARE_BAD = r"inflation|crude|oil price|bond yield|npa|bad loan|unemployment|deficit"


def _pattern(text):
    return re.compile(r"\b(?:" + re.sub(r"\s*\n\s*", "", text) + ")", re.I)


GOOD, BAD, OPINION, MAJOR, ROUTINE, RISES_ARE_BAD = map(
    _pattern, (GOOD, BAD, OPINION, MAJOR, ROUTINE, RISES_ARE_BAD))


def guess(title: str, symbols: list) -> tuple[str, int]:
    """(tone, impact out of 100) from the words of a headline alone."""
    good, bad = len(GOOD.findall(title)), len(BAD.findall(title))
    if RISES_ARE_BAD.search(title):
        good, bad = bad, good
    tone = "neutral" if good == bad == 0 else "mixed" if good == bad else "good" if good > bad else "bad"
    impact = 30 + 20 * bool(MAJOR.search(title)) + 10 * bool(symbols) - 20 * bool(OPINION.search(title))
    return tone, impact


# Collecting

def collect(index, downloads=None) -> list[str]:
    """Fetch every feed and file the new articles. Returns the feeds that failed.

    index: the Nifty table, used to recognise companies.
    """
    with _lock:
        if downloads is None:
            with ThreadPoolExecutor(len(FEEDS)) as pool:
                downloads = list(pool.map(_download, FEEDS))
        now = dt.datetime.now(dt.timezone.utc)
        find = companies.finder(index)
        with _db() as db:
            known = {row["url"] for row in db.execute("SELECT url FROM articles")}
            fresh = {a["url"]: a for articles, _ in downloads for a in articles if a["url"] not in known}
            _file(db, sorted(fresh.values(), key=lambda a: a["published"]), find)
            oldest = (now - KEEP).isoformat()
            db.execute("DELETE FROM stories WHERE last_seen < ?", (oldest,))
            db.execute("DELETE FROM articles WHERE story NOT IN (SELECT id FROM stories)")
            db.execute("REPLACE INTO facts VALUES ('tried', ?)", (now.isoformat(),))
            if any(articles for articles, _ in downloads):
                db.execute("REPLACE INTO facts VALUES ('updated', ?)", (now.isoformat(),))
        return [failure for _, failure in downloads if failure]


def _file(db, articles, find):
    """Put each article in the story it belongs to, or start a new story."""
    open_stories = [{"id": r["id"], "words": words(r["headline"]), "symbols": set(json.loads(r["symbols"])),
                     "last": dt.datetime.fromisoformat(r["last_seen"])}
                    for r in db.execute("""SELECT s.id, s.symbols, s.last_seen,
                        (SELECT title FROM articles WHERE story = s.id ORDER BY published LIMIT 1) headline
                        FROM stories s""")]
    counts = Counter(w for s in open_stories for w in s["words"])
    counts.update(w for a in articles for w in words(a["title"]))
    total = len(open_stories) + len(articles)

    def weight(word):
        return math.log(1 + total / counts[word])

    for a in articles:
        its_words, symbols = words(a["title"]), find(a["title"])
        best, score = None, SIMILAR
        for s in open_stories:
            if abs(a["published"] - s["last"]) > SAME_EVENT:
                continue
            if symbols and s["symbols"] and not s["symbols"] & set(symbols):
                continue  # alike wording about different companies
            alike = likeness(its_words, s["words"], weight)
            if alike >= score:
                best, score = s, alike
        when = a["published"].isoformat()
        if best:
            best["last"] = max(best["last"], a["published"])
            db.execute("UPDATE stories SET last_seen = ? WHERE id = ?", (best["last"].isoformat(), best["id"]))
        else:
            tone, impact = guess(a["title"], symbols)
            row = db.execute(
                """INSERT INTO stories (headline, subject, symbols, tone, impact, first_seen, last_seen)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (a["title"], "companies" if symbols else a["subject"], json.dumps(symbols), tone, impact, when, when))
            best = {"id": row.lastrowid, "words": its_words, "symbols": set(symbols), "last": a["published"]}
            open_stories.append(best)
        db.execute("INSERT OR IGNORE INTO articles VALUES (?, ?, ?, ?, ?, ?)",
                   (a["url"], best["id"], a["outlet"], a["title"], a["summary"], when))


# Reading

def status() -> dict:
    """When feeds were last tried, and when that last worked. Either can be None."""
    with _db() as db:
        facts = {r["name"]: dt.datetime.fromisoformat(r["value"]) for r in db.execute("SELECT * FROM facts")}
    return {"tried": facts.get("tried"), "updated": facts.get("updated")}


def is_due() -> bool:
    tried = status()["tried"]
    return not tried or dt.datetime.now(dt.timezone.utc) - tried > REFRESH


def stories(hours: int = 48) -> list[dict]:
    """Recent stories, best first."""
    now = dt.datetime.now(dt.timezone.utc)
    with _db() as db:
        rows = db.execute("SELECT * FROM stories WHERE last_seen > ?",
                          ((now - dt.timedelta(hours=hours)).isoformat(),)).fetchall()
        reports = {}
        for r in db.execute("SELECT * FROM articles ORDER BY published"):
            reports.setdefault(r["story"], []).append(dict(r))
    found = []
    for r in rows:
        s = {**dict(r), "symbols": json.loads(r["symbols"]), "points": json.loads(r["points"]),
             "first_seen": dt.datetime.fromisoformat(r["first_seen"]).astimezone(IST),
             "last_seen": dt.datetime.fromisoformat(r["last_seen"]).astimezone(IST),
             "articles": reports.get(r["id"], [])}
        s["outlets"] = list(dict.fromkeys(a["outlet"] for a in s["articles"]))
        # Several outlets choosing to cover an event is a sign that it matters.
        s["impact"] = min(100, s["impact"] + 10 * (len(s["outlets"]) - 1))
        s["rank"] = s["impact"] * 0.5 ** ((now - s["first_seen"]).total_seconds() / 3600 / 24)
        found.append(s)
    return sorted(found, key=lambda s: s["rank"], reverse=True)


def save_analysis(results: list[dict]):
    with _db() as db:
        for r in results:
            db.execute("""UPDATE stories SET headline = ?, tone = ?, impact = ?, subject = ?, symbols = ?,
                          points = ?, analysed = 1 WHERE id = ?""",
                       (r["headline"], r["tone"], r["impact"], r["subject"], json.dumps(r["symbols"]),
                        json.dumps(r["points"], ensure_ascii=False), r["id"]))
