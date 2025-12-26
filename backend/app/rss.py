import re
from datetime import datetime
from time import time
from typing import Any, Dict, List, Optional, Tuple
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.parse import urlparse

import feedparser
import httpx

from .schemas import Article

# Curated fallback when live feeds fail.
# IMPORTANT: keep these as real, reputable sources (no placeholders).
CURATED = [
    Article(
        title="Painful periods (dysmenorrhea) — causes & relief",
        link="https://www.acog.org/womens-health/faqs/dysmenorrhea-painful-periods",
        source="ACOG",
        topic="cycle",
        summary="Practical overview of painful periods, common causes, and evidence-based relief options.",
        author="ACOG Editorial",
    ),
    Article(
        title="Premenstrual syndrome (PMS) — symptoms & causes",
        link="https://www.mayoclinic.org/diseases-conditions/premenstrual-syndrome/symptoms-causes/syc-20376780",
        source="Mayo Clinic",
        topic="pms",
        summary="What PMS can look like and why it happens.",
        author="Mayo Clinic Staff",
    ),
    Article(
        title="Stress: how it affects your body and what helps",
        link="https://www.apa.org/topics/stress",
        source="American Psychological Association",
        topic="stress",
        summary="A grounded guide to stress and practical coping strategies.",
        author="APA",
    ),
    Article(
        title="Fatigue (tiredness): overview",
        link="https://www.health.harvard.edu/a_to_z/fatigue-a-to-z",
        source="Harvard Health",
        topic="energy",
        summary="Common contributors to fatigue and when to seek help.",
        author="Harvard Health Publishing",
    ),
    Article(
        title="Sleep hygiene: habits for better sleep",
        link="https://www.sleepfoundation.org/sleep-hygiene",
        source="Sleep Foundation",
        topic="sleep",
        summary="Simple habits that can improve sleep quality over time.",
        author="Sleep Foundation",
    ),
    Article(
        title="Healthy Eating Plate",
        link="https://www.hsph.harvard.edu/nutritionsource/healthy-eating-plate/",
        source="Harvard T.H. Chan School of Public Health",
        topic="nutrition",
        summary="A practical framework for building balanced meals.",
        author="The Nutrition Source",
    ),
    Article(
        title="Mental health information",
        link="https://www.nimh.nih.gov/health",
        source="NIMH",
        topic="mental-health",
        summary="Trusted mental health information and resources.",
        author="National Institute of Mental Health",
    ),
    Article(
        title="Physical activity — fact sheet",
        link="https://www.who.int/news-room/fact-sheets/detail/physical-activity",
        source="WHO",
        topic="movement",
        summary="Evidence-based guidance for weekly movement targets and health benefits.",
        author="World Health Organization",
    ),
    Article(
        title="Rest days: why recovery matters",
        link="https://health.clevelandclinic.org/rest-day/",
        source="Cleveland Clinic",
        topic="recovery",
        summary="Why rest days are part of progress and how to use them well.",
        author="Cleveland Clinic",
    ),
]

# Topic-specific RSS sources (no API key required).
# Goal: keep "All topics" and topic dropdowns feeling *relevant*, not random.
#
# Notes:
# - Some sites block automated feed fetching (403). Prefer sources that allow RSS access.
# - ScienceDaily has many stable topic feeds. Google News RSS search works as a broad fallback.

def _google_news_rss(query: str) -> str:
    q = (query or "").strip().replace(" ", "%20")
    return f"https://news.google.com/rss/search?q={q}&hl=en-US&gl=US&ceid=US:en"


# Minimal base set used for "All topics" (still filtered to known topics in get_latest_articles()).
BASE_FEEDS: List[Tuple[str, str]] = [
    ("Sleep Foundation", "https://www.sleepfoundation.org/feed"),
    ("ScienceDaily: Mental Health", "https://www.sciencedaily.com/rss/mind_brain/mental_health.xml"),
    ("ScienceDaily: Stress", "https://www.sciencedaily.com/rss/mind_brain/stress.xml"),
    ("ScienceDaily: Nutrition", "https://www.sciencedaily.com/rss/health_medicine/nutrition.xml"),
    ("ScienceDaily: Fitness", "https://www.sciencedaily.com/rss/health_medicine/fitness.xml"),
    ("Google News: Wellness", _google_news_rss("women wellness workout sleep stress cycle nutrition")),
]

