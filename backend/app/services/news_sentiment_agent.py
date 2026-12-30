"""
Agent 5: News and Sentiment Analysis Agent Service
Analyzes financial news, official company announcements, and corporate events for any
validated equity across NSE, BSE, NASDAQ, and NYSE:
1. Retrieves recent financial news from permitted public sources (Yahoo Finance API + RSS feeds)
2. Extracts official company announcements / SEC filings / press release wires
3. Classifies sentiment (Positive, Negative, Neutral) using trained ML/DL NLP model (best_sentiment_model.keras)
4. Detects corporate events: Earnings Announcements, Acquisitions / M&A, Regulatory Developments, Operations
5. Summarizes corporate events and explains investor significance
6. Attaches verified source links and publication dates (zero fabricated URLs or dates)
7. Identifies conflicting reports across sources and flags uncertain / speculative claims
"""

from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import json
import os
import re
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import quote_plus
import xml.etree.ElementTree as ET

os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")
os.environ.setdefault(
    "KERAS_HOME",
    str(Path(__file__).resolve().parent.parent.parent / "ml" / ".keras_cache"),
)

import httpx
import joblib
import numpy as np
import yfinance as yf

from app.services.market_data_collection import format_ticker_for_market


def clean_financial_text(text: str) -> str:
    """Normalizes financial headlines/sentences while keeping numbers & % cues intact."""
    s = (text or "").lower().strip()
    s = re.sub(r"https?://\S+", " ", s)
    s = re.sub(r"[^a-z0-9%$€£₹.\-+\s]", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s

ARTIFACTS_DIR = Path(__file__).resolve().parent.parent.parent / "ml" / "artifacts"
BEST_SENTIMENT_KERAS_PATH = ARTIFACTS_DIR / "best_sentiment_model.keras"
BEST_SENTIMENT_SKLEARN_PATH = ARTIFACTS_DIR / "best_sentiment_sklearn.joblib"
TFIDF_VECTORIZER_PATH = ARTIFACTS_DIR / "sentiment_tfidf_vectorizer.joblib"
LABEL_ENCODER_PATH = ARTIFACTS_DIR / "sentiment_label_encoder.json"
SENTIMENT_COMPARISON_PATH = ARTIFACTS_DIR / "sentiment_model_comparison.json"

_MODEL_LOCK = threading.Lock()
_CACHED_NLP: Dict[str, Any] = {
    "loaded": False,
    "keras_model": None,
    "sklearn_model": None,
    "vectorizer": None,
    "labels": ["negative", "neutral", "positive"],
    "comparison": None,
}

OFFICIAL_WIRE_KEYWORDS = [
    "business wire", "pr newswire", "globenewswire", "accesswire",
    "sec ", "sec.gov", "nse", "bse", "press release", "investor relations",
    "edgar", "regulatory filing", "exchange filing",
]

UNCERTAINTY_PATTERNS = [
    "rumor", "rumour", "reportedly", "sources say", "people familiar",
    "unconfirmed", "speculation", "speculate", "allegedly", "considering",
    "weighing", "in talks", "could", "might", "may seek", "potential",
    "said to be", "expected to", "eyeing",
]

EVENT_RULES = [
    (
        "Earnings Announcement",
        [
            "earnings", "quarterly", "q1", "q2", "q3", "q4", "eps",
            "revenue", "net profit", "net income", "guidance", "dividend",
            "margin", "ebitda", "fiscal", "results", "beats estimates", "misses estimates",
        ],
    ),
    (
        "Acquisition / M&A",
        [
            "acquire", "acquires", "acquired", "acquisition", "merger", "merge",
            "buyout", "takeover", "stake", "joint venture", "divest", "subsidiary",
            "buys ", "deal to buy",
        ],
    ),
    (
        "Regulatory / Legal",
        [
            "sec ", "sebi", "rbi", "fda", "ftc", "doj", "antitrust",
            "lawsuit", "sues", "penalty", "fine", "regulator", "regulatory",
            "compliance", "probe", "investigation", "approval", "clearance",
            "court", "patent", "tariff", "ban",
        ],
    ),
    (
        "Leadership & Operations",
        [
            "ceo", "cfo", "appointed", "resigns", "contract", "partnership",
            "launches", "launch", "expansion", "plant", "factory", "layoffs",
            "restructuring", "ai ", "product", "order win",
        ],
    ),
]

INVESTOR_IMPACT_GUIDE = {
    "Earnings Announcement": (
        "Earnings releases directly affect valuation multiples (P/E), revenue growth expectations, "
        "profitability margins, and management forward guidance—often driving short- and medium-term stock re-rating."
    ),
    "Acquisition / M&A": (
        "Acquisitions and strategic M&A can expand market share, capabilities, and revenue synergies, "
        "but investors must weigh integration risk, cash outlay/debt load, and potential equity dilution."
    ),
    "Regulatory / Legal": (
        "Regulatory actions, compliance probes, or product approvals directly alter operational risk, "
        "potential legal liabilities/penalties, and future market access."
    ),
    "Leadership & Operations": (
        "Executive transitions, major client contracts, and capacity expansions signal execution trajectory, "
        "capital allocation priorities, and competitive positioning."
    ),
    "Market & Analyst Coverage": (
        "Analyst commentary and broader market articles reflect shifting investor sentiment, valuation debates, "
        "and relative sector positioning."
    ),
}


def get_sentiment_model_artifacts() -> Dict[str, Any]:
    """Thread-safe lazy loader for trained NLP sentiment artifacts."""
    with _MODEL_LOCK:
        if _CACHED_NLP["loaded"]:
            return _CACHED_NLP

        if LABEL_ENCODER_PATH.exists():
            try:
                with open(LABEL_ENCODER_PATH, "r", encoding="utf-8") as f:
                    _CACHED_NLP["labels"] = json.load(f).get("labels", ["negative", "neutral", "positive"])
            except Exception as exc:
                print(f"[WARN] Could not load sentiment_label_encoder.json: {exc}")

        if TFIDF_VECTORIZER_PATH.exists():
            try:
                _CACHED_NLP["vectorizer"] = joblib.load(TFIDF_VECTORIZER_PATH)
            except Exception as exc:
                print(f"[WARN] Could not load sentiment_tfidf_vectorizer.joblib: {exc}")

        if BEST_SENTIMENT_SKLEARN_PATH.exists():
            try:
                _CACHED_NLP["sklearn_model"] = joblib.load(BEST_SENTIMENT_SKLEARN_PATH)
            except Exception as exc:
                print(f"[WARN] Could not load best_sentiment_sklearn.joblib: {exc}")

        if SENTIMENT_COMPARISON_PATH.exists():
            try:
                with open(SENTIMENT_COMPARISON_PATH, "r", encoding="utf-8") as f:
                    _CACHED_NLP["comparison"] = json.load(f)
            except Exception as exc:
                print(f"[WARN] Could not load sentiment_model_comparison.json: {exc}")

        if BEST_SENTIMENT_KERAS_PATH.exists():
            try:
                import tensorflow as tf  # lazy import

                _CACHED_NLP["keras_model"] = tf.keras.models.load_model(BEST_SENTIMENT_KERAS_PATH)
            except Exception as exc:
                print(f"[WARN] Could not load best_sentiment_model.keras: {exc}")

        _CACHED_NLP["loaded"] = True
        return _CACHED_NLP


def get_sentiment_benchmark_summary() -> Dict[str, Any]:
    """Returns persisted Financial PhraseBank training & multi-model benchmark metadata."""
    artifacts = get_sentiment_model_artifacts()
    comp = artifacts.get("comparison")
    if comp:
        return comp
    return {
        "available": False,
        "message": "Trained sentiment model benchmark artifacts not found. Run backend/ml/train_sentiment_models.py.",
        "models_compared": [],
    }


def predict_text_sentiment(text: str) -> Dict[str, Any]:
    """
    Classifies financial text into Positive, Negative, or Neutral using the trained
    Keras/scikit-learn NLP artifacts.
    """
    artifacts = get_sentiment_model_artifacts()
    labels: List[str] = artifacts["labels"]
    cleaned = clean_financial_text(text)

    if not cleaned:
        return {
            "sentiment": "Neutral",
            "confidence_pct": 100.0,
            "probabilities": {"negative": 0.0, "neutral": 100.0, "positive": 0.0},
            "model_used": "Fallback",
        }

    keras_model = artifacts.get("keras_model")
    sklearn_model = artifacts.get("sklearn_model")
    vectorizer = artifacts.get("vectorizer")
    comp = artifacts.get("comparison") or {}
    keras_mode = comp.get("selected_keras_model", {}).get("input_mode", "tfidf_dense")

    probs: Optional[np.ndarray] = None
    model_used = "Trained Financial Sentiment Classifier"

    try:
        if keras_model is not None:
            if keras_mode == "raw_text_sequence":
                import tensorflow as tf

                probs = keras_model.predict(tf.constant([cleaned]), verbose=0)[0]
            elif vectorizer is not None:
                vec = vectorizer.transform([cleaned]).toarray().astype(np.float32)
                probs = keras_model.predict(vec, verbose=0)[0]
            model_used = comp.get("selected_keras_model", {}).get("model_name", "best_sentiment_model.keras")
        elif sklearn_model is not None and vectorizer is not None:
            vec = vectorizer.transform([cleaned])
            probs = sklearn_model.predict_proba(vec)[0]
            model_used = comp.get("selected_sklearn_model", {}).get("model_name", "best_sentiment_sklearn.joblib")
    except Exception as exc:
        print(f"[WARN] Keras/sklearn sentiment inference fallback triggered: {exc}")
        probs = None

    if probs is None and sklearn_model is not None and vectorizer is not None:
        vec = vectorizer.transform([cleaned])
        probs = sklearn_model.predict_proba(vec)[0]
        model_used = comp.get("selected_sklearn_model", {}).get("model_name", "scikit-learn TF-IDF")

    if probs is None:
        return {
            "sentiment": "Neutral",
            "confidence_pct": 50.0,
            "probabilities": {"negative": 0.0, "neutral": 100.0, "positive": 0.0},
            "model_used": "Unavailable",
        }

    best_idx = int(np.argmax(probs))
    pred_label = labels[best_idx].capitalize()
    prob_map = {labels[i]: round(float(probs[i]) * 100.0, 1) for i in range(len(labels))}

    return {
        "sentiment": pred_label,
        "confidence_pct": round(float(probs[best_idx]) * 100.0, 1),
        "probabilities": prob_map,
        "model_used": model_used,
    }


def _strip_html(raw: str) -> str:
    if not raw:
        return ""
    text = re.sub(r"<[^>]+>", " ", raw)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _parse_pub_date(raw_date: Optional[str]) -> Dict[str, str]:
    if not raw_date:
        return {"iso": "", "display": "Date unavailable"}
    try:
        # Try ISO first (yfinance format)
        dt = datetime.fromisoformat(raw_date.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return {
            "iso": dt.astimezone(timezone.utc).isoformat(),
            "display": dt.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        }
    except Exception:
        pass
    try:
        dt = parsedate_to_datetime(raw_date)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return {
            "iso": dt.astimezone(timezone.utc).isoformat(),
            "display": dt.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        }
    except Exception:
        return {"iso": str(raw_date), "display": str(raw_date)[:25]}


def _extract_brand_tokens(company_name: str, ticker: str) -> List[str]:
    """Builds distinctive tokens for strict company-relevance filtering."""
    stop = {
        "ltd", "limited", "inc", "incorporated", "corp", "corporation",
        "company", "co", "the", "services", "industries", "group", "holdings",
        "plc", "nv", "india", "bank", "enterprises", "technologies", "labs",
        "laboratories", "financial", "global", "international",
    }
    tokens = []
    clean_name = re.sub(r"[,.()'\"]", " ", company_name or "").lower()
    words = [w for w in clean_name.split() if len(w) >= 3 and w not in stop]
    if words:
        tokens.append(words[0])
        if len(words) >= 2:
            tokens.append(f"{words[0]} {words[1]}")
    if company_name:
        tokens.append(company_name.lower().strip())
    if ticker:
        tokens.append(ticker.lower().strip())
    return list(dict.fromkeys(tokens))


def _is_company_relevant(title: str, summary: str, ticker: str, company_name: str) -> bool:
    haystack = f"{title} {summary}".lower()
    if not haystack.strip():
        return False

    clean_t = ticker.strip().lower()
    if len(clean_t) >= 2 and re.search(rf"\b{re.escape(clean_t)}\b", haystack):
        return True

    for tok in _extract_brand_tokens(company_name, ticker):
        if len(tok) >= 3 and re.search(rf"\b{re.escape(tok)}\b", haystack):
            return True
    return False


def _classify_event_category(title: str, summary: str) -> str:
    text = f" {title} {summary} ".lower()
    for category, keywords in EVENT_RULES:
        if any(kw in text for kw in keywords):
            return category
    return "Market & Analyst Coverage"


def _detect_uncertainty(title: str, summary: str) -> List[str]:
    text = f" {title} {summary} ".lower()
    found = [kw for kw in UNCERTAINTY_PATTERNS if re.search(rf"\b{re.escape(kw.strip())}\b", text)]
    return found


def _is_official_source(publisher: str, title: str, url: str) -> bool:
    hay = f"{publisher} {title} {url}".lower()
    return any(kw in hay for kw in OFFICIAL_WIRE_KEYWORDS)


def _fetch_yfinance_news_and_filings(
    ticker: str,
    market: str,
    company_name: str,
) -> Dict[str, Any]:
    yf_symbol = format_ticker_for_market(ticker, market)
    t = yf.Ticker(yf_symbol)
    resolved_name = company_name
    try:
        info = t.info or {}
        resolved_name = company_name or info.get("longName") or info.get("shortName") or ticker
    except Exception:
        resolved_name = company_name or ticker

    articles: List[Dict[str, Any]] = []
    try:
        raw_news = t.news or []
        for item in raw_news:
            content = item.get("content") if isinstance(item.get("content"), dict) else item
            title = (content.get("title") or "").strip()
            summary = _strip_html(content.get("summary") or content.get("description") or "")
            if not title:
                continue
            if not _is_company_relevant(title, summary, ticker, resolved_name):
                continue

            provider = content.get("provider") or {}
            publisher = (
                provider.get("displayName")
                if isinstance(provider, dict)
                else content.get("publisher")
            ) or "Yahoo Finance"

            canonical = content.get("canonicalUrl") or {}
            click_url = content.get("clickThroughUrl") or {}
            link = (
                (canonical.get("url") if isinstance(canonical, dict) else None)
                or (click_url.get("url") if isinstance(click_url, dict) else None)
                or content.get("link")
                or ""
            )

            pub_raw = content.get("pubDate") or content.get("displayTime")
            if not pub_raw and content.get("providerPublishTime"):
                pub_raw = datetime.fromtimestamp(
                    int(content["providerPublishTime"]), tz=timezone.utc
                ).isoformat()

            pub_parsed = _parse_pub_date(pub_raw)
            articles.append(
                {
                    "title": title,
                    "summary": summary or title,
                    "publisher": publisher,
                    "source_feed": "Yahoo Finance API",
                    "url": link,
                    "published_at_iso": pub_parsed["iso"],
                    "published_at_display": pub_parsed["display"],
                }
            )
    except Exception as exc:
        print(f"[WARN] yfinance news fetch failed for {yf_symbol}: {exc}")

    # Official SEC filings when available (NASDAQ / NYSE)
    filings: List[Dict[str, Any]] = []
    if market in ["NASDAQ", "NYSE"]:
        try:
            sec = t.sec_filings or []
            for f in sec[:6]:
                f_title = (f.get("title") or "").strip()
                f_type = (f.get("type") or "Filing").strip()
                f_date = str(f.get("date") or "")[:10]
                f_url = f.get("edgarUrl") or ""
                if f_title or f_url:
                    filings.append(
                        {
                            "title": f"[{f_type}] {f_title or 'Official SEC Regulatory Filing'}",
                            "summary": f"Official SEC {f_type} filing submitted by {resolved_name}.",
                            "publisher": "U.S. SEC EDGAR",
                            "source_feed": "SEC Filings (Official)",
                            "url": f_url,
                            "published_at_iso": f_date,
                            "published_at_display": f_date or "Recent Filing",
                            "is_official": True,
                            "event_category": "Regulatory / Legal"
                            if f_type in ["8-K", "S-1", "DEF 14A"]
                            else "Earnings Announcement"
                            if f_type in ["10-Q", "10-K"]
                            else "Official Filing",
                        }
                    )
        except Exception:
            pass

    return {
        "yf_symbol": yf_symbol,
        "company_name": resolved_name,
        "articles": articles,
        "filings": filings,
    }


def _fetch_rss_news(
    ticker: str,
    yf_symbol: str,
    market: str,
    company_name: str,
) -> List[Dict[str, Any]]:
    """Retrieves real recent headlines from Yahoo Finance RSS and Google News RSS."""
    collected: List[Dict[str, Any]] = []
    headers = {"User-Agent": "Mozilla/5.0 (StockResearchAnalyst/1.0)"}

    # 1. Yahoo Finance Headline RSS
    yf_region = "IN" if market in ["NSE", "BSE"] else "US"
    yf_rss_url = f"https://feeds.finance.yahoo.com/rss/2.0/headline?s={quote_plus(yf_symbol)}&region={yf_region}&lang=en-US"

    # 2. Google News RSS (company-focused financial & corporate query)
    clean_brand = re.sub(r"\b(Ltd\.?|Limited|Inc\.?|Corp\.?|Corporation)\b", "", company_name, flags=re.IGNORECASE).strip()
    search_term = clean_brand or ticker
    q_str = f'"{search_term}" OR "{ticker}" stock OR earnings OR acquisition OR regulatory'
    if market in ["NSE", "BSE"]:
        gn_url = f"https://news.google.com/rss/search?q={quote_plus(q_str)}&hl=en-IN&gl=IN&ceid=IN:en"
    else:
        gn_url = f"https://news.google.com/rss/search?q={quote_plus(q_str)}&hl=en-US&gl=US&ceid=US:en"

    feed_specs = [
        ("Yahoo Finance RSS", yf_rss_url),
        ("Google News RSS", gn_url),
    ]

    for feed_name, url in feed_specs:
        try:
            resp = httpx.get(url, headers=headers, timeout=8.0, follow_redirects=True)
            if resp.status_code != 200 or not resp.text.strip():
                continue
            root = ET.fromstring(resp.text)
            for item in root.findall(".//item")[:20]:
                raw_title = (item.findtext("title") or "").strip()
                if not raw_title:
                    continue
                # Google News appends " - Publisher" to titles
                publisher = (item.findtext("source") or "").strip()
                title = raw_title
                if " - " in raw_title and feed_name == "Google News RSS":
                    parts = raw_title.rsplit(" - ", 1)
                    title = parts[0].strip()
                    publisher = publisher or parts[1].strip()

                desc = _strip_html(item.findtext("description") or "")
                if not _is_company_relevant(title, desc, ticker, company_name):
                    continue

                link = (item.findtext("link") or "").strip()
                pub_parsed = _parse_pub_date(item.findtext("pubDate"))
                collected.append(
                    {
                        "title": title,
                        "summary": desc if desc and desc.lower() != title.lower() else title,
                        "publisher": publisher or feed_name,
                        "source_feed": feed_name,
                        "url": link,
                        "published_at_iso": pub_parsed["iso"],
                        "published_at_display": pub_parsed["display"],
                    }
                )
        except Exception as exc:
            print(f"[WARN] RSS fetch skipped for {feed_name} ({yf_symbol}): {exc}")

    return collected


def _build_event_summaries(analyzed_articles: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Groups analyzed articles by corporate event category and explains investor impact."""
    priority_order = [
        "Acquisition / M&A",
        "Earnings Announcement",
        "Regulatory / Legal",
        "Leadership & Operations",
        "Market & Analyst Coverage",
    ]

    grouped: Dict[str, List[Dict[str, Any]]] = {}
    for art in analyzed_articles:
        cat = art["event_category"]
        grouped.setdefault(cat, []).append(art)

    summaries: List[Dict[str, Any]] = []
    for cat in priority_order:
        items = grouped.get(cat, [])
        if not items:
            continue

        pos_c = sum(1 for i in items if i["sentiment"] == "Positive")
        neg_c = sum(1 for i in items if i["sentiment"] == "Negative")
        neu_c = sum(1 for i in items if i["sentiment"] == "Neutral")

        dom_sentiment = (
            "Positive" if pos_c > neg_c and pos_c >= neu_c
            else "Negative" if neg_c > pos_c and neg_c >= neu_c
            else "Mixed" if pos_c > 0 and neg_c > 0
            else "Neutral"
        )

        lead = items[0]
        top_sources = list(dict.fromkeys(i["publisher"] for i in items[:3]))
        summary_text = (
            f"Detected {len(items)} article(s) under {cat} from {', '.join(top_sources)}. "
            f"Key headline ({lead['published_at_display']}): \"{lead['title']}\"."
        )

        summaries.append(
            {
                "category": cat,
                "article_count": len(items),
                "dominant_sentiment": dom_sentiment,
                "positive_count": pos_c,
                "negative_count": neg_c,
                "neutral_count": neu_c,
                "summary": summary_text,
                "investor_significance": INVESTOR_IMPACT_GUIDE.get(cat, ""),
                "sample_sources": [
                    {
                        "title": i["title"],
                        "publisher": i["publisher"],
                        "published_at": i["published_at_display"],
                        "url": i["url"],
                        "sentiment": i["sentiment"],
                    }
                    for i in items[:3]
                ],
            }
        )

    return summaries


def _detect_conflicts_and_uncertainties(
    analyzed_articles: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Identifies conflicting sentiment across sources and flags speculative/unverified reporting."""
    pos_items = [a for a in analyzed_articles if a["sentiment"] == "Positive"]
    neg_items = [a for a in analyzed_articles if a["sentiment"] == "Negative"]
    uncertain_items = [a for a in analyzed_articles if a.get("is_uncertain")]

    total = len(analyzed_articles)
    has_conflict = False
    conflict_details: List[str] = []

    if total >= 3 and len(pos_items) >= 1 and len(neg_items) >= 1:
        pos_ratio = len(pos_items) / total
        neg_ratio = len(neg_items) / total
        if (len(pos_items) >= 2 and len(neg_items) >= 2) or (pos_ratio >= 0.2 and neg_ratio >= 0.2):
            has_conflict = True
            conflict_details.append(
                f"Conflicting media sentiment detected: {len(pos_items)} positive vs. {len(neg_items)} negative articles "
                f"within the same news window."
            )

    # Check category-level conflicts (e.g., opposing views on Earnings or Acquisition)
    by_cat: Dict[str, List[Dict[str, Any]]] = {}
    for a in analyzed_articles:
        by_cat.setdefault(a["event_category"], []).append(a)

    for cat, items in by_cat.items():
        cat_pos = [i for i in items if i["sentiment"] == "Positive"]
        cat_neg = [i for i in items if i["sentiment"] == "Negative"]
        if cat_pos and cat_neg:
            has_conflict = True
            conflict_details.append(
                f"Divergent coverage under {cat}: \"{cat_pos[0]['title']}\" ({cat_pos[0]['publisher']}) is Positive, "
                f"whereas \"{cat_neg[0]['title']}\" ({cat_neg[0]['publisher']}) is Negative."
            )

    if not conflict_details:
        conflict_details.append("No major directional contradiction detected across retrieved sources.")

    return {
        "has_conflicting_reports": has_conflict,
        "conflict_summary": conflict_details,
        "positive_example": {
            "title": pos_items[0]["title"],
            "publisher": pos_items[0]["publisher"],
            "url": pos_items[0]["url"],
            "published_at": pos_items[0]["published_at_display"],
        }
        if pos_items
        else None,
        "negative_example": {
            "title": neg_items[0]["title"],
            "publisher": neg_items[0]["publisher"],
            "url": neg_items[0]["url"],
            "published_at": neg_items[0]["published_at_display"],
        }
        if neg_items
        else None,
        "uncertain_articles_count": len(uncertain_items),
        "uncertain_articles": [
            {
                "title": u["title"],
                "publisher": u["publisher"],
                "published_at": u["published_at_display"],
                "url": u["url"],
                "uncertainty_cues": u["uncertainty_cues"],
            }
            for u in uncertain_items[:6]
        ],
        "uncertainty_notice": (
            f"{len(uncertain_items)} article(s) contain speculative or unconfirmed language "
            f"(e.g., 'reportedly', 'considering', 'may', 'sources say') and should not be treated as confirmed company announcements."
            if uncertain_items
            else "No speculative or unconfirmed rumor cues detected in the retrieved headlines."
        ),
    }


def _build_executive_summary(
    company_name: str,
    ticker: str,
    market: str,
    overall_sentiment: str,
    sentiment_score: float,
    breakdown: Dict[str, Any],
    event_summaries: List[Dict[str, Any]],
    official_count: int,
    conflicts: Dict[str, Any],
) -> str:
    if breakdown["total"] == 0:
        return (
            f"No recent company-specific financial news was returned from permitted feeds for "
            f"{company_name} ({ticker} • {market}). No articles were fabricated."
        )

    lines = [
        f"News & Sentiment Briefing for {company_name} ({ticker} • {market}):",
        "",
        f"1. Overall Sentiment: {overall_sentiment} (Net Sentiment Score: {sentiment_score:+.1f}/100 across "
        f"{breakdown['total']} verified articles — {breakdown['positive_count']} Positive, "
        f"{breakdown['neutral_count']} Neutral, {breakdown['negative_count']} Negative).",
        "",
        f"2. Official Announcements & Source Coverage: Identified {official_count} official wire/regulatory/filing "
        f"announcement(s) alongside financial press reporting, each linked with original publisher and timestamp.",
    ]

    if event_summaries:
        top_ev = event_summaries[0]
        lines.append("")
        lines.append(
            f"3. Primary Corporate Theme — {top_ev['category']}: {top_ev['summary']} "
            f"Why it matters: {top_ev['investor_significance']}"
        )

    lines.append("")
    lines.append(
        f"4. Conflicts & Uncertainty Audit: {conflicts['conflict_summary'][0]} "
        f"{conflicts['uncertainty_notice']}"
    )
    return "\n".join(lines)


def run_news_sentiment_analysis(
    ticker: str,
    market: str,
    company_name: Optional[str] = None,
    max_articles: int = 20,
) -> Dict[str, Any]:
    """
    Executes Agent 5 News & Sentiment Analysis for a validated ticker & exchange.
    """
    clean_ticker = ticker.strip().upper()
    market_upper = market.strip().upper()

    yf_data = _fetch_yfinance_news_and_filings(clean_ticker, market_upper, company_name or "")
    resolved_name = company_name or yf_data["company_name"]
    yf_symbol = yf_data["yf_symbol"]

    rss_articles = _fetch_rss_news(clean_ticker, yf_symbol, market_upper, resolved_name)

    # Combine & deduplicate by normalized title
    combined_raw: List[Dict[str, Any]] = []
    seen_titles = set()
    for art in yf_data["articles"] + rss_articles:
        norm_title = re.sub(r"[^a-z0-9]+", "", art["title"].lower())[:80]
        if not norm_title or norm_title in seen_titles:
            continue
        seen_titles.add(norm_title)
        combined_raw.append(art)

    # Sort newest first
    combined_raw.sort(key=lambda a: a.get("published_at_iso") or "", reverse=True)
    selected_raw = combined_raw[:max_articles]

    analyzed_articles: List[Dict[str, Any]] = []
    official_announcements: List[Dict[str, Any]] = list(yf_data.get("filings", []))

    for art in selected_raw:
        text_for_nlp = f"{art['title']}. {art['summary']}"
        pred = predict_text_sentiment(text_for_nlp)
        category = _classify_event_category(art["title"], art["summary"])
        unc_cues = _detect_uncertainty(art["title"], art["summary"])
        is_official = _is_official_source(art["publisher"], art["title"], art["url"])

        enriched = {
            **art,
            "sentiment": pred["sentiment"],
            "confidence_pct": pred["confidence_pct"],
            "probabilities": pred["probabilities"],
            "model_used": pred["model_used"],
            "event_category": category,
            "is_official": is_official,
            "source_type": "Official / Wire / Filing" if is_official else "Financial Press",
            "is_uncertain": len(unc_cues) > 0,
            "uncertainty_cues": unc_cues,
        }
        analyzed_articles.append(enriched)
        if is_official:
            official_announcements.append(enriched)

    # Compute sentiment breakdown & net sentiment score (-100 to +100)
    total = len(analyzed_articles)
    pos_c = sum(1 for a in analyzed_articles if a["sentiment"] == "Positive")
    neg_c = sum(1 for a in analyzed_articles if a["sentiment"] == "Negative")
    neu_c = sum(1 for a in analyzed_articles if a["sentiment"] == "Neutral")

    net_score = round(((pos_c - neg_c) / total) * 100.0, 1) if total > 0 else 0.0
    overall_sentiment = (
        "Positive" if net_score >= 15.0
        else "Negative" if net_score <= -15.0
        else "Neutral"
    )

    breakdown = {
        "total": total,
        "positive_count": pos_c,
        "neutral_count": neu_c,
        "negative_count": neg_c,
        "positive_pct": round((pos_c / total) * 100.0, 1) if total else 0.0,
        "neutral_pct": round((neu_c / total) * 100.0, 1) if total else 0.0,
        "negative_pct": round((neg_c / total) * 100.0, 1) if total else 0.0,
    }

    event_summaries = _build_event_summaries(analyzed_articles)
    conflicts_and_uncertainties = _detect_conflicts_and_uncertainties(analyzed_articles)
    executive_summary = _build_executive_summary(
        company_name=resolved_name,
        ticker=clean_ticker,
        market=market_upper,
        overall_sentiment=overall_sentiment,
        sentiment_score=net_score,
        breakdown=breakdown,
        event_summaries=event_summaries,
        official_count=len(official_announcements),
        conflicts=conflicts_and_uncertainties,
    )

    feeds_used = sorted(
        list({a["source_feed"] for a in analyzed_articles} | {f["source_feed"] for f in official_announcements})
    )
    data_sources_str = ", ".join(feeds_used) if feeds_used else "Yahoo Finance & Permitted RSS Feeds"

    now_utc = datetime.now(timezone.utc)
    return {
        "ticker": clean_ticker,
        "yf_symbol": yf_symbol,
        "company_name": resolved_name,
        "market": market_upper,
        "data_sources": data_sources_str,
        "retrieved_at_utc": now_utc.isoformat(),
        "retrieved_at_local": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "overall_sentiment": overall_sentiment,
        "sentiment_score": net_score,
        "article_count": total,
        "sentiment_breakdown": breakdown,
        "event_summaries": event_summaries,
        "official_announcements": official_announcements,
        "conflicts_and_uncertainties": conflicts_and_uncertainties,
        "articles": analyzed_articles,
        "model_benchmark": get_sentiment_benchmark_summary(),
        "executive_summary": executive_summary,
    }
