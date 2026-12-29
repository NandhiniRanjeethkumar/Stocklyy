import { useCallback, useEffect, useState } from "react";
import { marketApi, preferencesApi, researchApi, watchlistApi } from "../api";
import type {
  DataRetrievalLogItem,
  ResearchTask,
  StockSearchResult,
  UserPreferences,
  WatchlistItem,
} from "../types";

/**
 * Manages persisted user workspace data: watchlist, background research tasks
 * (with automatic polling), data retrieval logs, and user preferences.
 */
export function useWorkspaceData(onDefaultPeriod?: (period: string) => void) {
  const [watchlist, setWatchlist] = useState<WatchlistItem[]>([]);
  const [tasks, setTasks] = useState<ResearchTask[]>([]);
  const [retrievals, setRetrievals] = useState<DataRetrievalLogItem[]>([]);
  const [preferences, setPreferences] = useState<UserPreferences | null>(null);
  const [watchlistUpdating, setWatchlistUpdating] = useState(false);

  const loadWatchlist = useCallback(async () => {
    try {
      setWatchlist(await watchlistApi.list());
    } catch {}
  }, []);

  const loadTasks = useCallback(async () => {
    try {
      setTasks(await researchApi.list());
    } catch {}
  }, []);

  const loadRetrievals = useCallback(async () => {
    try {
      setRetrievals(await marketApi.getRetrievals());
    } catch {}
  }, []);

  const loadPreferences = useCallback(async () => {
    try {
      const prefs = await preferencesApi.get();
      setPreferences(prefs);
      if (prefs.analysis_period && onDefaultPeriod) {
        onDefaultPeriod(prefs.analysis_period);
      }
    } catch {}
  }, [onDefaultPeriod]);

  useEffect(() => {
    loadWatchlist();
    loadTasks();
    loadRetrievals();
    loadPreferences();
  }, [loadWatchlist, loadTasks, loadRetrievals, loadPreferences]);

  const hasActiveTasks = tasks.some(
    (t) => t.status === "pending" || t.status === "processing"
  );

  useEffect(() => {
    if (!hasActiveTasks) return;
    const interval = setInterval(loadTasks, 2500);
    return () => clearInterval(interval);
  }, [hasActiveTasks, loadTasks]);

  const toggleWatchlistStock = useCallback(
    async (stock: StockSearchResult | null) => {
      if (!stock) return;
      const existing = watchlist.find(
        (item) =>
          item.ticker.toUpperCase() === stock.ticker.toUpperCase() &&
          item.market === stock.market
      );
      setWatchlistUpdating(true);
      try {
        if (existing) {
          await watchlistApi.remove(existing.id);
          setWatchlist((prev) => prev.filter((item) => item.id !== existing.id));
        } else {
          const added = await watchlistApi.add({
            ticker: stock.ticker,
            market: stock.market,
          });
          setWatchlist((prev) => [added, ...prev]);
        }
      } catch (err: any) {
        alert(err.message || "Failed to update watchlist.");
      } finally {
        setWatchlistUpdating(false);
      }
    },
    [watchlist]
  );

  const removeFromWatchlist = useCallback(async (id: number) => {
    try {
      await watchlistApi.remove(id);
      setWatchlist((prev) => prev.filter((item) => item.id !== id));
    } catch (err: any) {
      alert(err.message || "Failed to remove item.");
    }
  }, []);

  return {
    watchlist,
    tasks,
    retrievals,
    preferences,
    setPreferences,
    watchlistUpdating,
    loadTasks,
    loadRetrievals,
    toggleWatchlistStock,
    removeFromWatchlist,
  };
}
