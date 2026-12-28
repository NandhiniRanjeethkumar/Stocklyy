"""
preprocessing.py
================
Task 13.2 — Shared Financial Text Cleaning, Label Standardisation & Deduplication Keys

Imported by BOTH offline dataset preparation (`prepare_data.py`) and model inference
so tokenization/normalization stays identical without removing meaningful financial terms
(cashtags like `$AAPL`, tickers like `RELIANCE.NS`, percentages `+4.5%`, negation words,
currency figures, EPS/YoY/QoQ/10-K/Q3 terms are strictly preserved).
"""

from __future__ import annotations

import html
import re
from typing import Optional


CANONICAL_LABELS = ("NEGATIVE", "NEUTRAL", "POSITIVE")
LABEL_TO_ID = {"NEGATIVE": 0, "NEUTRAL": 1, "POSITIVE": 2}
ID_TO_LABEL = {0: "NEGATIVE", 1: "NEUTRAL", 2: "POSITIVE"}

_URL_RE = re.compile(r"https?://\S+|www\.\S+", flags=re.IGNORECASE)
_RT_PREFIX_RE = re.compile(r"^(?:#?rt\s+@?[a-z0-9_]+:?\s*)+", flags=re.IGNORECASE)
_MENTION_RE = re.compile(r"(?<![A-Za-z0-9_])@[A-Za-z0-9_]+")
_HASHTAG_RE = re.compile(r"#([A-Za-z0-9_]+)")
_CTRL_RE = re.compile(r"[\x00-\x1f\x7f\u200b-\u200f\ufeff]")
_WHITESPACE_RE = re.compile(r"\s+")
_DEDUP_PUNCT_RE = re.compile(r"[^a-z0-9$\s]+")


def clean_financial_text(text: Optional[str]) -> str:
    """
    Clean raw financial tweet/news text without stripping critical domain tokens:
      - Unescapes HTML entities (&amp;, &gt;, &nbsp;)
      - Strips URLs and repetitive RT @handle: prefixes
      - Normalizes @mentions out while retaining #hashtag words (e.g. #Tesla -> Tesla)
      - Preserves $CASHTAGS, tickers (RELIANCE.NS), percentages (+3.5%, -2.1%),
        currency symbols ($, Rs, INR, EUR), and negation words (not, no, missed, below)
    """
    if text is None:
        return ""
    s = html.unescape(str(text))
    s = s.replace("\xa0", " ")
    s = _CTRL_RE.sub(" ", s)
    s = _URL_RE.sub(" ", s)

    # Iteratively strip stacked RT @user: markers at the beginning of retweets
    while True:
        updated = _RT_PREFIX_RE.sub("", s.lstrip()).strip()
        if updated == s.strip():
            break
        s = updated

    s = _MENTION_RE.sub(" ", s)
    s = _HASHTAG_RE.sub(r"\1", s)
    s = _WHITESPACE_RE.sub(" ", s).strip()
    return s


def canonical_dedup_key(cleaned_text: str) -> str:
    """
    Aggressive normalized fingerprint for catching exact, punctuation, casing,
    and minor-variant duplicates prior to cosine near-duplicate filtering.
    """
    s = cleaned_text.lower()
    s = _DEDUP_PUNCT_RE.sub(" ", s)
    s = _WHITESPACE_RE.sub(" ", s).strip()
    return s


def is_valid_financial_text(cleaned_text: str, min_tokens: int = 3, min_alpha_chars: int = 10) -> bool:
    """Reject empty or ultra-short meaningless noise fragments (e.g. 'adding', single emoji)."""
    if not cleaned_text:
        return False
    tokens = cleaned_text.split()
    if len(tokens) < min_tokens:
        return False
    alpha_cnt = sum(1 for ch in cleaned_text if ch.isalpha())
    return alpha_cnt >= min_alpha_chars
