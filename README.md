# Multi-Agent Stock Research Analyst

A web app that researches a stock using several AI agents and combines their findings into one report. For learning and research only. Not financial advice.

Live website: https://stock-research-frontend-r96w.onrender.com

## Features (Modules 1 to 10)

1. User sign up, sign in (including Google), watchlist, preferences and research history
2. Stock search, company profile, price data and financial statements (Yahoo Finance)
3. Fundamental Analysis Agent: revenue, profit, debt, ratios, historical and peer comparison
4. Technical Analysis Agent: SMA, EMA, RSI, MACD, volatility and charts
5. News and Sentiment Agent: headlines, sentiment and NSE announcements
6. Risk Analysis Agent: volatility, drawdown, conflicting findings and scenarios
7. Supervisor Agent (LangGraph): runs the agents and combines their results
8. Structured research report
9. Saved reports, PDF download and AI-generated summary (Gemini)
10. Testing and deployment (Render)

## Technology

- Frontend: React (Vite)
- Backend: FastAPI (Python)
- Database: PostgreSQL
- Agents: LangGraph

## Run the backend

    cd backend
    py -3.13 -m venv .venv
    .venv\Scripts\activate
    pip install -r requirements.txt
    copy .env.example .env      (then edit .env and add GEMINI_API_KEY)
    uvicorn server:app --reload

## Run the frontend

    cd frontend
    npm install
    npm run dev

Then open http://localhost:5173

## Testing

See TESTING.md for test results.

## Limitations

- Data comes from free sources, so some values may show as "Not available".
- Results are for study and are not investment advice.
  
