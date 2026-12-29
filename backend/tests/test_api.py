from fastapi.testclient import TestClient
from app.main import app
from uuid import uuid4

client = TestClient(app)


def test_root_endpoint():
    response = client.get("/")

    assert response.status_code == 200
    assert response.json()["status"] == "Backend is running successfully"


def test_database_connection():
    response = client.get("/db-check")

    assert response.status_code == 200
    assert response.json()["database"] == "PostgreSQL connected successfully!"
def test_user_registration():
    email = f"test_{uuid4().hex[:8]}@example.com"

    payload = {
        "full_name": "Test Student",
        "email": email,
        "password": "TestPass123"
    }

    response = client.post("/register", json=payload)

    assert response.status_code == 201
    assert response.json()["full_name"] == "Test Student"
    assert response.json()["email"] == email


def test_duplicate_email_registration():
    email = f"duplicate_{uuid4().hex[:8]}@example.com"

    payload = {
        "full_name": "Test Student",
        "email": email,
        "password": "TestPass123"
    }

    first_response = client.post("/register", json=payload)
    second_response = client.post("/register", json=payload)

    assert first_response.status_code == 201
    assert second_response.status_code == 409
    assert second_response.json()["detail"] == "Email already registered"
def test_registration_invalid_email():
    payload = {
        "full_name": "Test Student",
        "email": "invalid-email",
        "password": "TestPass123"
    }

    response = client.post("/register", json=payload)

    assert response.status_code == 422


def test_registration_short_password():
    payload = {
        "full_name": "Test Student",
        "email": f"short_{uuid4().hex[:8]}@example.com",
        "password": "123"
    }

    response = client.post("/register", json=payload)

    assert response.status_code == 422
def test_user_login():
    email = f"login_{uuid4().hex[:8]}@example.com"
    password = "TestPass123"

    client.post(
        "/register",
        json={
            "full_name": "Login Student",
            "email": email,
            "password": password
        }
    )

    response = client.post(
        "/login",
        data={
            "username": email,
            "password": password
        }
    )

    assert response.status_code == 200
    assert "access_token" in response.json()
    assert response.json()["token_type"] == "bearer"


