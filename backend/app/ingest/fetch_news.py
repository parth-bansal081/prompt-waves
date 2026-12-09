import feedparser
import time
from datetime import datetime, timedelta
from typing import List, Dict, Any
from rapidfuzz import fuzz

from app.config import NEWS_FEEDS, UNIVERSE_TICKERS
from app.ingest.entities import load_companies, tag_companies


def parse_feed_date(entry) -> str:
    for attr in ["published_parsed", "updated_parsed"]:
        if hasattr(entry, attr) and getattr(entry, attr):
            try:
                return datetime(*getattr(entry, attr)[:6]).strftime("%Y-%m-%d")
            except Exception:
                pass
    return datetime.now().strftime("%Y-%m-%d")


def fetch_google_news(company_name: str) -> List[Dict[str, Any]]:
    url = NEWS_FEEDS["google_news"].format(name=company_name.replace(" ", "+"))
    docs = []
    try:
        feed = feedparser.parse(url)
        for entry in feed.entries[:20]:
            title = entry.get("title", "")
            summary = entry.get("summary", "")
            link = entry.get("link", "")
            published = parse_feed_date(entry)

            text = f"{title}\n\n{summary}"
            companies = tag_companies(text)

            docs.append({
                "title": title,
                "text": text,
                "published_at": published,
                "source_type": "news",
                "trust": 2,
                "source_name": "Google News",
                "url": link,
                "declared_type": "news",
                "companies": companies,
            })
    except Exception as e:
        print(f"Google News fetch failed for {company_name}: {e}")
    return docs


def fetch_feed(feed_url: str, source_name: str) -> List[Dict[str, Any]]:
    docs = []
    try:
        feed = feedparser.parse(feed_url)
        for entry in feed.entries[:50]:
            title = entry.get("title", "")
            summary = entry.get("summary", "")
            link = entry.get("link", "")
            published = parse_feed_date(entry)

            text = f"{title}\n\n{summary}"
            companies = tag_companies(text)

            docs.append({
                "title": title,
                "text": text,
                "published_at": published,
                "source_type": "news",
                "trust": 2,
                "source_name": source_name,
                "url": link,
                "declared_type": "news",
                "companies": companies,
            })
    except Exception as e:
        print(f"Feed fetch failed for {source_name}: {e}")
    return docs


def deduplicate_docs(docs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    seen_urls = set()
    seen_titles = []
    unique = []

    cutoff = (datetime.now() - timedelta(days=60)).strftime("%Y-%m-%d")

    for doc in docs:
        if doc["published_at"] < cutoff:
            continue

        url = doc.get("url", "")
        if url in seen_urls:
            continue

        title = doc.get("title", "").lower()
        is_dup = False
        for seen_title in seen_titles:
            if fuzz.ratio(title, seen_title) >= 92:
                is_dup = True
                break
        if is_dup:
            continue

        seen_urls.add(url)
        seen_titles.append(title)
        unique.append(doc)

    return unique


def fetch_all_news() -> List[Dict[str, Any]]:
    all_docs = []
    companies = load_companies()

    for company in companies:
        print(f"Fetching Google News for {company['name']}...")
        docs = fetch_google_news(company["name"])
        all_docs.extend(docs)
        time.sleep(0.5)

    for feed_key, feed_url in NEWS_FEEDS.items():
        if feed_key == "google_news":
            continue
        print(f"Fetching {feed_key}...")
        docs = fetch_feed(feed_url, feed_key.replace("_", " ").title())
        all_docs.extend(docs)
        time.sleep(1)

    unique_docs = deduplicate_docs(all_docs)
    print(f"Total news docs after dedup: {len(unique_docs)}")
    return unique_docs


if __name__ == "__main__":
    docs = fetch_all_news()
    print(f"Fetched {len(docs)} news documents")