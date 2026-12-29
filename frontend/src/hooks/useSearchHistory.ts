import { useCallback, useState } from "react";
import type { SearchHistoryEntry, StockSearchResult } from "../types";

const SEARCH_HISTORY_KEY = "stock_analyst_search_history_v1";

/**
 * Manages persisted recently-searched companies cleanly in browser storage.
 */
export function useSearchHistory() {
  const [searchHistory, setSearchHistory] = useState<SearchHistoryEntry[]>(() => {
    try {
      const saved = localStorage.getItem(SEARCH_HISTORY_KEY);
      if (saved) {
        const parsed = JSON.parse(saved);
        if (Array.isArray(parsed)) return parsed;
      }
    } catch {}
    return [];
  });

  const recordSearch = useCallback((stock: StockSearchResult) => {
    const entry: SearchHistoryEntry = {
      ...stock,
      searched_at: new Date().toISOString(),
    };
    setSearchHistory((prev) => {
      const filtered = prev.filter(
        (s) => !(s.ticker.toUpperCase() === stock.ticker.toUpperCase() && s.market === stock.market)
      );
      const updated = [entry, ...filtered].slice(0, 30);
      try {
        localStorage.setItem(SEARCH_HISTORY_KEY, JSON.stringify(updated));
      } catch {}
      return updated;
    });
  }, []);

  const removeHistoryItem = useCallback((market: string, ticker: string) => {
    setSearchHistory((prev) => {
      const updated = prev.filter(
        (s) => !(s.ticker.toUpperCase() === ticker.toUpperCase() && s.market === market)
      );
      try {
        localStorage.setItem(SEARCH_HISTORY_KEY, JSON.stringify(updated));
      } catch {}
      return updated;
    });
  }, []);

  const clearSearchHistory = useCallback(() => {
    setSearchHistory([]);
    try {
      localStorage.removeItem(SEARCH_HISTORY_KEY);
    } catch {}
  }, []);

  return {
    searchHistory,
    recordSearch,
    removeHistoryItem,
    clearSearchHistory,
  };
}
