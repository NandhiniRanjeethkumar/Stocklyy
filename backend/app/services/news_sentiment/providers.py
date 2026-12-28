"""
providers.py
============
Task 13.3 — Source-Specific Financial News & Official Announcement Providers

Implemented Providers:
  1. YahooFinanceNewsProvider      (Live news via yfinance; Yahoo personal/research ToS)
  2. SecEdgarAnnouncementProvider  (Live US official 8-K/6-K/10-K/10-Q filings; Public Domain)
  3. NSEAnnouncementProvider       (Live NSE corporate announcements; Exchange research/commercial rules)
  4. BSEAnnouncementProvider       (Live BSE corporate announcements; Exchange research/commercial rules)
  5. CompanyIRAnnouncementProvider (Official IR RSS/Atom autodiscovery from verified corporate domain)
  6. FinnhubNewsProvider           (Env-gated via FINNHUB_API_KEY; free 60 req/min personal-only)
  7. EODHDNewsProvider             (Env-gated via EODHD_API_KEY; free 20 req/day personal-only)

Rules:
  - Never invent articles or announcements.
  - Explicitly report `CREDENTIALS_REQUIRED`, `NOT_APPLICABLE`, `EMPTY`, `RATE_LIMITED`,
    `STALE`, `UNAVAILABLE`, or `ERROR` statuses.
  - Respect API rate limits, retries, TTL caches, and strict UTC ISO-8601 timestamps.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
import hashlib
import html
import os
import re
import threading
import time
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urljoin, urlparse
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup
import requests
import yfinance as yf


IST_TZ = ZoneInfo("Asia/Kolkata")

# Official SEC Form 8-K Item Code Descriptions (used only to enrich official SEC item numbers)
SEC_8K_ITEM_DESCRIPTIONS: Dict[str, str] = {
    "1.01": "Entry into a Material Definitive Agreement",
    "1.02": "Termination of a Material Definitive Agreement",
    "2.01": "Completion of Acquisition or Disposition of Assets",
    "2.02": "Results of Operations and Financial Condition",
    "2.05": "Costs Associated with Exit or Disposal Activities",
    "3.01": "Notice of Delisting or Failure to Satisfy Continued Listing Rule",
    "4.02": "Non-Reliance on Previously Issued Financial Statements",
    "5.02": "Departure/Election of Directors or Principal Officers",
    "7.01": "Regulation FD Disclosure",
    "8.01": "Other Events",
    "9.01": "Financial Statements and Exhibits",
}

MATERIAL_SEC_FORMS = {"8-K", "6-K", "10-K", "10-Q", "20-F", "DEF 14A", "SC 13D", "S-1"}


class _TTLCache:
    def __init__(self, max_entries: int = 256) -> None:
        self._lock = threading.Lock()
        self._store: Dict[str, Tuple[float, Any]] = {}
        self._max = max_entries

    def get(self, key: str, ttl_sec: float) -> Optional[Any]:
        now = time.monotonic()
        with self._lock:
            entry = self._store.get(key)
            if entry is None:
                return None
            ts, val = entry
            if (now - ts) >= ttl_sec:
                return None
            return val

    def set(self, key: str, value: Any) -> None:
        now = time.monotonic()
        with self._lock:
            if len(self._store) >= self._max:
                oldest = min(self._store, key=lambda k: self._store[k][0])
                self._store.pop(oldest, None)
            self._store[key] = (now, value)


class _RateLimiter:
    def __init__(self, min_interval_sec: float) -> None:
        self._lock = threading.Lock()
        self._min_interval = min_interval_sec
        self._last_ts = 0.0

    def wait(self) -> None:
        with self._lock:
            now = time.monotonic()
            delta = now - self._last_ts
            if delta < self._min_interval:
                time.sleep(self._min_interval - delta)
            self._last_ts = time.monotonic()


_PROVIDER_CACHE = _TTLCache(max_entries=512)
_SEC_LIMITER = _RateLimiter(0.13)      # <= ~7.7 req/sec (SEC cap: 10 req/sec)
_EXCHANGE_LIMITER = _RateLimiter(0.35) # polite interval for NSE/BSE endpoints
_FINNHUB_LIMITER = _RateLimiter(1.1)   # <= ~55 req/min (free tier cap: 60/min)
_EODHD_LIMITER = _RateLimiter(0.5)


class _RateLimitError(RuntimeError):
    """Internal sentinel when an upstream helper receives HTTP 429."""


def _get_env_config(name: str, default: str = "") -> str:
    """
    Read runtime configuration preferring explicit environment variables (including
    test `patch.dict(os.environ, ...)`), with fallback to `app.core.config.settings` (.env).
    """
    if name in os.environ:
        return (os.environ.get(name) or "").strip()
    try:
        from app.core.config import settings
        val = getattr(settings, name, None)
        if val is not None:
            return str(val).strip()
    except Exception:
        pass
    return default


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _strip_html(raw: Optional[str]) -> str:
    if not raw:
        return ""
    s = html.unescape(str(raw))
    if "<" in s and ">" in s:
        s = BeautifulSoup(s, "lxml").get_text(" ", strip=True)
    return re.sub(r"\s+", " ", s).strip()


def _parse_timestamp_utc(raw_val: Any, default_tz: Any = timezone.utc) -> Optional[str]:
    if raw_val is None or raw_val == "":
        return None
    if isinstance(raw_val, (int, float)):
        try:
            dt = datetime.fromtimestamp(float(raw_val), tz=timezone.utc)
            return dt.strftime("%Y-%m-%dT%H:%M:%SZ")
        except (ValueError, OSError, OverflowError):
            return None

    s = str(raw_val).strip()
    if not s:
        return None

    # Handle numeric strings (UNIX epoch)
    if re.fullmatch(r"\d{10}(\.\d+)?", s):
        try:
            dt = datetime.fromtimestamp(float(s), tz=timezone.utc)
            return dt.strftime("%Y-%m-%dT%H:%M:%SZ")
        except (ValueError, OSError):
            return None

    # ISO-8601 variants
    try:
        iso_candidate = s.replace("Z", "+00:00")
        dt = datetime.fromisoformat(iso_candidate)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=default_tz)
        return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        pass

    # Common NSE / BSE / date formats
    for fmt in (
        "%d-%b-%Y %H:%M:%S",
        "%Y-%m-%d %H:%M:%S",
        "%d-%m-%Y %H:%M:%S",
        "%Y-%m-%d",
        "%d-%b-%Y",
    ):
        try:
            dt = datetime.strptime(s, fmt).replace(tzinfo=default_tz)
            return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        except ValueError:
            continue

    # RFC 2822 (RSS pubDate)
    try:
        dt = parsedate_to_datetime(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=default_tz)
        return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    except (TypeError, ValueError, IndexError):
        return None


def _stable_item_id(source_id: str, ticker: str, title: str, url: str, pub_utc: Optional[str]) -> str:
    raw = f"{source_id}|{ticker}|{title}|{url}|{pub_utc or ''}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def _root_symbol(normalized_symbol: str) -> str:
    sym = normalized_symbol.strip().upper()
    if sym.endswith(".NS") or sym.endswith(".BO"):
        return sym[:-3]
    return sym


def _http_get_with_retry(
    url: str,
    *,
    headers: Optional[Dict[str, str]] = None,
    params: Optional[Dict[str, Any]] = None,
    timeout: float = 12.0,
    max_attempts: int = 2,
    limiter: Optional[_RateLimiter] = None,
) -> requests.Response:
    last_exc: Optional[Exception] = None
    for attempt in range(1, max(1, max_attempts) + 1):
        if limiter is not None:
            limiter.wait()
        try:
            resp = requests.get(url, headers=headers, params=params, timeout=timeout)
            if resp.status_code in (429, 500, 502, 503, 504) and attempt < max_attempts:
                time.sleep(0.35 * attempt)
                continue
            return resp
        except requests.RequestException as exc:
            last_exc = exc
            if attempt < max_attempts:
                time.sleep(0.35 * attempt)
                continue
            raise
    assert last_exc is not None
    raise last_exc


def _check_entity_relevance(text: str, normalized_symbol: str, company_name: Optional[str]) -> bool:
    hay = text.upper()
    root = _root_symbol(normalized_symbol)
    if normalized_symbol.upper() in hay or f"${root}" in hay or re.search(rf"\b{re.escape(root)}\b", hay):
        return True
    if company_name:
        clean_words = [
            w for w in re.split(r"[^A-Za-z0-9]+", company_name.upper())
            if len(w) >= 4 and w not in {"LIMITED", "LTD", "CORP", "CORPORATION", "INC", "INDIA", "INDUSTRIES", "GROUP", "PLC"}
        ]
        if any(re.search(rf"\b{re.escape(w)}\b", hay) for w in clean_words[:2]):
            return True
    return False


# ---------------------------------------------------------------------------
# 1. Yahoo Finance Live News Provider
# ---------------------------------------------------------------------------

class YahooFinanceNewsProvider:
    provider_id = "yahoo_finance_news"
    provider_name = "Yahoo Finance News (yfinance)"
    source_kind = "news"
    permission_tier = "research_non_commercial"
    license_note = (
        "yfinance is Apache-2.0, but Yahoo Finance news content is restricted to personal / "
        "non-commercial research per Yahoo Terms of Service; requires commercial feed upgrade for SaaS."
    )

    def fetch(
        self,
        *,
        normalized_symbol: str,
        market: str,
        company_name: Optional[str],
        window_days: int = 30,
        max_items: int = 20,
    ) -> Dict[str, Any]:
        cache_key = f"{self.provider_id}::{normalized_symbol}"
        retrieved_utc = _now_utc().strftime("%Y-%m-%dT%H:%M:%SZ")

        raw_list = _PROVIDER_CACHE.get(cache_key, ttl_sec=300.0)
        cached_hit = raw_list is not None
        if raw_list is None:
            last_exc: Optional[Exception] = None
            for attempt in range(1, 3):
                try:
                    raw_list = yf.Ticker(normalized_symbol).news or []
                    break
                except Exception as exc:
                    last_exc = exc
                    if attempt < 2:
                        time.sleep(0.35)
            if raw_list is None:
                return self._envelope(
                    status="UNAVAILABLE",
                    status_detail=f"Yahoo Finance news retrieval failed for {normalized_symbol}: {last_exc}",
                    items=[],
                    cached=False,
                )
            _PROVIDER_CACHE.set(cache_key, raw_list)

        if not raw_list:
            return self._envelope(
                status="EMPTY",
                status_detail=f"Yahoo Finance returned 0 news items for {normalized_symbol}.",
                items=[],
                cached=cached_hit,
            )

        cutoff_dt = _now_utc() - timedelta(days=window_days)
        items: List[Dict[str, Any]] = []
        stale_filtered = 0

        for entry in raw_list:
            if not isinstance(entry, dict):
                continue
            c = entry.get("content") if isinstance(entry.get("content"), dict) else entry
            title = _strip_html(c.get("title"))
            summary = _strip_html(c.get("summary") or c.get("description"))
            if not title and not summary:
                continue

            pub_utc = _parse_timestamp_utc(c.get("pubDate") or c.get("displayTime") or entry.get("providerPublishTime"))
            if pub_utc:
                pub_dt = datetime.fromisoformat(pub_utc.replace("Z", "+00:00"))
                if pub_dt < cutoff_dt:
                    stale_filtered += 1
                    continue

            url = (
                (c.get("canonicalUrl") or {}).get("url")
                or (c.get("clickThroughUrl") or {}).get("url")
                or entry.get("link")
                or ""
            )
            publisher = (
                (c.get("provider") or {}).get("displayName")
                or entry.get("publisher")
                or "Yahoo Finance"
            )
            raw_text = f"{title}. {summary}".strip(". ") if summary and summary != title else title
            entity_match = _check_entity_relevance(raw_text, normalized_symbol, company_name)

            items.append({
                "item_id": _stable_item_id(self.provider_id, normalized_symbol, title, url, pub_utc),
                "ticker": normalized_symbol,
                "market": market,
                "company_name": company_name or normalized_symbol,
                "source_id": self.provider_id,
                "source_name": self.provider_name,
                "source_type": self.source_kind,
                "publisher": str(publisher),
                "title": title,
                "raw_text": raw_text,
                "url": str(url),
                "published_at_utc": pub_utc,
                "retrieved_at_utc": retrieved_utc,
                "permission_tier": self.permission_tier,
                "metadata": {
                    "content_type": c.get("contentType", "STORY"),
                    "entity_match": entity_match,
                },
            })
            if len(items) >= max_items:
                break

        if not items and stale_filtered > 0:
            return self._envelope(
                status="STALE",
                status_detail=f"All {stale_filtered} Yahoo Finance items for {normalized_symbol} are older than {window_days} days.",
                items=[],
                cached=cached_hit,
            )

        return self._envelope(
            status="AVAILABLE" if items else "EMPTY",
            status_detail=f"Retrieved {len(items)} Yahoo Finance items within {window_days}d window.",
            items=items,
            cached=cached_hit,
        )

    def _envelope(self, *, status: str, status_detail: str, items: List[Dict[str, Any]], cached: bool) -> Dict[str, Any]:
        return {
            "provider_id": self.provider_id,
            "provider_name": self.provider_name,
            "source_kind": self.source_kind,
            "permission_tier": self.permission_tier,
            "license_note": self.license_note,
            "status": status,
            "status_detail": status_detail,
            "item_count": len(items),
            "cached": cached,
            "items": items,
        }


# ---------------------------------------------------------------------------
# 2. SEC EDGAR Official Filings Provider (Public Domain — US Equities & ADRs)
# ---------------------------------------------------------------------------

class SecEdgarAnnouncementProvider:
    provider_id = "sec_edgar"
    provider_name = "SEC EDGAR Official Filings"
    source_kind = "official_announcement"
    permission_tier = "public_domain"
    license_note = "US SEC EDGAR public REST API (data.sec.gov): Public Domain, zero API key; requires User-Agent & <=10 req/s."

    def _sec_headers(self) -> Dict[str, str]:
        ua = _get_env_config("SEC_EDGAR_USER_AGENT", "StocklyResearchAgent/1.0 research@stockly.local") or "StocklyResearchAgent/1.0 research@stockly.local"
        return {"User-Agent": ua, "Accept-Encoding": "gzip, deflate"}

    def _lookup_cik(self, bare_ticker: str) -> Optional[Tuple[int, str]]:
        mapping = _PROVIDER_CACHE.get("sec_company_tickers_map", ttl_sec=86400.0)
        if mapping is None:
            resp = _http_get_with_retry(
                "https://www.sec.gov/files/company_tickers.json",
                headers=self._sec_headers(),
                timeout=15.0,
                limiter=_SEC_LIMITER,
            )
            resp.raise_for_status()
            raw_json = resp.json()
            built: Dict[str, Tuple[int, str]] = {}
            for entry in raw_json.values():
                t = str(entry.get("ticker", "")).strip().upper()
                cik = entry.get("cik_str")
                title = str(entry.get("title", "")).strip()
                if t and cik is not None:
                    built[t] = (int(cik), title)
            _PROVIDER_CACHE.set("sec_company_tickers_map", built)
            mapping = built
        return mapping.get(bare_ticker.upper())

    def fetch(
        self,
        *,
        normalized_symbol: str,
        market: str,
        company_name: Optional[str],
        window_days: int = 90,
        max_items: int = 15,
    ) -> Dict[str, Any]:
        if market not in ("NASDAQ", "NYSE"):
            return self._envelope(
                status="NOT_APPLICABLE",
                status_detail=f"SEC EDGAR applies to US-listed securities/ADRs; skipped for {market} symbol {normalized_symbol}.",
                items=[],
                cached=False,
            )

        bare = _root_symbol(normalized_symbol)
        retrieved_utc = _now_utc().strftime("%Y-%m-%dT%H:%M:%SZ")

        try:
            cik_info = self._lookup_cik(bare)
        except Exception as exc:
            return self._envelope(
                status="UNAVAILABLE",
                status_detail=f"Failed loading SEC CIK mapping for {bare}: {exc}",
                items=[],
                cached=False,
            )

        if cik_info is None:
            return self._envelope(
                status="NOT_APPLICABLE",
                status_detail=f"No SEC EDGAR CIK found for ticker {bare}.",
                items=[],
                cached=False,
            )

        cik_int, sec_title = cik_info
        cik_padded = f"{cik_int:010d}"
        cache_key = f"{self.provider_id}::{cik_padded}"
        sub_json = _PROVIDER_CACHE.get(cache_key, ttl_sec=600.0)
        cached_hit = sub_json is not None

        if sub_json is None:
            try:
                resp = _http_get_with_retry(
                    f"https://data.sec.gov/submissions/CIK{cik_padded}.json",
                    headers=self._sec_headers(),
                    timeout=15.0,
                    limiter=_SEC_LIMITER,
                )
                if resp.status_code == 429:
                    return self._envelope(
                        status="RATE_LIMITED",
                        status_detail="SEC EDGAR rate limit reached (HTTP 429).",
                        items=[],
                        cached=False,
                    )
                resp.raise_for_status()
                sub_json = resp.json()
                _PROVIDER_CACHE.set(cache_key, sub_json)
            except Exception as exc:
                return self._envelope(
                    status="UNAVAILABLE",
                    status_detail=f"SEC EDGAR submission lookup failed for CIK {cik_padded}: {exc}",
                    items=[],
                    cached=False,
                )

        recent = ((sub_json or {}).get("filings") or {}).get("recent") or {}
        forms = recent.get("form") or []
        dates = recent.get("filingDate") or []
        acc_dates = recent.get("acceptanceDateTime") or []
        acc_nums = recent.get("accessionNumber") or []
        prim_docs = recent.get("primaryDocument") or []
        prim_descs = recent.get("primaryDocDescription") or []
        items_col = recent.get("items") or []

        cutoff_dt = _now_utc() - timedelta(days=window_days)
        items: List[Dict[str, Any]] = []
        stale_material = 0

        for idx, form in enumerate(forms):
            form_clean = str(form or "").strip().upper()
            if form_clean not in MATERIAL_SEC_FORMS:
                continue

            raw_ts = acc_dates[idx] if idx < len(acc_dates) and acc_dates[idx] else (dates[idx] if idx < len(dates) else None)
            pub_utc = _parse_timestamp_utc(raw_ts, default_tz=timezone.utc)
            if pub_utc:
                pub_dt = datetime.fromisoformat(pub_utc.replace("Z", "+00:00"))
                if pub_dt < cutoff_dt:
                    stale_material += 1
                    continue

            acc_no = str(acc_nums[idx] if idx < len(acc_nums) else "")
            acc_nodash = acc_no.replace("-", "")
            prim_doc = str(prim_docs[idx] if idx < len(prim_docs) else "")
            url = (
                f"https://www.sec.gov/Archives/edgar/data/{cik_int}/{acc_nodash}/{prim_doc}"
                if acc_nodash and prim_doc
                else f"https://www.sec.gov/edgar/browse/?CIK={cik_padded}"
            )
            desc = _strip_html(prim_descs[idx] if idx < len(prim_descs) else "")
            raw_items_str = str(items_col[idx] if idx < len(items_col) else "").strip()
            item_labels = [
                f"Item {code.strip()}: {SEC_8K_ITEM_DESCRIPTIONS[code.strip()]}"
                for code in raw_items_str.split(",")
                if code.strip() in SEC_8K_ITEM_DESCRIPTIONS
            ]

            entity_label = sec_title or company_name or bare
            title = f"{entity_label} filed Form {form_clean}"
            if desc and desc.upper() != form_clean:
                title = f"{title} — {desc}"
            body_parts = [title]
            if item_labels:
                body_parts.append("Items disclosed: " + "; ".join(item_labels))
            raw_text = ". ".join(body_parts)

            items.append({
                "item_id": _stable_item_id(self.provider_id, normalized_symbol, title, url, pub_utc),
                "ticker": normalized_symbol,
                "market": market,
                "company_name": entity_label,
                "source_id": self.provider_id,
                "source_name": self.provider_name,
                "source_type": self.source_kind,
                "publisher": "U.S. SEC EDGAR",
                "title": title,
                "raw_text": raw_text,
                "url": url,
                "published_at_utc": pub_utc,
                "retrieved_at_utc": retrieved_utc,
                "permission_tier": self.permission_tier,
                "metadata": {
                    "cik": cik_padded,
                    "form": form_clean,
                    "accession_number": acc_no,
                    "items": raw_items_str,
                },
            })
            if len(items) >= max_items:
                break

        if not items and stale_material > 0:
            return self._envelope(
                status="STALE",
                status_detail=f"Found {stale_material} SEC material filings for {bare}, all older than {window_days} days.",
                items=[],
                cached=cached_hit,
            )

        return self._envelope(
            status="AVAILABLE" if items else "EMPTY",
            status_detail=f"Retrieved {len(items)} SEC EDGAR material filings for {bare} within {window_days}d.",
            items=items,
            cached=cached_hit,
        )

    def _envelope(self, *, status: str, status_detail: str, items: List[Dict[str, Any]], cached: bool) -> Dict[str, Any]:
        return {
            "provider_id": self.provider_id,
            "provider_name": self.provider_name,
            "source_kind": self.source_kind,
            "permission_tier": self.permission_tier,
            "license_note": self.license_note,
            "status": status,
            "status_detail": status_detail,
            "item_count": len(items),
            "cached": cached,
            "items": items,
        }


# ---------------------------------------------------------------------------
# 3. NSE Corporate Announcements Provider
# ---------------------------------------------------------------------------

class NSEAnnouncementProvider:
    provider_id = "nse_announcements"
    provider_name = "NSE India Corporate Announcements"
    source_kind = "official_announcement"
    permission_tier = "exchange_commercial_license_required"
    license_note = (
        "Official NSE India exchange filings (nseindia.com / nsearchives.nseindia.com): "
        "public lookup for research/auditing; commercial app redistribution requires NSE Data & Analytics vendor license."
    )

    def fetch(
        self,
        *,
        normalized_symbol: str,
        market: str,
        company_name: Optional[str],
        window_days: int = 30,
        max_items: int = 20,
    ) -> Dict[str, Any]:
        if market != "NSE":
            return self._envelope(
                status="NOT_APPLICABLE",
                status_detail=f"NSE corporate announcements skipped for {market} symbol {normalized_symbol}.",
                items=[],
                cached=False,
            )

        root = _root_symbol(normalized_symbol)
        now_ist = _now_utc().astimezone(IST_TZ)
        from_ist = now_ist - timedelta(days=window_days)
        from_str = from_ist.strftime("%d-%m-%Y")
        to_str = now_ist.strftime("%d-%m-%Y")
        cache_key = f"{self.provider_id}::{root}::{from_str}::{to_str}"
        retrieved_utc = _now_utc().strftime("%Y-%m-%dT%H:%M:%SZ")

        data = _PROVIDER_CACHE.get(cache_key, ttl_sec=300.0)
        cached_hit = data is not None
        if data is None:
            url = "https://www.nseindia.com/api/corporate-announcements"
            params = {
                "index": "equities",
                "symbol": root,
                "from_date": from_str,
                "to_date": to_str,
            }
            headers = {
                "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
                "Accept": "application/json,text/plain,*/*",
                "Referer": "https://www.nseindia.com/companies-listing/corporate-filings-announcements",
            }
            try:
                resp = _http_get_with_retry(url, headers=headers, params=params, timeout=12.0, limiter=_EXCHANGE_LIMITER)
                if resp.status_code in (401, 403):
                    return self._envelope(
                        status="UNAVAILABLE",
                        status_detail=f"NSE corporate announcements endpoint returned HTTP {resp.status_code} (access/WAF gated).",
                        items=[],
                        cached=False,
                    )
                if resp.status_code == 429:
                    return self._envelope(
                        status="RATE_LIMITED",
                        status_detail="NSE corporate announcements endpoint rate-limited (HTTP 429).",
                        items=[],
                        cached=False,
                    )
                resp.raise_for_status()
                ctype = (resp.headers.get("Content-Type") or "").lower()
                if "json" not in ctype:
                    return self._envelope(
                        status="UNAVAILABLE",
                        status_detail=f"NSE returned non-JSON response ({ctype}); likely bot-challenge page.",
                        items=[],
                        cached=False,
                    )
                data = resp.json()
                _PROVIDER_CACHE.set(cache_key, data)
            except Exception as exc:
                return self._envelope(
                    status="UNAVAILABLE",
                    status_detail=f"NSE corporate announcements retrieval failed for {root}: {exc}",
                    items=[],
                    cached=False,
                )

        if not isinstance(data, list) or len(data) == 0:
            return self._envelope(
                status="EMPTY",
                status_detail=f"NSE returned 0 corporate announcements for {root} between {from_str} and {to_str}.",
                items=[],
                cached=cached_hit,
            )

        cutoff_dt = _now_utc() - timedelta(days=window_days)
        items: List[Dict[str, Any]] = []
        stale_filtered = 0
        for row in data[:max_items]:
            if not isinstance(row, dict):
                continue
            subject = _strip_html(row.get("desc"))
            body = _strip_html(row.get("attchmntText"))
            title = subject or body[:120]
            if not title and not body:
                continue

            pub_utc = _parse_timestamp_utc(row.get("sort_date") or row.get("an_dt"), default_tz=IST_TZ)
            if pub_utc:
                pub_dt = datetime.fromisoformat(pub_utc.replace("Z", "+00:00"))
                if pub_dt < cutoff_dt:
                    stale_filtered += 1
                    continue
            att_url = str(row.get("attchmntFile") or "https://www.nseindia.com/companies-listing/corporate-filings-announcements")
            raw_text = f"{title}. {body}".strip(". ") if body and body != title else title
            entity_label = str(row.get("sm_name") or company_name or normalized_symbol)

            items.append({
                "item_id": _stable_item_id(self.provider_id, normalized_symbol, title, att_url, pub_utc),
                "ticker": normalized_symbol,
                "market": market,
                "company_name": entity_label,
                "source_id": self.provider_id,
                "source_name": self.provider_name,
                "source_type": self.source_kind,
                "publisher": "National Stock Exchange of India (NSE)",
                "title": title,
                "raw_text": raw_text,
                "url": att_url,
                "published_at_utc": pub_utc,
                "retrieved_at_utc": retrieved_utc,
                "permission_tier": self.permission_tier,
                "metadata": {
                    "seq_id": row.get("seq_id"),
                    "isin": row.get("sm_isin"),
                    "industry": row.get("smIndustry"),
                    "attachment_size": row.get("fileSize") or row.get("attFileSize"),
                },
            })

        if not items and stale_filtered > 0:
            return self._envelope(
                status="STALE",
                status_detail=f"All {stale_filtered} NSE corporate announcements for {root} are older than {window_days} days.",
                items=[],
                cached=cached_hit,
            )

        return self._envelope(
            status="AVAILABLE" if items else "EMPTY",
            status_detail=f"Retrieved {len(items)} NSE corporate announcements for {root} within {window_days}d.",
            items=items,
            cached=cached_hit,
        )

    def _envelope(self, *, status: str, status_detail: str, items: List[Dict[str, Any]], cached: bool) -> Dict[str, Any]:
        return {
            "provider_id": self.provider_id,
            "provider_name": self.provider_name,
            "source_kind": self.source_kind,
            "permission_tier": self.permission_tier,
            "license_note": self.license_note,
            "status": status,
            "status_detail": status_detail,
            "item_count": len(items),
            "cached": cached,
            "items": items,
        }


# ---------------------------------------------------------------------------
# 4. BSE Corporate Announcements Provider
# ---------------------------------------------------------------------------

class BSEAnnouncementProvider:
    provider_id = "bse_announcements"
    provider_name = "BSE India Corporate Announcements"
    source_kind = "official_announcement"
    permission_tier = "exchange_commercial_license_required"
    license_note = (
        "Official BSE India exchange announcements (api.bseindia.com): research verification permitted; "
        "commercial app redistribution requires formal BSE vendor agreement."
    )

    def _headers(self) -> Dict[str, str]:
        return {
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
            "Referer": "https://www.bseindia.com/",
            "Accept": "application/json,text/plain,*/*",
        }

    def _lookup_scrip_code(self, root: str) -> Optional[str]:
        if re.fullmatch(r"\d{6}", root):
            return root
        cache_key = f"bse_scrip::{root.upper()}"
        cached = _PROVIDER_CACHE.get(cache_key, ttl_sec=21600.0)
        if cached is not None:
            return cached

        resp = _http_get_with_retry(
            "https://api.bseindia.com/BseIndiaAPI/api/PeerSmartSearch/w",
            headers=self._headers(),
            params={"Type": "SS", "text": root},
            timeout=10.0,
            limiter=_EXCHANGE_LIMITER,
        )
        if resp.status_code == 429:
            raise _RateLimitError("BSE scrip lookup rate-limited (HTTP 429).")
        if not resp.ok:
            return None

        html_text = resp.text or ""
        # Prefer exact symbol match inside `<span>SYMBOL   ISIN   SCRIP_CD</span>`
        soup = BeautifulSoup(html_text, "lxml")
        for li in soup.find_all("li"):
            span_txt = li.find("span").get_text(" ", strip=True) if li.find("span") else ""
            tokens = span_txt.split()
            if tokens and tokens[0].upper() == root.upper():
                for tok in tokens:
                    if re.fullmatch(r"\d{6}", tok):
                        _PROVIDER_CACHE.set(cache_key, tok)
                        return tok
            onclick = li.get("ng-click") or ""
            m = re.search(r"liclick\('(\d{6})'", onclick)
            if m and tokens and tokens[0].upper() == root.upper():
                _PROVIDER_CACHE.set(cache_key, m.group(1))
                return m.group(1)

        # Fallback: first 6-digit scrip from `liclick('XXXXXX', ...)`
        m_first = re.search(r"liclick\('(\d{6})'", html_text)
        if m_first:
            _PROVIDER_CACHE.set(cache_key, m_first.group(1))
            return m_first.group(1)
        return None

    def fetch(
        self,
        *,
        normalized_symbol: str,
        market: str,
        company_name: Optional[str],
        window_days: int = 30,
        max_items: int = 20,
    ) -> Dict[str, Any]:
        if market not in ("BSE", "NSE"):
            return self._envelope(
                status="NOT_APPLICABLE",
                status_detail=f"BSE announcements apply to Indian equities; skipped for {market} symbol {normalized_symbol}.",
                items=[],
                cached=False,
            )

        root = _root_symbol(normalized_symbol)
        retrieved_utc = _now_utc().strftime("%Y-%m-%dT%H:%M:%SZ")

        try:
            scrip_cd = self._lookup_scrip_code(root)
        except _RateLimitError as exc:
            return self._envelope(
                status="RATE_LIMITED",
                status_detail=str(exc),
                items=[],
                cached=False,
            )
        except Exception as exc:
            return self._envelope(
                status="UNAVAILABLE",
                status_detail=f"BSE scrip code resolution failed for {root}: {exc}",
                items=[],
                cached=False,
            )

        if not scrip_cd:
            return self._envelope(
                status="UNAVAILABLE",
                status_detail=f"Unable to map {normalized_symbol} to a 6-digit BSE scrip code.",
                items=[],
                cached=False,
            )

        now_ist = _now_utc().astimezone(IST_TZ)
        from_ist = now_ist - timedelta(days=window_days)
        prev_str = from_ist.strftime("%Y%m%d")
        to_str = now_ist.strftime("%Y%m%d")
        cache_key = f"{self.provider_id}::{scrip_cd}::{prev_str}::{to_str}"

        payload = _PROVIDER_CACHE.get(cache_key, ttl_sec=300.0)
        cached_hit = payload is not None
        if payload is None:
            try:
                resp = _http_get_with_retry(
                    "https://api.bseindia.com/BseIndiaAPI/api/AnnSubCategoryGetData/w",
                    headers=self._headers(),
                    params={
                        "pageno": 1,
                        "strCat": -1,
                        "strPrevDate": prev_str,
                        "strScrip": scrip_cd,
                        "strSearch": "P",
                        "strToDate": to_str,
                        "strType": "C",
                        "subcategory": -1,
                    },
                    timeout=12.0,
                    limiter=_EXCHANGE_LIMITER,
                )
                if resp.status_code in (401, 403):
                    return self._envelope(
                        status="UNAVAILABLE",
                        status_detail=f"BSE announcements endpoint returned HTTP {resp.status_code}.",
                        items=[],
                        cached=False,
                    )
                if resp.status_code == 429:
                    return self._envelope(
                        status="RATE_LIMITED",
                        status_detail="BSE announcements endpoint rate-limited (HTTP 429).",
                        items=[],
                        cached=False,
                    )
                resp.raise_for_status()
                payload = resp.json()
                if not isinstance(payload, dict):
                    return self._envelope(
                        status="UNAVAILABLE",
                        status_detail=f"BSE announcements returned unexpected JSON payload type {type(payload).__name__}.",
                        items=[],
                        cached=False,
                    )
                _PROVIDER_CACHE.set(cache_key, payload)
            except Exception as exc:
                return self._envelope(
                    status="UNAVAILABLE",
                    status_detail=f"BSE corporate announcements lookup failed for scrip {scrip_cd}: {exc}",
                    items=[],
                    cached=False,
                )

        rows = (payload or {}).get("Table") or []
        if not rows:
            return self._envelope(
                status="EMPTY",
                status_detail=f"BSE returned 0 announcements for scrip {scrip_cd} ({root}) within {window_days}d.",
                items=[],
                cached=cached_hit,
            )

        cutoff_dt = _now_utc() - timedelta(days=window_days)
        items: List[Dict[str, Any]] = []
        stale_filtered = 0
        for row in rows[:max_items]:
            if not isinstance(row, dict):
                continue
            sub = _strip_html(row.get("NEWSSUB"))
            headline = _strip_html(row.get("HEADLINE"))
            title = sub or headline
            if not title and not headline:
                continue

            pub_utc = _parse_timestamp_utc(row.get("DT_TM") or row.get("NEWS_DT"), default_tz=IST_TZ)
            if pub_utc:
                pub_dt = datetime.fromisoformat(pub_utc.replace("Z", "+00:00"))
                if pub_dt < cutoff_dt:
                    stale_filtered += 1
                    continue
            att = str(row.get("ATTACHMENTNAME") or "").strip()
            url = (
                f"https://www.bseindia.com/xml-data/corpfiling/AttachLive/{att}"
                if att
                else str(row.get("NSURL") or f"https://www.bseindia.com/stock-share-price/stock/{scrip_cd}/")
            )
            raw_text = f"{title}. {headline}".strip(". ") if headline and headline != title else title
            entity_label = str(row.get("SLONGNAME") or company_name or normalized_symbol).strip()

            items.append({
                "item_id": _stable_item_id(self.provider_id, normalized_symbol, title, url, pub_utc),
                "ticker": normalized_symbol,
                "market": market,
                "company_name": entity_label,
                "source_id": self.provider_id,
                "source_name": self.provider_name,
                "source_type": self.source_kind,
                "publisher": "Bombay Stock Exchange (BSE)",
                "title": title,
                "raw_text": raw_text,
                "url": url,
                "published_at_utc": pub_utc,
                "retrieved_at_utc": retrieved_utc,
                "permission_tier": self.permission_tier,
                "metadata": {
                    "scrip_cd": scrip_cd,
                    "news_id": row.get("NEWSID"),
                    "category": row.get("CATEGORYNAME"),
                    "subcategory": row.get("SUBCATNAME"),
                },
            })

        if not items and stale_filtered > 0:
            return self._envelope(
                status="STALE",
                status_detail=f"All {stale_filtered} BSE announcements for scrip {scrip_cd} are older than {window_days} days.",
                items=[],
                cached=cached_hit,
            )

        return self._envelope(
            status="AVAILABLE" if items else "EMPTY",
            status_detail=f"Retrieved {len(items)} BSE corporate announcements for scrip {scrip_cd} ({root}).",
            items=items,
            cached=cached_hit,
        )

    def _envelope(self, *, status: str, status_detail: str, items: List[Dict[str, Any]], cached: bool) -> Dict[str, Any]:
        return {
            "provider_id": self.provider_id,
            "provider_name": self.provider_name,
            "source_kind": self.source_kind,
            "permission_tier": self.permission_tier,
            "license_note": self.license_note,
            "status": status,
            "status_detail": status_detail,
            "item_count": len(items),
            "cached": cached,
            "items": items,
        }


# ---------------------------------------------------------------------------
# 5. Company Investor Relations RSS/Atom Discovery Provider
# ---------------------------------------------------------------------------

class CompanyIRAnnouncementProvider:
    provider_id = "company_ir"
    provider_name = "Company Investor Relations Feed"
    source_kind = "investor_relations"
    permission_tier = "official_corporate_public"
    license_note = (
        "Reads public RSS/Atom feeds explicitly published by a company's official corporate domain "
        "without scraping non-feed pages or bypassing access controls."
    )

    def _discover_feed_url(self, website_url: str) -> Optional[str]:
        if not website_url:
            return None
        parsed = urlparse(website_url)
        if parsed.scheme not in ("http", "https"):
            return None
        base = f"{parsed.scheme}://{parsed.netloc}"
        candidate_pages = [website_url, f"{base}/investors", f"{base}/newsroom"]
        headers = {"User-Agent": "StocklyResearchAgent/1.0 (IR Feed Discovery)"}

        for page_url in candidate_pages:
            try:
                resp = _http_get_with_retry(page_url, headers=headers, timeout=6.0, max_attempts=1)
                if not resp.ok:
                    continue
                ctype = (resp.headers.get("Content-Type") or "").lower()
                if "xml" in ctype or "rss" in ctype or "atom" in ctype:
                    return page_url
                if "html" in ctype:
                    soup = BeautifulSoup(resp.text[:120000], "lxml")
                    link = soup.find("link", attrs={"rel": lambda r: r and "alternate" in str(r).lower(), "type": lambda t: t and ("rss" in str(t).lower() or "atom" in str(t).lower())})
                    if link and link.get("href"):
                        return urljoin(page_url, str(link["href"]))
            except Exception:
                continue
        return None

    def fetch(
        self,
        *,
        normalized_symbol: str,
        market: str,
        company_name: Optional[str],
        website_url: Optional[str] = None,
        ir_feed_url: Optional[str] = None,
        window_days: int = 90,
        max_items: int = 10,
    ) -> Dict[str, Any]:
        retrieved_utc = _now_utc().strftime("%Y-%m-%dT%H:%M:%SZ")
        feed_url = ir_feed_url
        if not feed_url and website_url:
            cache_k = f"ir_feed::{normalized_symbol}"
            feed_url = _PROVIDER_CACHE.get(cache_k, ttl_sec=21600.0)
            if feed_url is None:
                feed_url = self._discover_feed_url(website_url) or ""
                _PROVIDER_CACHE.set(cache_k, feed_url)

        if not feed_url:
            return self._envelope(
                status="UNAVAILABLE",
                status_detail=(
                    f"No machine-readable official IR RSS/Atom feed discovered for {normalized_symbol}; "
                    "official filings are covered via SEC EDGAR (US) or NSE/BSE (India)."
                ),
                items=[],
                cached=False,
            )

        try:
            resp = _http_get_with_retry(
                feed_url,
                headers={"User-Agent": "StocklyResearchAgent/1.0"},
                timeout=8.0,
            )
            if resp.status_code == 429:
                return self._envelope(
                    status="RATE_LIMITED",
                    status_detail=f"IR RSS/Atom feed rate-limited (HTTP 429) at {feed_url}.",
                    items=[],
                    cached=False,
                )
            if resp.status_code in (401, 403):
                return self._envelope(
                    status="UNAVAILABLE",
                    status_detail=f"IR RSS/Atom feed returned HTTP {resp.status_code} at {feed_url}.",
                    items=[],
                    cached=False,
                )
            resp.raise_for_status()
            root_xml = ET.fromstring(resp.text)
        except Exception as exc:
            return self._envelope(
                status="UNAVAILABLE",
                status_detail=f"Failed parsing IR RSS/Atom feed ({feed_url}): {exc}",
                items=[],
                cached=False,
            )

        cutoff_dt = _now_utc() - timedelta(days=window_days)
        raw_entries = root_xml.findall(".//item") or root_xml.findall(".//{http://www.w3.org/2005/Atom}entry")
        items: List[Dict[str, Any]] = []
        stale_filtered = 0

        for entry in raw_entries:
            title = _strip_html(
                entry.findtext("title")
                or entry.findtext("{http://www.w3.org/2005/Atom}title")
            )
            desc = _strip_html(
                entry.findtext("description")
                or entry.findtext("{http://www.w3.org/2005/Atom}summary")
                or entry.findtext("{http://www.w3.org/2005/Atom}content")
            )
            link_el = entry.find("link")
            if link_el is None:
                link_el = entry.find("{http://www.w3.org/2005/Atom}link")
            link = ""
            if link_el is not None:
                raw_href = (link_el.get("href") or link_el.text or "").strip()
                link = urljoin(feed_url, raw_href) if raw_href else ""
            pub_raw = (
                entry.findtext("pubDate")
                or entry.findtext("{http://www.w3.org/2005/Atom}published")
                or entry.findtext("{http://www.w3.org/2005/Atom}updated")
            )
            pub_utc = _parse_timestamp_utc(pub_raw)
            if pub_utc:
                if datetime.fromisoformat(pub_utc.replace("Z", "+00:00")) < cutoff_dt:
                    stale_filtered += 1
                    continue
            if not title and not desc:
                continue

            raw_text = f"{title}. {desc}".strip(". ") if desc and desc != title else title
            items.append({
                "item_id": _stable_item_id(self.provider_id, normalized_symbol, title, link, pub_utc),
                "ticker": normalized_symbol,
                "market": market,
                "company_name": company_name or normalized_symbol,
                "source_id": self.provider_id,
                "source_name": self.provider_name,
                "source_type": self.source_kind,
                "publisher": company_name or normalized_symbol,
                "title": title,
                "raw_text": raw_text,
                "url": link or feed_url,
                "published_at_utc": pub_utc,
                "retrieved_at_utc": retrieved_utc,
                "permission_tier": self.permission_tier,
                "metadata": {"feed_url": feed_url},
            })
            if len(items) >= max_items:
                break

        if not items and stale_filtered > 0:
            return self._envelope(
                status="STALE",
                status_detail=f"All {stale_filtered} official IR entries from {feed_url} are older than {window_days} days.",
                items=[],
                cached=False,
            )

        return self._envelope(
            status="AVAILABLE" if items else "EMPTY",
            status_detail=f"Retrieved {len(items)} official IR feed announcements from {feed_url}.",
            items=items,
            cached=False,
        )

    def _envelope(self, *, status: str, status_detail: str, items: List[Dict[str, Any]], cached: bool) -> Dict[str, Any]:
        return {
            "provider_id": self.provider_id,
            "provider_name": self.provider_name,
            "source_kind": self.source_kind,
            "permission_tier": self.permission_tier,
            "license_note": self.license_note,
            "status": status,
            "status_detail": status_detail,
            "item_count": len(items),
            "cached": cached,
            "items": items,
        }


# ---------------------------------------------------------------------------
# 6 & 7. Credential-Gated Commercial News APIs (Finnhub & EODHD)
# ---------------------------------------------------------------------------

class FinnhubNewsProvider:
    provider_id = "finnhub_company_news"
    provider_name = "Finnhub Company News API"
    source_kind = "news"
    permission_tier = "credentials_required_personal_or_commercial_license"
    license_note = (
        "Free plan: 60 req/min, personal/non-commercial use only; "
        "public app display / commercial SaaS requires Finnhub Enterprise Commercial License."
    )

    def fetch(
        self,
        *,
        normalized_symbol: str,
        market: str,
        company_name: Optional[str],
        window_days: int = 30,
        max_items: int = 20,
    ) -> Dict[str, Any]:
        api_key = _get_env_config("FINNHUB_API_KEY")
        if not api_key:
            return self._envelope(
                status="CREDENTIALS_REQUIRED",
                status_detail=(
                    "FINNHUB_API_KEY is not configured in environment. "
                    "Finnhub free tier covers personal testing (60 calls/min); commercial usage requires Enterprise license."
                ),
                items=[],
                cached=False,
            )

        if market not in ("NASDAQ", "NYSE"):
            return self._envelope(
                status="NOT_APPLICABLE",
                status_detail=f"Finnhub free /company-news supports US equities; {market} requires Finnhub paid global exchange tier.",
                items=[],
                cached=False,
            )

        now_dt = _now_utc()
        cutoff_dt = now_dt - timedelta(days=window_days)
        from_str = cutoff_dt.strftime("%Y-%m-%d")
        to_str = now_dt.strftime("%Y-%m-%d")
        sym = _root_symbol(normalized_symbol)
        cache_key = f"{self.provider_id}::{sym}::{from_str}::{to_str}"
        retrieved_utc = now_dt.strftime("%Y-%m-%dT%H:%M:%SZ")

        data = _PROVIDER_CACHE.get(cache_key, ttl_sec=300.0)
        cached_hit = data is not None
        if data is None:
            try:
                resp = _http_get_with_retry(
                    "https://finnhub.io/api/v1/company-news",
                    params={"symbol": sym, "from": from_str, "to": to_str, "token": api_key},
                    timeout=10.0,
                    limiter=_FINNHUB_LIMITER,
                )
                if resp.status_code == 429:
                    return self._envelope(status="RATE_LIMITED", status_detail="Finnhub API rate limit exceeded (HTTP 429).", items=[], cached=False)
                if resp.status_code in (401, 403):
                    return self._envelope(status="UNAVAILABLE", status_detail=f"Finnhub authentication/plan restriction (HTTP {resp.status_code}).", items=[], cached=False)
                resp.raise_for_status()
                data = resp.json()
                if not isinstance(data, list):
                    err_msg = data.get("error") if isinstance(data, dict) else type(data).__name__
                    return self._envelope(status="UNAVAILABLE", status_detail=f"Finnhub returned unexpected payload: {err_msg}", items=[], cached=False)
                _PROVIDER_CACHE.set(cache_key, data)
            except Exception as exc:
                return self._envelope(status="UNAVAILABLE", status_detail=f"Finnhub API error: {exc}", items=[], cached=False)

        if not isinstance(data, list):
            return self._envelope(status="UNAVAILABLE", status_detail="Finnhub returned non-list payload.", items=[], cached=cached_hit)

        items: List[Dict[str, Any]] = []
        stale_filtered = 0
        for row in data:
            if not isinstance(row, dict):
                continue
            title = _strip_html(row.get("headline"))
            summary = _strip_html(row.get("summary"))
            if not title and not summary:
                continue
            pub_utc = _parse_timestamp_utc(row.get("datetime"))
            if pub_utc:
                if datetime.fromisoformat(pub_utc.replace("Z", "+00:00")) < cutoff_dt:
                    stale_filtered += 1
                    continue
            url = str(row.get("url") or "")
            raw_text = f"{title}. {summary}".strip(". ") if summary and summary != title else title
            items.append({
                "item_id": _stable_item_id(self.provider_id, normalized_symbol, title, url, pub_utc),
                "ticker": normalized_symbol,
                "market": market,
                "company_name": company_name or normalized_symbol,
                "source_id": self.provider_id,
                "source_name": self.provider_name,
                "source_type": self.source_kind,
                "publisher": str(row.get("source") or "Finnhub"),
                "title": title,
                "raw_text": raw_text,
                "url": url,
                "published_at_utc": pub_utc,
                "retrieved_at_utc": retrieved_utc,
                "permission_tier": self.permission_tier,
                "metadata": {"finnhub_id": row.get("id"), "category": row.get("category")},
            })
            if len(items) >= max_items:
                break

        if not items and stale_filtered > 0:
            return self._envelope(
                status="STALE",
                status_detail=f"All {stale_filtered} Finnhub articles for {sym} are older than {window_days} days.",
                items=[],
                cached=cached_hit,
            )

        return self._envelope(
            status="AVAILABLE" if items else "EMPTY",
            status_detail=f"Retrieved {len(items)} Finnhub articles for {sym}.",
            items=items,
            cached=cached_hit,
        )

    def _envelope(self, *, status: str, status_detail: str, items: List[Dict[str, Any]], cached: bool) -> Dict[str, Any]:
        return {
            "provider_id": self.provider_id,
            "provider_name": self.provider_name,
            "source_kind": self.source_kind,
            "permission_tier": self.permission_tier,
            "license_note": self.license_note,
            "status": status,
            "status_detail": status_detail,
            "item_count": len(items),
            "cached": cached,
            "items": items,
        }


class EODHDNewsProvider:
    provider_id = "eodhd_financial_news"
    provider_name = "EODHD Financial News API"
    source_kind = "news"
    permission_tier = "credentials_required_commercial_or_personal_plan"
    license_note = (
        "Free trial: ~20 req/day (`demo` token restricted to sample US tickers); "
        "commercial app/multi-user display requires EODHD Commercial/Professional agreement."
    )

    @staticmethod
    def map_eodhd_symbol(normalized_symbol: str, market: str) -> str:
        root = _root_symbol(normalized_symbol)
        if market == "NSE":
            return f"{root}.NSE"
        if market == "BSE":
            return f"{root}.BSE"
        return f"{root}.US"

    def fetch(
        self,
        *,
        normalized_symbol: str,
        market: str,
        company_name: Optional[str],
        window_days: int = 30,
        max_items: int = 20,
    ) -> Dict[str, Any]:
        api_key = _get_env_config("EODHD_API_KEY")
        if not api_key:
            return self._envelope(
                status="CREDENTIALS_REQUIRED",
                status_detail=(
                    "EODHD_API_KEY is not configured in environment. "
                    "EODHD free tier allows ~20 calls/day; commercial SaaS serving requires commercial plan."
                ),
                items=[],
                cached=False,
            )

        eod_sym = self.map_eodhd_symbol(normalized_symbol, market)
        now_dt = _now_utc()
        cutoff_dt = now_dt - timedelta(days=window_days)
        from_str = cutoff_dt.strftime("%Y-%m-%d")
        to_str = now_dt.strftime("%Y-%m-%d")
        cache_key = f"{self.provider_id}::{eod_sym}::{from_str}::{to_str}"
        retrieved_utc = now_dt.strftime("%Y-%m-%dT%H:%M:%SZ")

        data = _PROVIDER_CACHE.get(cache_key, ttl_sec=300.0)
        cached_hit = data is not None
        if data is None:
            try:
                resp = _http_get_with_retry(
                    "https://eodhd.com/api/news",
                    params={"s": eod_sym, "from": from_str, "to": to_str, "limit": max_items, "api_token": api_key, "fmt": "json"},
                    timeout=10.0,
                    limiter=_EODHD_LIMITER,
                )
                if resp.status_code == 429:
                    return self._envelope(status="RATE_LIMITED", status_detail="EODHD daily API quota exceeded (HTTP 429).", items=[], cached=False)
                if resp.status_code in (401, 403):
                    return self._envelope(status="UNAVAILABLE", status_detail=f"EODHD authentication/plan restriction (HTTP {resp.status_code}).", items=[], cached=False)
                resp.raise_for_status()
                data = resp.json()
                if not isinstance(data, list):
                    err_msg = data.get("error") or data.get("message") if isinstance(data, dict) else type(data).__name__
                    return self._envelope(status="UNAVAILABLE", status_detail=f"EODHD returned unexpected payload: {err_msg}", items=[], cached=False)
                _PROVIDER_CACHE.set(cache_key, data)
            except Exception as exc:
                return self._envelope(status="UNAVAILABLE", status_detail=f"EODHD API error: {exc}", items=[], cached=False)

        if not isinstance(data, list):
            return self._envelope(status="UNAVAILABLE", status_detail="EODHD returned non-list payload.", items=[], cached=cached_hit)

        items: List[Dict[str, Any]] = []
        stale_filtered = 0
        for row in data:
            if not isinstance(row, dict):
                continue
            title = _strip_html(row.get("title"))
            content = _strip_html(row.get("content"))
            if not title and not content:
                continue
            pub_utc = _parse_timestamp_utc(row.get("date"))
            if pub_utc:
                if datetime.fromisoformat(pub_utc.replace("Z", "+00:00")) < cutoff_dt:
                    stale_filtered += 1
                    continue
            url = str(row.get("link") or "")
            raw_text = f"{title}. {content}".strip(". ") if content and content != title else title
            items.append({
                "item_id": _stable_item_id(self.provider_id, normalized_symbol, title, url, pub_utc),
                "ticker": normalized_symbol,
                "market": market,
                "company_name": company_name or normalized_symbol,
                "source_id": self.provider_id,
                "source_name": self.provider_name,
                "source_type": self.source_kind,
                "publisher": "EODHD News",
                "title": title,
                "raw_text": raw_text,
                "url": url,
                "published_at_utc": pub_utc,
                "retrieved_at_utc": retrieved_utc,
                "permission_tier": self.permission_tier,
                "metadata": {"eodhd_symbol": eod_sym, "tags": row.get("tags") or []},
            })
            if len(items) >= max_items:
                break

        if not items and stale_filtered > 0:
            return self._envelope(
                status="STALE",
                status_detail=f"All {stale_filtered} EODHD articles for {eod_sym} are older than {window_days} days.",
                items=[],
                cached=cached_hit,
            )

        return self._envelope(
            status="AVAILABLE" if items else "EMPTY",
            status_detail=f"Retrieved {len(items)} EODHD articles for {eod_sym}.",
            items=items,
            cached=cached_hit,
        )

    def _envelope(self, *, status: str, status_detail: str, items: List[Dict[str, Any]], cached: bool) -> Dict[str, Any]:
        return {
            "provider_id": self.provider_id,
            "provider_name": self.provider_name,
            "source_kind": self.source_kind,
            "permission_tier": self.permission_tier,
            "license_note": self.license_note,
            "status": status,
            "status_detail": status_detail,
            "item_count": len(items),
            "cached": cached,
            "items": items,
        }