FEEDS_BY_TOPIC: Dict[str, List[Tuple[str, str]]] = {
    "cycle": [
        ("Google News: Menstrual health", _google_news_rss("menstrual health period cramps")),
    ],
    "pms": [
        ("Google News: PMS", _google_news_rss("PMS symptoms premenstrual syndrome")),
    ],
    "stress": [
        ("ScienceDaily: Stress", "https://www.sciencedaily.com/rss/mind_brain/stress.xml"),
        ("Google News: Stress", _google_news_rss("stress anxiety burnout breathing")),
    ],
    "energy": [
        ("ScienceDaily: Chronic fatigue", "https://www.sciencedaily.com/rss/health_medicine/chronic_fatigue_syndrome.xml"),
        ("Google News: Fatigue & energy", _google_news_rss("fatigue low energy tiredness")),
    ],
    "sleep": [
        ("Sleep Foundation", "https://www.sleepfoundation.org/feed"),
        ("ScienceDaily: Sleep disorders", "https://www.sciencedaily.com/rss/health_medicine/sleep_disorders.xml"),
    ],
    "nutrition": [
        ("Harvard Nutrition Source", "https://www.hsph.harvard.edu/nutritionsource/feed/"),
        ("ScienceDaily: Nutrition", "https://www.sciencedaily.com/rss/health_medicine/nutrition.xml"),
    ],
    "mental-health": [
        ("ScienceDaily: Mental health", "https://www.sciencedaily.com/rss/mind_brain/mental_health.xml"),
        ("ScienceDaily: Depression", "https://www.sciencedaily.com/rss/mind_brain/depression.xml"),
        ("Google News: Mental health", _google_news_rss("mental health mindfulness anxiety")),
    ],
    "movement": [
        ("ScienceDaily: Fitness", "https://www.sciencedaily.com/rss/health_medicine/fitness.xml"),
        ("Google News: Exercise", _google_news_rss("exercise walking strength mobility")),
    ],
    "recovery": [
        ("ScienceDaily: Sports medicine", "https://www.sciencedaily.com/rss/health_medicine/sports_medicine.xml"),
        ("Google News: Recovery", _google_news_rss("workout recovery rest day soreness")),
    ],
}


def _feeds_for_topics(topics: Optional[List[str]]) -> List[Tuple[str, str]]:
    """
    Pick a small, relevant set of feeds for the requested topics.
    If no topics are provided, use a base set (still filtered to known topics later).
    """
    topics = [t.lower() for t in (topics or []) if t]
    if not topics:
        return BASE_FEEDS
    out: List[Tuple[str, str]] = []
    seen = set()
    for t in topics:
        for name, url in FEEDS_BY_TOPIC.get(t, []):
            key = (name, url)
            if key in seen:
                continue
            seen.add(key)
            out.append(key)
    # Fallback: if a topic has no mapping, use base feeds (still filtered).
    return out or BASE_FEEDS

# Custom user agent to avoid being blocked by some feeds that reject default clients.
REQUEST_HEADERS = {"User-Agent": "SakhiAIFeedFetcher/0.1 (+https://example.com)"}

# Simple in-memory cache so we don't fall back to curated content after a single transient feed failure.
CACHE_TTL_SECONDS = 600  # 10 minutes
_ARTICLE_CACHE: Dict[str, Dict[str, Any]] = {}

FEED_REQUEST_TIMEOUT = 2.5  # seconds
MAX_FEED_WORKERS = 4

