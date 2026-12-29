import { useCallback, useEffect, useState } from "react";
import {
  customWatchlistsApi,
  marketApi,
  preferencesApi,
  researchApi,
  watchlistApi,
} from "../api";
import type {
  CustomWatchlist,
  DataRetrievalLogItem,
  Market,
  ResearchTask,
  StockSearchResult,
  UserPreferences,
  WatchlistItem,
} from "../types";

/**
 * Manages persisted user workspace data: watchlist, custom named watchlists,
 * background research tasks (with automatic polling), data retrieval logs, and preferences.
 */
export function useWorkspaceData(onDefaultPeriod?: (period: string) => void) {
  const [watchlist, setWatchlist] = useState<WatchlistItem[]>([]);
  const [customWatchlists, setCustomWatchlists] = useState<CustomWatchlist[]>([]);
  const [tasks, setTasks] = useState<ResearchTask[]>([]);
  const [retrievals, setRetrievals] = useState<DataRetrievalLogItem[]>([]);
  const [preferences, setPreferences] = useState<UserPreferences | null>(null);
  const [watchlistUpdating, setWatchlistUpdating] = useState(false);

  const loadWatchlist = useCallback(async () => {
    try {
      setWatchlist(await watchlistApi.list());
    } catch {}
  }, []);

  const loadCustomWatchlists = useCallback(async () => {
    try {
      setCustomWatchlists(await customWatchlistsApi.list());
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
    loadCustomWatchlists();
    loadTasks();
    loadRetrievals();
    loadPreferences();
  }, [loadWatchlist, loadCustomWatchlists, loadTasks, loadRetrievals, loadPreferences]);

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

  const createCustomWatchlist = useCallback(
    async (name: string, description?: string): Promise<CustomWatchlist> => {
      const created = await customWatchlistsApi.create({ name, description });
      setCustomWatchlists((prev) => [created, ...prev]);
      return created;
    },
    []
  );

  const renameCustomWatchlist = useCallback(
    async (id: number, name: string, description?: string): Promise<CustomWatchlist> => {
      const updated = await customWatchlistsApi.update(id, { name, description });
      setCustomWatchlists((prev) => prev.map((w) => (w.id === id ? updated : w)));
      return updated;
    },
    []
  );

  const deleteCustomWatchlist = useCallback(async (id: number) => {
    await customWatchlistsApi.remove(id);
    setCustomWatchlists((prev) => prev.filter((w) => w.id !== id));
  }, []);

  const addStockToCustomWatchlist = useCallback(
    async (watchlistId: number, stock: { ticker: string; market: Market }) => {
      const added = await customWatchlistsApi.addItem(watchlistId, stock);
      setCustomWatchlists((prev) =>
        prev.map((w) =>
          w.id === watchlistId ? { ...w, items: [added, ...w.items] } : w
        )
      );
      return added;
    },
    []
  );

  const removeStockFromCustomWatchlist = useCallback(
    async (watchlistId: number, itemId: number) => {
      await customWatchlistsApi.removeItem(watchlistId, itemId);
      setCustomWatchlists((prev) =>
        prev.map((w) =>
          w.id === watchlistId
            ? { ...w, items: w.items.filter((i) => i.id !== itemId) }
            : w
        )
      );
    },
    []
  );

  return {
    watchlist,
    customWatchlists,
    tasks,
    retrievals,
    preferences,
    setPreferences,
    watchlistUpdating,
    loadTasks,
    loadRetrievals,
    toggleWatchlistStock,
    removeFromWatchlist,
    createCustomWatchlist,
    renameCustomWatchlist,
    deleteCustomWatchlist,
    addStockToCustomWatchlist,
    removeStockFromCustomWatchlist,
  };
}
