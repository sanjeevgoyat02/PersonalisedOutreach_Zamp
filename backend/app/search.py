"""Public news search used when the LLM provider has no built-in web search (e.g. Gemini free tier).

Two keyless, public RSS search feeds (Bing News + Google News). These are machine-readable search
results published for exactly this kind of use: no HTML scraping, no logins, no LinkedIn. Every URL
returned here becomes part of the run's grounding whitelist, the same way Claude's web-search results do.
"""

from __future__ import annotations

import asyncio
import html
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from email.utils import parsedate_to_datetime
from urllib.parse import parse_qs, quote, urlsplit

import httpx

USER_AGENT = "Hookline/0.1 (outreach research prototype)"
PER_FEED = 8


@dataclass
class SearchHit:
    url: str
    title: str
    snippet: str | None
    published: str | None  # ISO yyyy-mm-dd
    publisher: str | None
    feed: str


def _iso(pub: str | None) -> str | None:
    if not pub:
        return None
    try:
        return parsedate_to_datetime(pub).date().isoformat()
    except (TypeError, ValueError):
        return None


def _clean(text: str | None) -> str | None:
    if not text:
        return None
    text = html.unescape(re.sub(r"<[^>]+>", " ", text))
    return re.sub(r"\s+", " ", text).strip() or None


def _bing_url(link: str) -> str:
    """Bing wraps results in apiclick.aspx?...&url=<real url>; unwrap so sources show the publisher."""
    real = parse_qs(urlsplit(link).query).get("url")
    return real[0] if real else link


def _parse(feed: str, content: bytes) -> list[SearchHit]:
    hits = []
    for item in ET.fromstring(content).iter("item"):
        link, title = item.findtext("link"), _clean(item.findtext("title"))
        if not link or not title:
            continue
        src = item.find("source")
        if feed == "bing":
            url, snippet, publisher = _bing_url(link), _clean(item.findtext("description")), None
        else:  # Google News descriptions are just link lists; the title carries " - Publisher"
            url, snippet = link, None
            publisher = src.text if src is not None else None
        hits.append(SearchHit(url, title, snippet, _iso(item.findtext("pubDate")), publisher, feed))
        if len(hits) >= PER_FEED:
            break
    return hits


async def news_search(client: httpx.AsyncClient, query: str) -> list[SearchHit]:
    q = quote(query)
    feeds = {
        "bing": f"https://www.bing.com/news/search?q={q}&format=rss",
        "google": f"https://news.google.com/rss/search?q={q}&hl=en-US&gl=US&ceid=US:en",
    }

    async def one(name: str, url: str) -> list[SearchHit]:
        try:
            r = await client.get(url, headers={"User-Agent": USER_AGENT}, follow_redirects=True, timeout=20)
            r.raise_for_status()
            return _parse(name, r.content)
        except (httpx.HTTPError, ET.ParseError):
            return []  # one feed failing shouldn't sink the search; the caller logs result counts

    results = await asyncio.gather(*(one(n, u) for n, u in feeds.items()))
    seen, merged = set(), []
    for hit in (h for feed_hits in results for h in feed_hits):
        key = re.sub(r"\W+", " ", hit.title.lower().split(" - ")[0]).strip()
        if key in seen:
            continue
        seen.add(key)
        merged.append(hit)
    return merged