def test_login_invalid_password():
    email = f"wrong_{uuid4().hex[:8]}@example.com"

    client.post(
        "/register",
        json={
            "full_name": "Login Student",
            "email": email,
            "password": "TestPass123"
        }
    )

    response = client.post(
        "/login",
        data={
            "username": email,
            "password": "WrongPass123"
        }
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid email or password"
def test_get_current_user():
    email = f"profile_{uuid4().hex[:8]}@example.com"
    password = "TestPass123"

    client.post(
        "/register",
        json={
            "full_name": "Profile Student",
            "email": email,
            "password": password
        }
    )

    login_response = client.post(
        "/login",
        data={
            "username": email,
            "password": password
        }
    )

    token = login_response.json()["access_token"]

    response = client.get(
        "/users/me",
        headers={
            "Authorization": f"Bearer {token}"
        }
    )

    assert response.status_code == 200
    assert response.json()["email"] == email
    assert response.json()["full_name"] == "Profile Student"
def test_profile_without_token():
    response = client.get("/users/me")

    assert response.status_code == 401
    assert response.json()["detail"] == "Not authenticated"
def test_profile_without_token():
    response = client.get("/users/me")

    assert response.status_code == 401
    assert response.json()["detail"] == "Not authenticated"
def test_get_saved_stocks():
    email = f"watchlist_{uuid4().hex[:8]}@example.com"
    password = "TestPass123"

    client.post(
        "/register",
        json={
            "full_name": "Watchlist Student",
            "email": email,
            "password": password
        }
    )

    login_response = client.post(
        "/login",
        data={
            "username": email,
            "password": password
        }
    )

    token = login_response.json()["access_token"]

    headers = {
        "Authorization": f"Bearer {token}"
    }

    response = client.get(
        "/saved-stocks",
        headers=headers
    )

    assert response.status_code == 200
    assert response.json()["total"] == 0
    assert response.json()["saved_stocks"] == []
def test_save_stock():
    email = f"save_{uuid4().hex[:8]}@example.com"
    password = "TestPass123"

    client.post(
        "/register",
        json={
            "full_name": "Save Stock Student",
            "email": email,
            "password": password
        }
    )

    login_response = client.post(
        "/login",
        data={
            "username": email,
            "password": password
        }
    )

    token = login_response.json()["access_token"]

    response = client.post(
        "/saved-stocks",
        params={"symbol": "INFY.NS"},
        headers={"Authorization": f"Bearer {token}"}
    )

    assert response.status_code == 200
    assert response.json()["message"] == "Stock saved successfully"
    assert response.json()["symbol"] == "INFY.NS"
def test_duplicate_stock_save():
    email = f"duplicate_stock_{uuid4().hex[:8]}@example.com"
    password = "TestPass123"

    client.post(
        "/register",
        json={
            "full_name": "Duplicate Stock Student",
            "email": email,
            "password": password
        }
    )

    login_response = client.post(
        "/login",
        data={
            "username": email,
            "password": password
        }
    )

    token = login_response.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    first_response = client.post(
        "/saved-stocks",
        params={"symbol": "INFY.NS"},
        headers=headers
    )

    second_response = client.post(
        "/saved-stocks",
        params={"symbol": "INFY.NS"},
        headers=headers
    )

    assert first_response.status_code == 200
    assert second_response.status_code == 400
    assert second_response.json()["detail"] == "Stock already saved"
def test_delete_saved_stock():
    email = f"delete_{uuid4().hex[:8]}@example.com"
    password = "TestPass123"

    client.post(
        "/register",
        json={
            "full_name": "Delete Stock Student",
            "email": email,
            "password": password
        }
    )

    login_response = client.post(
        "/login",
        data={
            "username": email,
            "password": password
        }
    )

    token = login_response.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    save_response = client.post(
        "/saved-stocks",
        params={"symbol": "TCS.NS"},
        headers=headers
    )

    stock_id = save_response.json()["id"]

    delete_response = client.delete(
        f"/saved-stocks/{stock_id}",
        headers=headers
    )

    assert delete_response.status_code == 200
    assert delete_response.json()["message"] == "Stock removed successfully"
def test_stock_search():
    response = client.get(
        "/stocks/search",
        params={"query": "TCS"}
    )

    assert response.status_code == 200
    assert response.json()["query"] == "TCS"
    assert len(response.json()["results"]) > 0
def test_stock_search_no_results(monkeypatch):
    from app import main

    monkeypatch.setattr(
        main,
        "search_stock",
        lambda query: []
    )

    response = client.get(
        "/stocks/search",
        params={"query": "INVALID123"}
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "No stocks found"
def test_stock_price(monkeypatch):
    from app import main

    monkeypatch.setattr(
        main,
        "get_stock_price",
        lambda symbol: {
            "symbol": symbol,
            "price": 2492.40,
            "currency": "INR"
        }
    )

    response = client.get("/stocks/TCS.NS/price")

    assert response.status_code == 200
    assert response.json()["symbol"] == "TCS.NS"
    assert response.json()["price"] == 2492.40
def test_stock_price_not_found(monkeypatch):
    from app import main

    monkeypatch.setattr(
        main,
        "get_stock_price",
        lambda symbol: None
    )

    response = client.get("/stocks/INVALID123/price")

    assert response.status_code == 404
    assert response.json()["detail"] == "Stock data not found"
def test_stock_history(monkeypatch):
    from app import main

    mock_history = [
        {
            "date": "2026-12-28",
            "open": 2500.0,
            "high": 2520.0,
            "low": 2480.0,
            "close": 2492.4,
            "volume": 100000
        }
    ]

    monkeypatch.setattr(
        main,
        "get_historical_data",
        lambda symbol, period: mock_history
    )

    response = client.get(
        "/stocks/TCS.NS/history",
        params={"period": "1mo"}
    )

    assert response.status_code == 200
    assert response.json()["symbol"] == "TCS.NS"
    assert response.json()["period"] == "1mo"
    assert len(response.json()["history"]) == 1
def test_stock_history_invalid_period():
    response = client.get(
        "/stocks/TCS.NS/history",
        params={"period": "invalid"}
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Invalid period"
def test_fundamental_analysis(monkeypatch):
    from app import main

    mock_result = {
        "analysis_type": "Fundamental Analysis",
        "data": {
            "symbol": "TCS.NS",
            "company_name": "Tata Consultancy Services Limited"
        }
    }

    monkeypatch.setattr(
        main,
        "analyze_fundamentals",
        lambda symbol: mock_result
    )

    response = client.get("/agents/fundamental/TCS.NS")

    assert response.status_code == 200
    assert response.json()["analysis_type"] == "Fundamental Analysis"
    assert response.json()["data"]["symbol"] == "TCS.NS"
def test_fundamental_analysis_error(monkeypatch):
    from app import main

    monkeypatch.setattr(
        main,
        "analyze_fundamentals",
        lambda symbol: {"error": "Stock symbol not found"}
    )

    response = client.get("/agents/fundamental/INVALID123")

    assert response.status_code == 404
    assert response.json()["detail"] == "Stock symbol not found"
def test_technical_analysis(monkeypatch):
    from app import main

    mock_result = {
        "analysis_type": "Technical Analysis",
        "symbol": "TCS.NS",
        "overall_signal": "Neutral",
        "trend": "Bullish",
        "rsi": 46.09
    }

    monkeypatch.setattr(
        main,
        "analyze_technical",
        lambda symbol: mock_result
    )

    response = client.get("/agents/technical/TCS.NS")

    assert response.status_code == 200
    assert response.json()["analysis_type"] == "Technical Analysis"
    assert response.json()["symbol"] == "TCS.NS"
def test_technical_analysis_error(monkeypatch):
    from app import main

    monkeypatch.setattr(
        main,
        "analyze_technical",
        lambda symbol: {"error": "No historical stock data available"}
    )

    response = client.get("/agents/technical/INVALID123")

    assert response.status_code == 404
    assert response.json()["detail"] == "No historical stock data available"
def test_news_analysis(monkeypatch):
    from app import main

    mock_result = {
        "analysis_type": "News Analysis",
        "symbol": "TCS.NS",
        "total_articles": 2,
        "overall_sentiment": "Positive"
    }

    monkeypatch.setattr(
        main,
        "analyze_news",
        lambda symbol: mock_result
    )

    response = client.get("/agents/news/TCS.NS")

    assert response.status_code == 200
    assert response.json()["analysis_type"] == "News Analysis"
    assert response.json()["symbol"] == "TCS.NS"
    assert response.json()["total_articles"] == 2
def test_news_analysis_error(monkeypatch):
    from app import main

    monkeypatch.setattr(
        main,
        "analyze_news",
        lambda symbol: {"error": "News analysis failed"}
    )

    response = client.get("/agents/news/INVALID123")

    assert response.status_code == 404
    assert response.json()["detail"] == "News analysis failed"
def test_risk_analysis(monkeypatch):
    from app import main

    mock_result = {
        "analysis_type": "Advanced Risk Analysis",
        "symbol": "TCS.NS",
        "annualized_volatility": 31.91,
        "maximum_drawdown": 37.92,
        "risk_level": "Medium"
    }

    monkeypatch.setattr(
        main,
        "analyze_risk",
        lambda symbol: mock_result
    )

    response = client.get("/agents/risk/TCS.NS")

    assert response.status_code == 200
    assert response.json()["analysis_type"] == "Advanced Risk Analysis"
    assert response.json()["symbol"] == "TCS.NS"
    assert response.json()["risk_level"] == "Medium"
def test_risk_analysis_error(monkeypatch):
    from app import main

    monkeypatch.setattr(
        main,
        "analyze_risk",
        lambda symbol: {"error": "Insufficient stock data for risk analysis"}
    )

    response = client.get("/agents/risk/INVALID123")

    assert response.status_code == 404
    assert response.json()["detail"] == "Insufficient stock data for risk analysis"
def test_full_research(monkeypatch):
    from app import main
    import yfinance as yf

    email = f"research_{uuid4().hex[:8]}@example.com"

    client.post(
        "/register",
        json={
            "full_name": "Research Student",
            "email": email,
            "password": "TestPass123"
        }
    )

    login_response = client.post(
        "/login",
        data={
            "username": email,
            "password": "TestPass123"
        }
    )

    token = login_response.json()["access_token"]

    class MockHistory:
        empty = False

    class MockTicker:
        def __init__(self, symbol):
            self.symbol = symbol

        def history(self, period):
            return MockHistory()

    monkeypatch.setattr(yf, "Ticker", MockTicker)

    mock_report = {
        "symbol": "TCS.NS",
        "overall_assessment": "Positive",
        "research_score": 8,
        "coverage": 100
    }

    monkeypatch.setattr(
        main,
        "run_full_research",
        lambda symbol: mock_report
    )

    response = client.get(
        "/agents/research/TCS.NS",
        headers={"Authorization": f"Bearer {token}"}
    )

    assert response.status_code == 200
    assert response.json()["symbol"] == "TCS.NS"
    assert response.json()["research_score"] == 8
def test_full_research_invalid_symbol(monkeypatch):
    from app import main
    import yfinance as yf

    email = f"invalid_{uuid4().hex[:8]}@example.com"

    client.post(
        "/register",
        json={
            "full_name": "Research Student",
            "email": email,
            "password": "TestPass123"
        }
    )

    login_response = client.post(
        "/login",
        data={
            "username": email,
            "password": "TestPass123"
        }
    )

    token = login_response.json()["access_token"]

    class MockHistory:
        empty = True

    class MockTicker:
        def __init__(self, symbol):
            self.symbol = symbol

        def history(self, period):
            return MockHistory()

    monkeypatch.setattr(yf, "Ticker", MockTicker)

    response = client.get(
        "/agents/research/INVALID123",
        headers={"Authorization": f"Bearer {token}"}
    )

    assert response.status_code == 404
    assert "was not found" in response.json()["detail"]
def test_research_history(monkeypatch):
    from app import main
    import yfinance as yf

    email = f"history_{uuid4().hex[:8]}@example.com"

    client.post("/register", json={
        "full_name": "History Student",
        "email": email,
        "password": "TestPass123"
    })

    login_response = client.post(
        "/login",
        data={
            "username": email,
            "password": "TestPass123"
        }
    )

    token = login_response.json()["access_token"]

    class MockHistory:
        empty = False

    class MockTicker:
        def __init__(self, symbol):
            self.symbol = symbol

        def history(self, period):
            return MockHistory()

    monkeypatch.setattr(yf, "Ticker", MockTicker)

    mock_report = {
        "symbol": "TCS.NS",
        "overall_assessment": "Positive",
        "research_score": 8,
        "coverage": 100
    }

    monkeypatch.setattr(
        main,
        "run_full_research",
        lambda symbol: mock_report
    )

    headers = {"Authorization": f"Bearer {token}"}

    research_response = client.get(
        "/agents/research/TCS.NS",
        headers=headers
    )

    assert research_response.status_code == 200

    response = client.get(
        "/research-history",
        headers=headers
    )

    assert response.status_code == 200
    data = response.json()

    assert data["total_analyses"] == 1
    assert data["average_score"] == 8
    assert data["history"][0]["symbol"] == "TCS.NS"
    assert data["history"][0]["research_score"] == 8