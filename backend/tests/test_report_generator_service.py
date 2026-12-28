import os
from pathlib import Path
import sys
import unittest
from unittest.mock import MagicMock, patch
from uuid import uuid4

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

os.environ.setdefault("DATABASE_URL", "postgresql://test_user:test_pass@localhost:5432/test_db")
os.environ.setdefault("JWT_SECRET_KEY", "unit-test-secret-key-at-least-32-bytes")
os.environ.setdefault("GOOGLE_CLIENT_ID", "unit-test-google-client-id")

from app.services.report_generator_service import (
    TAG_CALCULATED,
    TAG_FACTUAL,
    TAG_INTERPRETATION,
    generate_markdown_research_report,
)
from app.services.orchestrator_service import _persist_to_research_history


def _complete_sample_result():
    return {
        "orchestration_status": "COMPLETED",
        "disclaimer": "Informational research only.",
        "company": {
            "company_name": "Reliance Industries Limited",
            "normalized_symbol": "RELIANCE.NS",
            "market": "NSE",
            "sector": "Energy",
            "industry": "Oil & Gas Refining & Marketing",
            "currency": "INR",
            "website": "https://www.ril.com",
        },
        "agent_statuses": {
            "fundamental": {
                "status": "SUCCESS",
                "duration_ms": 1200,
                "retry_count": 0,
                "freshness_status": "available",
                "data_source": "Yahoo Finance (yfinance)",
            },
            "technical": {
                "status": "SUCCESS",
                "duration_ms": 450,
                "retry_count": 0,
                "freshness_status": "fresh",
                "data_source": "Yahoo Finance (via yfinance)",
            },
            "news_sentiment": {
                "status": "SUCCESS",
                "duration_ms": 2300,
                "retry_count": 0,
                "freshness_status": "fresh",
                "data_source": "Yahoo Finance News, NSE Announcements",
            },
            "risk_analysis": {
                "status": "SUCCESS",
                "duration_ms": 800,
                "retry_count": 0,
                "freshness_status": "fresh",
                "data_source": "Yahoo Finance (via yfinance)",
            },
            "forecast": {
                "status": "SUCCESS",
                "duration_ms": 900,
                "retry_count": 0,
                "freshness_status": "fresh",
                "data_source": "Yahoo Finance (via yfinance)",
            },
        },
        "timestamps": {
            "orchestrated_at_utc": "2026-12-23T08:00:00Z",
            "earliest_agent_data_at_utc": "2026-12-22T10:00:00Z",
        },
        "data_sources": [
            {
                "agent": "fundamental",
                "source": "Yahoo Finance (yfinance)",
                "freshness_status": "available",
                "retrieved_at": "2026-12-23T07:59:55Z",
            },
            {
                "agent": "news_sentiment",
                "source": "NSE India Corporate Announcements",
                "freshness_status": "fresh",
                "retrieved_at": "2026-12-23T07:59:58Z",
            },
        ],
        "combined_summary": {
            "orchestration_status": "COMPLETED",
            "workflow_engine": "langgraph",
            "core_agents_succeeded": 3,
            "core_agents_total": 3,
            "executive_overview": "Unified research synthesis for RELIANCE.NS.",
            "fundamental": {
                "available": True,
                "sector": "Energy",
                "industry": "Oil & Gas Refining & Marketing",
                "currency": "INR",
                "market_price": 1246.0,
                "profitability_classification": "Moderately Profitable",
                "revenue_growth_yoy_pct": 9.59,
                "net_margin_pct": 7.64,
                "roe_pct": 8.93,
                "debt_to_equity": 0.44,
                "data_quality_status": "Reliable",
            },
            "technical": {
                "available": True,
                "latest_bar_date": "2026-12-22",
                "latest_close": 1246.0,
                "trend": "MIXED",
                "volatility_regime": "LOW_VS_60D",
                "rsi_14": 33.38,
                "freshness_status": "fresh",
            },
            "news_sentiment": {
                "available": True,
                "classified_items_count": 2,
                "duplicates_removed": 0,
                "freshness_status": "fresh",
                "overall_dominant_label": "NEUTRAL",
                "overall_mean_confidence": 0.81,
                "overall_mean_sentiment_score": 0.12,
                "news_dominant_label": "POSITIVE",
                "news_count": 1,
                "official_announcements_dominant_label": "NEUTRAL",
                "official_announcements_count": 1,
            },
            "risk_analysis": {
                "available": True,
                "overall_risk_level": "LOW",
                "vol_21d_ann_pct": 25.44,
                "vol_21d_estimation_type": "deterministic_fallback",
                "tail_5d_5pct_var_pct": -5.72,
                "tail_5d_5pct_cvar_pct": -7.13,
                "tail_5d_estimation_type": "deterministic_fallback",
                "drawdown_52w_pct": None,
                "downside_beta_60d": 1.151,
            },
            "forecast": {
                "available": True,
                "horizon": "1w",
                "model_kind": "trained_ml",
                "model_name": "HistGradientBoosting L1",
                "model_version": "task12_43-v1.0",
                "forecast_end_date": "2026-12-29",
                "forecast_end_price": 1255.1,
                "expected_return_pct": 0.73,
                "fallback_reason": None,
            },
        },
        "fundamental_analysis": {
            "analysis": {
                "profitability": [{"Gross_Profit_Margin_%": 22.1, "Operating_Margin_%": 11.4}],
            }
        },
        "technical_analysis": {
            "indicators": {
                "sma_20": 1324.96,
                "sma_50": 1279.95,
                "sma_200": 1310.26,
                "ema_12": 1285.38,
                "ema_26": 1300.88,
                "ema_50": 1294.52,
                "macd": -15.5,
                "macd_signal": -0.35,
                "macd_histogram": -15.15,
                "atr_14": 27.36,
            }
        },
        "news_and_sentiment": {
            "items": [
                {
                    "title": "Reliance posts steady refining margins",
                    "url": "https://example.com/news/reliance-margins",
                    "source": "Example Wire",
                    "published_at": "2026-12-22T09:30:00Z",
                    "source_kind": "news",
                    "sentiment_label": "POSITIVE",
                    "confidence": 0.88,
                },
                {
                    "title": "NSE Board Meeting Intimation",
                    "url": "https://nsearchives.nseindia.com/filing/reliance-123.pdf",
                    "source": "NSE India",
                    "published_at": "2026-12-21T16:00:00Z",
                    "source_kind": "official_announcement",
                    "sentiment_label": "NEUTRAL",
                    "confidence": 0.74,
                },
            ]
        },
        "risk_analysis": {
            "historical_risk_metrics": {"drawdown_52w_pct": None, "downside_beta_60d": 1.151},
            "ml_volatility_21d": {
                "estimation_type": "deterministic_fallback",
                "fallback_reason": "INSUFFICIENT_HISTORY: 247 < 260 bars.",
            },
            "tail_risk_5d_5pct": {"estimation_type": "deterministic_fallback"},
            "risk_factors": [{"factor": "Beta Exposure", "description": "Elevated downside beta."}],
        },
        "technical_forecast": {
            "forecast_points": [
                {
                    "date": "2026-12-29",
                    "point_estimate": 1255.1,
                    "lower_80": 1200.0,
                    "upper_80": 1310.0,
                    "lower_95": 1160.0,
                    "upper_95": 1350.0,
                }
            ]
        },
        "devils_advocate": {
            "overall_challenge_level": "MODERATE_CONFLICT",
            "data_completeness_status": "COMPLETE",
            "challenge_count": 1,
            "high_severity_count": 0,
            "medium_severity_count": 1,
            "challenges": [
                {
                    "rule_id": "DA_06_BEARISH_TECH_VS_POSITIVE_NEWS",
                    "severity": "MEDIUM",
                    "explanation": "Positive news diverges from mixed/soft technical momentum.",
                    "evidence": {"news_label": "POSITIVE", "technical_rsi": 33.38},
                }
            ],
            "incomplete_data_notices": [],
        },
        "limitations": ["risk_analysis: 52w drawdown unavailable with 247 bars."],
        "errors": [],
    }