TOPIC_KEYWORDS: Dict[str, List[str]] = {
    "cycle": ["cycle", "period", "menstrual", "menstruation", "premenstrual", "hormone", "ovulation"],
    "pms": ["pms", "premenstrual", "period", "menstrual", "cramps", "bloating"],
    "stress": ["stress", "anxiety", "burnout", "cortisol", "overwhelm"],
    "energy": ["energy", "fatigue", "tired", "exhaustion", "low energy", "vitality"],
    "sleep": ["sleep", "insomnia", "rest", "circadian", "bedtime", "restful"],
    "nutrition": ["nutrition", "diet", "dietary", "food", "protein", "hydration", "snack"],
    "mental-health": ["mental health", "mindfulness", "depression", "anxiety", "mood", "wellbeing"],
    "movement": ["movement", "exercise", "workout", "fitness", "walking", "strength"],
    "recovery": ["recovery", "rest", "healing", "rehab", "injury", "soreness"],
}

TOPIC_KEYS = list(TOPIC_KEYWORDS.keys())
TOPIC_KEY_SET = {k.lower() for k in TOPIC_KEYS}
CACHE_VERSION = "v2"  # bump to invalidate older cached shapes/topics


def _expand_topic_keywords(topics: Optional[List[str]]) -> List[str]:
    expanded: List[str] = []
    for topic in topics or []:
        if not topic:
            continue
        key = topic.lower()
        expanded.extend(TOPIC_KEYWORDS.get(key, [topic]))
    return [kw.lower() for kw in expanded if kw]


def _strip_html(text: str) -> str:
    return re.sub(r"<[^>]+>", "", text or "").strip()


def _extract_image(entry) -> Optional[str]:
    # Attempt standard RSS media fields first
    for media in entry.get("media_content", []):
        if media.get("url"):
            return media["url"]
    for thumb in entry.get("media_thumbnail", []):
        if thumb.get("url"):
            return thumb["url"]
    for link in entry.get("links", []):
        if link.get("rel") == "enclosure" and "image" in (link.get("type") or ""):
            return link.get("href")
    return None


def _is_safe_http_url(url: Optional[str]) -> bool:
    if not url or not isinstance(url, str):
        return False
    try:
        p = urlparse(url.strip())
        return p.scheme in ("http", "https") and bool(p.netloc)
    except Exception:
        return False


def _safe_url_or_none(url: Optional[str]) -> Optional[str]:
    return url.strip() if _is_safe_http_url(url) else None


def _parse_date(entry) -> Optional[str]:
    parsed = entry.get("published_parsed") or entry.get("updated_parsed")
    if not parsed:
        return None
    try:
        dt = datetime(*parsed[:6])
        return dt.isoformat()
    except Exception:
        return None


def _matches_topics(title: str, summary: str, topics: Optional[List[str]]) -> bool:
    keywords = _expand_topic_keywords(topics)
    if not keywords:
        return True
    haystack = f"{title} {summary}".lower()
    return any(kw in haystack for kw in keywords)

def _infer_topic(title: str, summary: str, allowed_topics: Optional[List[str]] = None) -> Optional[str]:
    """
    Infer one of our known topics for an article based on keyword overlap.
    Returns None when there's no strong match.
    """
    haystack = f"{title} {summary}".lower()
    candidates = [t.lower() for t in (allowed_topics or TOPIC_KEYS) if t]
    candidates = [t for t in candidates if t in TOPIC_KEY_SET]
    best_topic: Optional[str] = None
    best_score = 0
    for topic in candidates:
        kws = TOPIC_KEYWORDS.get(topic, [])
        score = sum(1 for kw in kws if kw and kw in haystack)
        if score > best_score:
            best_score = score
            best_topic = topic
    # Require at least one keyword hit; otherwise this is likely unrelated news.
    return best_topic if best_score > 0 else None


