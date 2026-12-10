from urllib.parse import urlparse
from typing import Optional


TRUST = {
    "results": 3,
    "filing": 3,
    "transcript": 3,
    "press_release": 3,
    "rbi_policy": 3,
    "cpi_release": 3,
    "official": 3,  # Added for declared_type
    "financials": 2,
    "news": 2,
    "live_feed": 1,
    "social": 1,
}

OFFICIAL_DOMAINS = {
    "rbi.org.in",
    "nseindia.com",
    "bseindia.com",
    "sebi.gov.in",
    "mospi.gov.in",
    "pib.gov.in",
}

REPUTABLE_NEWS_DOMAINS = {
    "economictimes.com",
    "cnbctv18.com",
    "moneycontrol.com",
    "livemint.com",
    "business-standard.com",
    "reuters.com",
    "bloomberg.com",
}


def _extract_host(url: Optional[str]) -> Optional[str]:
    if not url:
        return None
    try:
        parsed = urlparse(url)
        host = parsed.netloc.lower()
        if host.startswith("www."):
            host = host[4:]
        return host
    except Exception:
        return None


def _is_official_domain(host: Optional[str]) -> bool:
    if not host:
        return False
    for official in OFFICIAL_DOMAINS:
        if host == official or host.endswith("." + official):
            return True
    return False


def _is_reputable_news_domain(host: Optional[str]) -> bool:
    if not host:
        return False
    return any(host == domain or host.endswith("." + domain) for domain in REPUTABLE_NEWS_DOMAINS)


def effective_trust(source_type: str, declared_type: str, url: Optional[str]) -> int:
    """
    Determine effective trust based on verified source type.
    
    Rules:
    - Trust comes from the VERIFIED source type, never from what a submitter claims.
    - A live-feed item that declares itself "official/filing" keeps trust 1
      unless its URL host (exact match or subdomain) is in OFFICIAL_DOMAINS;
      then trust 3.
    - Manual docs (filings, transcripts, etc.) are primary sources -> trust 3
      regardless of URL.
    - If declared_type claims high trust (3) but source_type is not manual,
      verify URL against OFFICIAL_DOMAINS. Downgrade if not on allow-list.
    - Log the downgrade as a reason ("declared official but url not on allow-list").
    
    Args:
        source_type: The verified source type (e.g., "live_feed", "news", "financials", "manual")
        declared_type: The declared document type (may be untrusted)
        url: The source URL
    
    Returns:
        Effective trust level (1, 2, or 3)
    """
    base_trust = TRUST.get(source_type, 1)
    
    # Manual docs are always primary sources (trust 3)
    if source_type == "manual":
        return 3
    
    # If declared_type claims high trust (3) but source_type is not manual,
    # verify URL against OFFICIAL_DOMAINS
    declared_trust = TRUST.get(declared_type, 1)
    host = _extract_host(url)

    if source_type == "live_feed" and declared_type == "news" and _is_reputable_news_domain(host):
        return 2

    if declared_trust >= 3 and source_type != "manual":
        if _is_official_domain(host):
            return declared_trust
        # Downgrade: declared high-trust type but URL not on allow-list
        return base_trust
    
    # If source is live_feed or social and declares higher trust, check URL
    if source_type in ("live_feed", "social") and declared_trust > base_trust:
        if _is_official_domain(host):
            return declared_trust
        # Downgrade: declared higher trust but URL not on allow-list
        return base_trust
    
    return base_trust


def get_base_trust(source_type: str) -> int:
    """Get base trust for a source type."""
    return TRUST.get(source_type, 1)