class TestReportGeneratorService(unittest.TestCase):
    def test_complete_report_includes_all_ten_sections_links_timestamps_and_tags(self):
        out = generate_markdown_research_report(
            company_name="Reliance Industries Limited",
            normalized_symbol="RELIANCE.NS",
            resolved_market="NSE",
            analysis_period="1y",
            orchestration_result=_complete_sample_result(),
        )
        md = out["report_content"]

        # All 10 required sections
        for heading in (
            "## 1. Company Overview",
            "## 2. Fundamental Analysis",
            "## 3. Technical Analysis",
            "## 4. News & Sentiment Analysis",
            "## 5. Risk Assessment",
            "## 6. Forecast Analysis",
            "## 7. Cross-Agent Agreements",
            "## 8. Devil's Advocate Conflicts",
            "## 9. Supporting Sources & Timestamps",
            "## 10. Missing Data, Limitations & Uncertainty",
        ):
            self.assertIn(heading, md)

        # Data classification tags clearly separated
        self.assertIn(TAG_FACTUAL, md)
        self.assertIn(TAG_CALCULATED, md)
        self.assertIn(TAG_INTERPRETATION, md)

        # News & announcement URLs and timestamps preserved
        self.assertIn("https://example.com/news/reliance-margins", md)
        self.assertIn("https://nsearchives.nseindia.com/filing/reliance-123.pdf", md)
        self.assertIn("2026-12-22T09:30:00Z", md)
        self.assertIn("2026-12-23T07:59:55Z", md)
        self.assertIn("2026-12-23T08:00:00Z", md)

        # Agreements & Devil's Advocate conflicts with evidence
        self.assertIn("Moderately Profitable", md)
        self.assertIn("DA_06_BEARISH_TECH_VS_POSITIVE_NEWS", md)
        self.assertIn("news_label=POSITIVE", md)
        self.assertIn("technical_rsi=33.38", md)

        # Missing value never fabricated as 0
        self.assertIn("**52w Drawdown:** Not Available", md)
        self.assertIn("1160.00 to 1350.00", md)
        self.assertIn("risk_analysis: 52w drawdown unavailable", out["limitations_text"])

    def test_partial_agent_failure_disclosed_without_fabricating_values(self):
        payload = _complete_sample_result()
        payload["orchestration_status"] = "PARTIAL_SUCCESS"
        payload["agent_statuses"]["news_sentiment"] = {
            "status": "UNAVAILABLE",
            "duration_ms": 50,
            "retry_count": 0,
            "freshness_status": "unavailable",
            "data_source": None,
            "error_code": "NO_NEWS_AVAILABLE",
            "error": "All news providers returned empty results.",
        }
        payload["combined_summary"]["news_sentiment"] = {"available": False}
        payload["news_and_sentiment"] = None
        payload["devils_advocate"] = {
            "overall_challenge_level": "INSUFFICIENT_DATA",
            "data_completeness_status": "PARTIAL_UPSTREAM_DATA",
            "challenge_count": 0,
            "high_severity_count": 0,
            "medium_severity_count": 0,
            "challenges": [],
            "incomplete_data_notices": ["News & Sentiment Agent unavailable."],
        }

        out = generate_markdown_research_report(
            company_name="Reliance Industries Limited",
            normalized_symbol="RELIANCE.NS",
            resolved_market="NSE",
            analysis_period="1y",
            orchestration_result=payload,
        )
        md = out["report_content"]

        self.assertIn("PARTIAL_SUCCESS", md)
        self.assertIn("NO_NEWS_AVAILABLE", md)
        self.assertIn("All news providers returned empty results.", md)
        self.assertIn("News & Sentiment Agent unavailable.", md)
        self.assertNotIn("https://example.com/news/reliance-margins", md)
        self.assertIn("## 2. Fundamental Analysis", md)
        self.assertIn("8.93%", md)

    def test_persist_to_research_history_uses_canonical_report_generator(self):
        db = MagicMock()
        user_id = uuid4()
        fake_task_id = uuid4()
        fake_report_id = uuid4()
        payload = _complete_sample_result()

        def _fake_refresh(obj):
            obj.task_id = fake_task_id

        db.refresh.side_effect = _fake_refresh
        fake_report = MagicMock()
        fake_report.report_id = fake_report_id

        with (
            patch("app.services.orchestrator_service.mark_research_processing"),
            patch("app.services.orchestrator_service.update_task_data_retrieval"),
            patch(
                "app.services.orchestrator_service.complete_research_task",
                return_value=fake_report,
            ) as mock_complete,
        ):
            tid, rid, state = _persist_to_research_history(
                db=db,
                user_id=user_id,
                company_name="Reliance Industries Limited",
                normalized_symbol="RELIANCE.NS",
                resolved_market="NSE",
                analysis_period="1y",
                orchestration_result=payload,
            )

        self.assertEqual(tid, str(fake_task_id))
        self.assertEqual(rid, str(fake_report_id))
        self.assertEqual(state, "COMPLETED_SAVED")
        kwargs = mock_complete.call_args.kwargs
        self.assertIn("## 9. Supporting Sources & Timestamps", kwargs["report_content"])
        self.assertIn(TAG_CALCULATED, kwargs["report_content"])
        self.assertIn("DA_06_BEARISH_TECH_VS_POSITIVE_NEWS", kwargs["report_content"])


if __name__ == "__main__":
    unittest.main()