def _fetch_feed_entries(source_name: str, url: str) -> List[Tuple[str, Any]]:
    """
    Fetch a single feed with a tight timeout; return (source_name, entry) tuples.
    """
    try:
        resp = httpx.get(
            url,
            headers=REQUEST_HEADERS,
            follow_redirects=True,
            timeout=httpx.Timeout(FEED_REQUEST_TIMEOUT, connect=FEED_REQUEST_TIMEOUT),
        )
        resp.raise_for_status()
        parsed = feedparser.parse(resp.content)
    except Exception:
        return []

    entries = parsed.entries or []
    if parsed.bozo and not entries:
        return []
    return [(source_name, entry) for entry in entries[:8]]


def get_latest_articles(limit: int = 3, topics: Optional[List[str]] = None, offset: int = 0) -> List[Article]:
    """
    Aggregate news from several RSS feeds (multi-source) with graceful fallback and caching.
    """
    limit = max(limit, 1)
    offset = max(offset, 0)
    articles: List[Article] = []
    seen_links = set()
    topics = [t.lower() for t in (topics or []) if t]
    # Only respect topics we actually support.
    topics = [t for t in topics if t in TOPIC_KEY_SET]
    cache_key = f"{CACHE_VERSION}|" + ("|".join(sorted([t.lower() for t in topics])) if topics else "__all__")
    now = time()
    cached = _ARTICLE_CACHE.get(cache_key)

    # Serve from cache when it's fresh to avoid flashing back to curated defaults.
    if cached and now - cached["ts"] < CACHE_TTL_SECONDS:
        return cached["items"][offset : offset + limit]

    # Fetch feeds concurrently with short timeouts to keep responses snappy.
    feed_pairs: List[Tuple[str, Any]] = []
    selected_feeds = _feeds_for_topics(topics)
    max_workers = min(MAX_FEED_WORKERS, len(selected_feeds))
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = [executor.submit(_fetch_feed_entries, name, url) for name, url in selected_feeds]
        for fut in as_completed(futures):
            try:
                feed_pairs.extend(fut.result())
            except Exception:
                continue

    target_count = offset + limit
    for source_name, entry in feed_pairs:
        title = entry.get("title")
        link = entry.get("link")
        if not title or not link or link in seen_links:
            continue
        safe_link = _safe_url_or_none(link)
        if not safe_link:
            continue
        summary = _strip_html(entry.get("summary") or entry.get("description") or "")
        topic_tag: Optional[str] = None
        if topics:
            if not _matches_topics(title, summary, topics):
                continue
            # Tag as the best-matching topic among the selected filters (not just topics[0]).
            topic_tag = _infer_topic(title, summary, allowed_topics=topics) or topics[0]
        else:
            # “All topics” should still be constrained to our supported filters.
            # If we can't confidently map an article to a known topic, skip it.
            topic_tag = _infer_topic(title, summary, allowed_topics=TOPIC_KEYS)
            if not topic_tag:
                continue
        seen_links.add(safe_link)
        safe_image = _safe_url_or_none(_extract_image(entry))
        articles.append(
            Article(
                title=title.strip(),
                link=safe_link,
                source=source_name,
                topic=topic_tag,
                summary=summary,
                author=entry.get("author"),
                published_at=_parse_date(entry),
                image=safe_image,
            )
        )
        if len(articles) >= target_count:
            break

    # If fetching failed but we have older data, reuse it instead of the curated fallback.
    if not articles and cached:
        return cached["items"][offset : offset + limit]

    if not articles:
        items = CURATED
        if topics:
            topics_lower = {t.lower() for t in topics}
            items = [a for a in CURATED if a.topic.lower() in topics_lower] or CURATED
        else:
            # All topics: only show curated items that map to supported topics.
            items = [a for a in CURATED if (a.topic or "").lower() in TOPIC_KEY_SET] or CURATED
        _ARTICLE_CACHE[cache_key] = {"items": items, "ts": now}
        return items[offset : offset + limit]

    # Newest first when dates exist
    articles.sort(key=lambda a: a.published_at or "", reverse=True)
    _ARTICLE_CACHE[cache_key] = {"items": articles, "ts": now}
    return articles[offset : offset + limit]

