"""
news_sentiment_service.py
=========================
Task 13.3 — Orchestration Service for Live Financial News, Official Announcements,
Deduplication, Freshness Checks, and Read-Only Task 13.2 FinBERT Classification.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import logging
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

import yfinance as yf

try:
    from app.services.fundamental_agent_service import sanitize_for_strict_json
    from app.services.news_sentiment.providers import (
        BSEAnnouncementProvider,
        CompanyIRAnnouncementProvider,
        EODHDNewsProvider,
        FinnhubNewsProvider,
        NSEAnnouncementProvider,
        SecEdgarAnnouncementProvider,
        YahooFinanceNewsProvider,
        _PROVIDER_CACHE,
        _get_env_config,
    )
    from app.services.stock_search import search_stocks
    from app.services.technical_agent_service import resolve_symbol_and_market
    from ml.news_sentiment.inference import FinBERTIntegrityError, get_finbert_predictor
    from ml.news_sentiment.preprocessing import canonical_dedup_key, clean_financial_text
except ImportError:
    from backend.app.services.fundamental_agent_service import sanitize_for_strict_json
    from backend.app.services.news_sentiment.providers import (
        BSEAnnouncementProvider,
        CompanyIRAnnouncementProvider,
        EODHDNewsProvider,
        FinnhubNewsProvider,
        NSEAnnouncementProvider,
        SecEdgarAnnouncementProvider,
        YahooFinanceNewsProvider,
        _PROVIDER_CACHE,
        _get_env_config,
    )
    from backend.app.services.stock_search import search_stocks
    from backend.app.services.technical_agent_service import resolve_symbol_and_market
    from backend.ml.news_sentiment.inference import FinBERTIntegrityError, get_finbert_predictor
    from backend.ml.news_sentiment.preprocessing import canonical_dedup_key, clean_financial_text


logger = logging.getLogger(__name__)

SENTIMENT_DISCLAIMER = (
    "News & Official Announcement sentiment classifications are generated offline-trained FinBERT "
    "language-model estimates on retrieved public/exchange sources. They measure linguistic tone "
    "and are NOT financial advice or stock-price predictions."
)

SOURCE_TYPE_PRIORITY = {
    "official_announcement": 1,
    "investor_relations": 2,
    "news": 3,
}

_GENERIC_EXCHANGE_TITLES = frozenset({
    "updates",
    "update",
    "announcement",
    "announcements",
    "intimation",
    "disclosure",
    "press release",
    "news release",
    "corporate announcement",
    "general updates",
    "outcome of board meeting",
    "clarification",
})


def _normalize_url_key(raw_url: str) -> str:
    if not raw_url:
        return ""
    parsed = urlparse(raw_url.strip())
    if not parsed.netloc:
        return raw_url.strip().lower()
    clean_path = parsed.path.rstrip("/").lower()
    if clean_path.endswith("/browse") and parsed.query:
        return f"{parsed.netloc.lower()}{clean_path}?{parsed.query.lower()}"
    return f"{parsed.netloc.lower()}{clean_path}"


def _is_meaningful_title_key(title_key: str) -> bool:
    return len(title_key) >= 24 and title_key not in _GENERIC_EXCHANGE_TITLES


def _is_specific_url_key(url_key: str) -> bool:
    return bool(url_key) and not url_key.endswith(("announcements", "/browse"))


def deduplicate_news_items(items: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], int]:
    """
    Deduplicate retrieved articles & official announcements deterministically by:
      1. Canonicalized full financial text fingerprint (`canonical_dedup_key(clean_financial_text(raw_text))`)
      2. Specific canonicalized headline fingerprint (>=24 chars & non-generic exchange title)
      3. Normalized specific canonical URL (ignoring generic landing/browse URLs)
    Preserves highest-authority source (`official_announcement` > `investor_relations` > `news`)
    and tracks merged duplicate source IDs without inventing or altering original text.
    """
    ordered = sorted(
        items,
        key=lambda it: (
            SOURCE_TYPE_PRIORITY.get(it.get("source_type", "news"), 9),
            -(datetime.fromisoformat(it["published_at_utc"].replace("Z", "+00:00")).timestamp() if it.get("published_at_utc") else 0.0),
        ),
    )

    seen_text: Dict[str, int] = {}
    seen_url: Dict[str, int] = {}
    deduped: List[Dict[str, Any]] = []
    removed = 0

    for item in ordered:
        title_key = canonical_dedup_key(clean_financial_text(item.get("title") or ""))
        body_key = canonical_dedup_key(clean_financial_text(item.get("raw_text") or ""))
        url_key = _normalize_url_key(item.get("url") or "")
        use_title_key = _is_meaningful_title_key(title_key)
        use_url_key = _is_specific_url_key(url_key)

        dup_idx: Optional[int] = None
        if body_key and body_key in seen_text:
            dup_idx = seen_text[body_key]
        elif use_title_key and title_key in seen_text:
            dup_idx = seen_text[title_key]
        elif use_url_key and url_key in seen_url:
            dup_idx = seen_url[url_key]

        if dup_idx is not None:
            removed += 1
            existing = deduped[dup_idx]
            also = existing.setdefault("also_seen_in", [])
            src_id = item.get("source_id")
            if src_id and src_id != existing.get("source_id") and src_id not in also:
                also.append(src_id)
            continue

        new_idx = len(deduped)
        entry = dict(item)
        entry["also_seen_in"] = []
        deduped.append(entry)
        if use_title_key:
            seen_text[title_key] = new_idx
        if body_key:
            seen_text[body_key] = new_idx
        if use_url_key:
            seen_url[url_key] = new_idx

    deduped.sort(
        key=lambda it: it.get("published_at_utc") or "",
        reverse=True,
    )
    return deduped, removed


def _compute_group_summary(classified_items: List[Dict[str, Any]]) -> Dict[str, Any]:
    total = len(classified_items)
    if total == 0:
        return {
            "count": 0,
            "positive_count": 0,
            "neutral_count": 0,
            "negative_count": 0,
            "positive_pct": 0.0,
            "neutral_pct": 0.0,
            "negative_pct": 0.0,
            "mean_confidence": None,
            "mean_sentiment_score": None,
            "dominant_label": "UNAVAILABLE",
        }

    counts = {"POSITIVE": 0, "NEUTRAL": 0, "NEGATIVE": 0}
    confs: List[float] = []
    scores: List[float] = []
    for it in classified_items:
        cls = it.get("sentiment") or {}
        lbl = cls.get("label", "NEUTRAL")
        if lbl in counts:
            counts[lbl] += 1
        if cls.get("confidence") is not None:
            confs.append(float(cls["confidence"]))
        if cls.get("sentiment_score") is not None:
            scores.append(float(cls["sentiment_score"]))

    mean_score = sum(scores) / len(scores) if scores else 0.0
    if mean_score >= 0.12:
        dominant = "POSITIVE"
    elif mean_score <= -0.12:
        dominant = "NEGATIVE"
    else:
        dominant = "NEUTRAL"

    return {
        "count": total,
        "positive_count": counts["POSITIVE"],
        "neutral_count": counts["NEUTRAL"],
        "negative_count": counts["NEGATIVE"],
        "positive_pct": round(counts["POSITIVE"] * 100.0 / total, 2),
        "neutral_pct": round(counts["NEUTRAL"] * 100.0 / total, 2),
        "negative_pct": round(counts["NEGATIVE"] * 100.0 / total, 2),
        "mean_confidence": round(sum(confs) / len(confs), 4) if confs else None,
        "mean_sentiment_score": round(mean_score, 4),
        "dominant_label": dominant,
    }


def _resolve_company_metadata(
    normalized_symbol: str,
    resolved_market: str,
) -> Tuple[str, Optional[str]]:
    """
    Best-effort metadata resolution reusing existing `stock_search.py` and Yahoo profile
    without failing news acquisition if metadata lookup is unavailable.
    """
    cache_key = f"company_meta::{normalized_symbol}::{resolved_market}"
    cached = _PROVIDER_CACHE.get(cache_key, ttl_sec=3600.0)
    if cached is not None:
        return cached

    company_name: Optional[str] = None
    website: Optional[str] = None

    try:
        search_res = search_stocks(normalized_symbol)
        if search_res.get("success"):
            for row in search_res.get("results") or []:
                if (
                    str(row.get("ticker", "")).upper() == normalized_symbol
                    and str(row.get("market", "")).upper() == resolved_market
                ):
                    company_name = row.get("company_name") or company_name
                    break
    except Exception:
        pass

    try:
        info = getattr(yf.Ticker(normalized_symbol), "info", None)
        if isinstance(info, dict):
            company_name = company_name or info.get("longName") or info.get("shortName")
            website = info.get("website") or None
    except Exception:
        pass

    result = ((company_name or normalized_symbol), website)
    _PROVIDER_CACHE.set(cache_key, result)
    return result


def list_provider_permissions() -> List[Dict[str, Any]]:
    providers = [
        YahooFinanceNewsProvider(),
        SecEdgarAnnouncementProvider(),
        NSEAnnouncementProvider(),
        BSEAnnouncementProvider(),
        CompanyIRAnnouncementProvider(),
        FinnhubNewsProvider(),
        EODHDNewsProvider(),
    ]
    env_requirements = {
        "finnhub_company_news": ("FINNHUB_API_KEY", True),
        "eodhd_financial_news": ("EODHD_API_KEY", True),
        "sec_edgar": ("SEC_EDGAR_USER_AGENT", False),
    }
    output: List[Dict[str, Any]] = []
    for p in providers:
        env_var, required = env_requirements.get(p.provider_id, (None, False))
        configured = bool(_get_env_config(env_var)) if required and env_var else True
        output.append({
            "provider_id": p.provider_id,
            "provider_name": p.provider_name,
            "source_kind": p.source_kind,
            "permission_tier": p.permission_tier,
            "license_note": p.license_note,
            "configured": configured,
            "env_var": env_var,
            "credentials_required": required,
            "commercial_saas_ready_without_upgrade": p.permission_tier in (
                "public_domain",
                "official_corporate_public",
            ),
        })
    return output


def analyze_news_sentiment(
    symbol: str,
    market: Optional[str] = None,
    window_days: int = 30,
    max_items_per_source: int = 15,
    include_ir_discovery: bool = True,
    ir_feed_url: Optional[str] = None,
    include_items: bool = True,
) -> Dict[str, Any]:
    """
    Execute the complete News & Sentiment acquisition + FinBERT classification pipeline:
      1. Resolve ticker & market using `resolve_symbol_and_market`.
      2. Fetch live financial news & official announcements across permitted providers.
      3. Deduplicate across sources preserving exact source attribution & UTC timestamps.
      4. Score text via SHA256-verified Task 13.2 FinBERT (`POSITIVE`/`NEGATIVE`/`NEUTRAL` + confidence).
      5. Return traceable structured response with explicit per-provider status & freshness.

    Designed for direct invocation by FastAPI routers AND future central multi-agent orchestrators.
    """
    retrieved_at_utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    try:
        normalized_symbol, resolved_market = resolve_symbol_and_market(symbol, market)
    except ValueError as exc:
        return sanitize_for_strict_json({
            "success": False,
            "agent_name": "News & Sentiment Agent",
            "sentiment_status": "INVALID_SYMBOL",
            "disclaimer": SENTIMENT_DISCLAIMER,
            "symbol": (symbol or "").strip().upper(),
            "market": market,
            "error_code": "INVALID_SYMBOL",
            "error": str(exc),
        })

    company_name, website_url = _resolve_company_metadata(normalized_symbol, resolved_market)

    yahoo_p = YahooFinanceNewsProvider()
    sec_p = SecEdgarAnnouncementProvider()
    nse_p = NSEAnnouncementProvider()
    bse_p = BSEAnnouncementProvider()
    ir_p = CompanyIRAnnouncementProvider()
    finnhub_p = FinnhubNewsProvider()
    eodhd_p = EODHDNewsProvider()

    tasks = [
        (yahoo_p, lambda: yahoo_p.fetch(normalized_symbol=normalized_symbol, market=resolved_market, company_name=company_name, window_days=window_days, max_items=max_items_per_source)),
        (sec_p, lambda: sec_p.fetch(normalized_symbol=normalized_symbol, market=resolved_market, company_name=company_name, window_days=max(window_days, 30), max_items=max_items_per_source)),
        (nse_p, lambda: nse_p.fetch(normalized_symbol=normalized_symbol, market=resolved_market, company_name=company_name, window_days=window_days, max_items=max_items_per_source)),
        (bse_p, lambda: bse_p.fetch(normalized_symbol=normalized_symbol, market=resolved_market, company_name=company_name, window_days=window_days, max_items=max_items_per_source)),
        (finnhub_p, lambda: finnhub_p.fetch(normalized_symbol=normalized_symbol, market=resolved_market, company_name=company_name, window_days=window_days, max_items=max_items_per_source)),
        (eodhd_p, lambda: eodhd_p.fetch(normalized_symbol=normalized_symbol, market=resolved_market, company_name=company_name, window_days=window_days, max_items=max_items_per_source)),
    ]
    if include_ir_discovery or ir_feed_url:
        tasks.append((
            ir_p,
            lambda: ir_p.fetch(
                normalized_symbol=normalized_symbol,
                market=resolved_market,
                company_name=company_name,
                website_url=website_url,
                ir_feed_url=ir_feed_url,
                window_days=max(window_days, 30),
                max_items=max_items_per_source,
            ),
        ))

    provider_reports: List[Dict[str, Any]] = []
    raw_items: List[Dict[str, Any]] = []

    with ThreadPoolExecutor(max_workers=min(6, len(tasks))) as pool:
        future_map = [(prov, pool.submit(fn)) for prov, fn in tasks]
        for prov, fut in future_map:
            try:
                res = fut.result(timeout=25.0)
                items = res.get("items") or []
                provider_reports.append({k: v for k, v in res.items() if k != "items"})
                raw_items.extend(items)
            except Exception as exc:
                logger.warning(f"Provider {prov.provider_id} failed for {normalized_symbol}: {exc}")
                provider_reports.append({
                    "provider_id": prov.provider_id,
                    "provider_name": prov.provider_name,
                    "source_kind": prov.source_kind,
                    "permission_tier": prov.permission_tier,
                    "license_note": prov.license_note,
                    "status": "ERROR",
                    "status_detail": f"Provider execution failed/timed out: {exc}",
                    "item_count": 0,
                    "cached": False,
                })

    deduped_items, dups_removed = deduplicate_news_items(raw_items)

    # Freshness assessment on retrieved timestamps
    latest_pub_utc = next((it["published_at_utc"] for it in deduped_items if it.get("published_at_utc")), None)
    if latest_pub_utc:
        age_days = (
            datetime.now(timezone.utc) - datetime.fromisoformat(latest_pub_utc.replace("Z", "+00:00"))
        ).total_seconds() / 86400.0
        freshness_status = "fresh" if age_days <= 7.0 else ("within_window" if age_days <= window_days else "stale")
    else:
        age_days = None
        freshness_status = "unavailable"

    # Classify retrieved items using saved FinBERT model
    model_meta: Dict[str, Any] = {}
    if deduped_items:
        try:
            predictor = get_finbert_predictor()
            model_meta = predictor.get_model_metadata()
            preds = predictor.predict_batch([it["raw_text"] for it in deduped_items])
            for item, pred in zip(deduped_items, preds):
                item["sentiment"] = pred
        except FinBERTIntegrityError as exc:
            logger.error(f"FinBERT integrity verification failed: {exc}")
            return sanitize_for_strict_json({
                "success": False,
                "agent_name": "News & Sentiment Agent",
                "sentiment_status": "MODEL_INTEGRITY_ERROR",
                "disclaimer": SENTIMENT_DISCLAIMER,
                "symbol": normalized_symbol,
                "company_name": company_name,
                "market": resolved_market,
                "error_code": "MODEL_INTEGRITY_ERROR",
                "error": str(exc),
            })

    else:
        try:
            model_meta = get_finbert_predictor().get_model_metadata()
        except Exception:
            model_meta = {"model_version": "news-sentiment-v1.0", "status": "unavailable"}

    news_only = [it for it in deduped_items if it.get("source_type") == "news"]
    official_only = [it for it in deduped_items if it.get("source_type") in ("official_announcement", "investor_relations")]

    overall_summary = _compute_group_summary(deduped_items)
    news_summary = _compute_group_summary(news_only)
    official_summary = _compute_group_summary(official_only)

    sentiment_status = "AVAILABLE" if deduped_items else "UNAVAILABLE"
    permission_tiers_used = sorted({
        str(it.get("permission_tier"))
        for it in deduped_items
        if it.get("permission_tier")
    })
    commercial_restricted = any(
        tier in ("research_non_commercial", "exchange_commercial_license_required")
        for tier in permission_tiers_used
    )

    return sanitize_for_strict_json({
        "success": True,
        "agent_name": "News & Sentiment Agent",
        "sentiment_status": sentiment_status,
        "disclaimer": SENTIMENT_DISCLAIMER,
        "metadata": {
            "symbol": normalized_symbol,
            "company_name": company_name,
            "market": resolved_market,
            "website": website_url,
            "window_days": window_days,
            "retrieved_at_utc": retrieved_at_utc,
            "latest_published_at_utc": latest_pub_utc,
            "latest_item_age_days": round(age_days, 2) if age_days is not None else None,
            "freshness_status": freshness_status,
            "raw_items_retrieved": len(raw_items),
            "duplicates_removed": dups_removed,
            "classified_items_count": len(deduped_items),
            "permission_tiers_present": permission_tiers_used,
            "has_commercial_license_restrictions": commercial_restricted,
        },
        "model": model_meta,
        "summary": {
            "overall": overall_summary,
            "news": news_summary,
            "official_announcements": official_summary,
        },
        "provider_statuses": provider_reports,
        "items": deduped_items if include_items else [],
        "error_code": None,
        "error": None,
    })


def run_news_sentiment_agent(
    symbol: str,
    market: Optional[str] = None,
    *,
    window_days: int = 30,
    max_items_per_source: int = 15,
    include_ir_discovery: bool = True,
    ir_feed_url: Optional[str] = None,
    include_items: bool = True,
) -> Dict[str, Any]:
    """
    Canonical orchestrator entry point for the News & Sentiment Agent.
    Delegates directly to `analyze_news_sentiment` without duplicating provider or model logic.
    """
    return analyze_news_sentiment(
        symbol=symbol,
        market=market,
        window_days=window_days,
        max_items_per_source=max_items_per_source,
        include_ir_discovery=include_ir_discovery,
        ir_feed_url=ir_feed_url,
        include_items=include_items,
    )
