import time
import yfinance as yf


def search_stocks(query: str, max_attempts: int = 2):
    """
    Search for companies by company name or ticker.
    Supports NSE, BSE, NASDAQ, and NYSE listings using yfinance.
    """
    cleaned_query = (query or "").strip()
    if len(cleaned_query) < 2:
        return {
            "success": True,
            "total_results": 0,
            "results": [],
        }

    last_exc = None
    for attempt in range(1, max(1, max_attempts) + 1):
        try:
            search = yf.Search(cleaned_query, max_results=15)
            quotes = getattr(search, "quotes", None) or []

            results = []
            seen = set()

            for stock in quotes:
                if not isinstance(stock, dict):
                    continue
                symbol = (stock.get("symbol") or "").strip().upper()
                if not symbol:
                    continue

                # Filter search results to equities where typeDisp / quoteType is available
                type_disp = (stock.get("typeDisp") or "").strip().lower()
                quote_type = (stock.get("quoteType") or "").strip().upper()
                if type_disp and type_disp not in ("equity", "common stock"):
                    continue
                if not type_disp and quote_type and quote_type != "EQUITY":
                    continue

                exch_disp = (stock.get("exchDisp") or "").strip().upper()
                exch_code = (stock.get("exchange") or "").strip().upper()

                # Market identification rules:
                # 1. NSE: symbol ends with .NS, exchDisp is NSE, or exchange code is NSI/NSE
                if symbol.endswith(".NS") or exch_disp == "NSE" or exch_code in ("NSI", "NSE"):
                    market = "NSE"
                    ticker = symbol if symbol.endswith(".NS") else f"{symbol}.NS"

                # 2. BSE: symbol ends with .BO, exchDisp is BSE or Bombay, or exchange code is BSE/BOM
                elif (
                    symbol.endswith(".BO")
                    or exch_disp in ("BSE", "BOMBAY")
                    or exch_code in ("BSE", "BOM")
                ):
                    market = "BSE"
                    ticker = symbol if symbol.endswith(".BO") else f"{symbol}.BO"

                # 3. NASDAQ: exchDisp is NASDAQ, or exchange code is one of NMS, NGM, NGS, NCM, NAS
                elif exch_disp == "NASDAQ" or exch_code in ("NMS", "NGM", "NGS", "NCM", "NAS"):
                    market = "NASDAQ"
                    ticker = symbol.split(".")[0]

                # 4. NYSE: exchDisp is NYSE, or exchange code is one of NYQ, NYS, ASE
                elif exch_disp == "NYSE" or exch_code in ("NYQ", "NYS", "ASE"):
                    market = "NYSE"
                    ticker = symbol.split(".")[0]

                else:
                    continue

                # Deduplicate by (ticker, market)
                key = (ticker, market)
                if key in seen:
                    continue
                seen.add(key)

                results.append({
                    "company_name": (
                        stock.get("longname")
                        or stock.get("shortname")
                        or ticker
                    ),
                    "ticker": ticker,
                    "market": market,
                    "exchange": stock.get("exchDisp") or exch_disp or market,
                    "sector": stock.get("sector") or stock.get("industry") or ""
                })

            return {
                "success": True,
                "total_results": len(results),
                "results": results
            }

        except Exception as exc:
            last_exc = exc
            if attempt < max(1, max_attempts):
                time.sleep(0.25)

    return {
        "success": False,
        "message": f"Stock search failed: {str(last_exc)}",
        "results": []
    }
