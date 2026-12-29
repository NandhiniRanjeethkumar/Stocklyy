from app.supervisor_agent import execute_agent, supervisor_node

def test_agent_success():
    def successful_agent(symbol):
        return {
            "symbol": symbol,
            "status": "Success"
        }

    result = execute_agent(
        successful_agent,
        "TCS.NS",
        max_retries=0
    )

    assert result["symbol"] == "TCS.NS"
    assert result["_execution"]["status"] == "Completed"
    assert result["_execution"]["attempts"] == 1


def test_agent_failure():
    def failing_agent(symbol):
        raise ValueError("Simulated agent failure")

    result = execute_agent(
        failing_agent,
        "TCS.NS",
        max_retries=2
    )

    assert "error" in result
    assert result["_execution"]["status"] == "Failed"
    assert result["_execution"]["attempts"] == 3
def test_supervisor_partial_research():

    state = {
        "symbol": "TCS.NS",

        "fundamental_result": {
            "data": {
                "company_name": "Tata Consultancy Services"
            },
            "financial_assessment": {
                "financial_health": "Strong"
            }
        },

        "technical_result": {
            "overall_signal": "Buy",
            "trend": "Bullish",
            "rsi": 50
        },

        "news_result": {
            "overall_sentiment": "Positive",
            "total_articles": 2
        },

        "risk_result": {
            "error": "Simulated risk agent failure"
        }
    }

    result = supervisor_node(state)

    report = result["final_report"]

    assert report["overall_assessment"] == "Partial Research"
    assert report["agent_status"]["risk"] == "Failed"
    assert report["failed_agents"] == 1
def test_supervisor_partially_completed_agent():

    state = {
        "symbol": "TCS.NS",

        "fundamental_result": {
            "data": {
                "company_name": "Tata Consultancy Services"
            }
        },

        "technical_result": {
            "overall_signal": "Buy",
            "trend": "Bullish",
            "rsi": 50
        },

        "news_result": {
            "overall_sentiment": "Positive",
            "total_articles": 2
        },

        "risk_result": {
            "risk_level": "Medium",
            "annualized_volatility": 31.91,
            "maximum_drawdown": 37.92
        }
    }

    result = supervisor_node(state)

    report = result["final_report"]

    assert report["agent_status"]["fundamental"] == "Partially Completed"
    assert report["partially_completed_agents"] == 1
    assert report["overall_assessment"] == "Partial Research"
def test_supervisor_insufficient_data():

    state = {
        "symbol": "TCS.NS",

        "fundamental_result": {
            "error": "Fundamental agent failed"
        },

        "technical_result": {
            "error": "Technical agent failed"
        },

        "news_result": {
            "error": "News agent failed"
        },

        "risk_result": {
            "error": "Risk agent failed"
        }
    }

    result = supervisor_node(state)

    report = result["final_report"]

    assert report["overall_assessment"] == "Insufficient Data"

    assert report["agent_status"]["fundamental"] == "Failed"
    assert report["agent_status"]["technical"] == "Failed"
    assert report["agent_status"]["news"] == "Failed"
    assert report["agent_status"]["risk"] == "Failed"
def test_complete_langgraph_workflow(monkeypatch):

    import app.supervisor_agent as supervisor

    def mock_fundamental(symbol):
        return {
            "data": {"company_name": "TCS"},
            "financial_assessment": {
                "financial_health": "Strong"
            }
        }

    def mock_technical(symbol):
        return {
            "overall_signal": "Buy",
            "trend": "Bullish",
            "rsi": 50
        }

    def mock_news(symbol):
        return {
            "overall_sentiment": "Positive",
            "total_articles": 2
        }

    def mock_risk(symbol):
        return {
            "risk_level": "Low",
            "annualized_volatility": 20,
            "maximum_drawdown": 10
        }

    monkeypatch.setattr(
        supervisor, "analyze_fundamentals", mock_fundamental
    )

    monkeypatch.setattr(
        supervisor, "analyze_technical", mock_technical
    )

    monkeypatch.setattr(
        supervisor, "analyze_news", mock_news
    )

    monkeypatch.setattr(
        supervisor, "analyze_risk", mock_risk
    )

    initial_state = {
        "symbol": "TCS.NS",
        "fundamental_result": {},
        "technical_result": {},
        "news_result": {},
        "risk_result": {},
        "final_report": {}
    }

    result = supervisor.research_graph.invoke(initial_state)

    report = result["final_report"]

    assert report["overall_assessment"] == "Positive"
    assert report["completed_agents"] == 4
    assert report["failed_agents"] == 0
def test_langgraph_workflow_with_one_failed_agent(monkeypatch):

    import app.supervisor_agent as supervisor

    def mock_fundamental(symbol):
        return {
            "data": {"company_name": "TCS"},
            "financial_assessment": {
                "financial_health": "Strong"
            }
        }

    def mock_technical(symbol):
        return {
            "overall_signal": "Buy",
            "trend": "Bullish",
            "rsi": 50
        }

    def mock_news(symbol):
        return {
            "overall_sentiment": "Positive",
            "total_articles": 2
        }

    def mock_risk(symbol):
        raise ValueError("Simulated risk agent failure")

    monkeypatch.setattr(
        supervisor, "analyze_fundamentals", mock_fundamental
    )

    monkeypatch.setattr(
        supervisor, "analyze_technical", mock_technical
    )

    monkeypatch.setattr(
        supervisor, "analyze_news", mock_news
    )

    monkeypatch.setattr(
        supervisor, "analyze_risk", mock_risk
    )

    # Avoid waiting between retry attempts
    monkeypatch.setattr(
        supervisor.time, "sleep", lambda _: None
    )

    initial_state = {
        "symbol": "TCS.NS",
        "fundamental_result": {},
        "technical_result": {},
        "news_result": {},
        "risk_result": {},
        "final_report": {}
    }

    result = supervisor.research_graph.invoke(initial_state)

    report = result["final_report"]

    assert report["overall_assessment"] == "Partial Research"
    assert report["completed_agents"] == 3
    assert report["failed_agents"] == 1
    assert report["agent_status"]["risk"] == "Failed"
def test_langgraph_workflow_all_agents_fail(monkeypatch):

    import app.supervisor_agent as supervisor

    def failing_agent(symbol):
        raise ValueError("Simulated agent failure")

    monkeypatch.setattr(
        supervisor, "analyze_fundamentals", failing_agent
    )

    monkeypatch.setattr(
        supervisor, "analyze_technical", failing_agent
    )

    monkeypatch.setattr(
        supervisor, "analyze_news", failing_agent
    )

    monkeypatch.setattr(
        supervisor, "analyze_risk", failing_agent
    )

    monkeypatch.setattr(
        supervisor.time, "sleep", lambda _: None
    )

    initial_state = {
        "symbol": "TCS.NS",
        "fundamental_result": {},
        "technical_result": {},
        "news_result": {},
        "risk_result": {},
        "final_report": {}
    }

    result = supervisor.research_graph.invoke(initial_state)

    report = result["final_report"]

    assert report["overall_assessment"] == "Insufficient Data"
    assert report["completed_agents"] == 0
    assert report["failed_agents"] == 4

    for agent in ["fundamental", "technical", "news", "risk"]:
        assert report["agent_status"][agent] == "Failed"