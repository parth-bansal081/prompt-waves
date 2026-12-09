import logging
from urllib.parse import urlparse

logger = logging.getLogger(__name__)

TRUST = {
    "results": 3,
    "filing": 3,
    "transcript": 3,
    "press_release": 3,
    "rbi_policy": 3,
    "cpi_release": 3,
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

def _normalize_domain(domain: str) -> str:
    return domain.lower().strip().removeprefix("www.")

def _is_official_domain(url: str) -> bool:
    if not url:
        return False
    try:
        parsed = urlparse(url)
        domain = _normalize_domain(parsed.netloc)
        for official in OFFICIAL_DOMAINS:
            if domain == official or domain.endswith("." + official):
                return True
    except Exception:
        pass
    return False

def effective_trust(source_type: str, declared_type: str | None, url: str | None) -> int:
    base_trust = TRUST.get(source_type, 1)

    if base_trust >= 3:
        return 3

    if declared_type and TRUST.get(declared_type, 1) >= 3:
        if _is_official_domain(url or ""):
            logger.info(f"Declared type '{declared_type}' verified via official domain: {url}")
            return 3
        else:
            logger.warning(f"Declared '{declared_type}' but URL not on official allow-list: {url}")
            return 1

    return base_trust