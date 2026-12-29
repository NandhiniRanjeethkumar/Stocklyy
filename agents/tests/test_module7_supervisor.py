from agents.supervisor_agent import SupervisorAgent


def test_conflicts_and_readiness():
    outputs = {
        "technical": {"trend_signal": "Bullish / Uptrend", "latest_close": 3850.0},
        "fundamental": {"as_of_date": "2026-09-30", "investment_takeaway": "Weak margins and caution"},
        "news": {"overall_sentiment": "Positive", "sentiment_breakdown": {"total_articles": 4}},
        "risk": {"overall_risk_level": "High", "risk_score": 78},
    }
    conflicts = SupervisorAgent._detect_conflicts(outputs)
    assert len(conflicts) == 2

    ready_ok = SupervisorAgent._compute_report_ready({
        "technical": "completed",
        "fundamental": "completed",
        "news": "completed",
        "risk": "completed",
    })
    assert ready_ok is True

    ready_blocked = SupervisorAgent._compute_report_ready({
        "technical": "completed",
        "fundamental": "unavailable",
        "news": "completed",
        "risk": "completed",
    })
    assert ready_blocked is False


def test_retry_stops_and_marks_unavailable():
    calls = {"n": 0}

    def boom():
        calls["n"] += 1
        raise RuntimeError("feed timeout")

    state = {
        "max_retries": 2,
        "retry_counts": {},
        "agent_outputs": {},
        "task_progress": {},
        "errors": {},
    }
    out = SupervisorAgent._run_agent_with_retry(state, "news", boom)
    assert calls["n"] == 3  # 1 initial + 2 retries
    assert out["task_progress"]["news"] == "unavailable"
    assert out["agent_outputs"]["news"] == {}
    assert "feed timeout" in out["errors"]["news"]