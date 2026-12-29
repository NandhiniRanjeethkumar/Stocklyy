from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any, TypedDict

import joblib
from langgraph.graph import END, START, StateGraph
import numpy as np
import yfinance as yf


class SupervisorState(TypedDict, total=False):
    raw_ticker: str
    market: str
    requested_agents: list[str]
    request_understanding: dict[str, Any]
    plan: list[str]
    task_progress: dict[str, Any]
    agent_outputs: dict[str, dict[str, Any]]
    validation_report: dict[str, dict[str, Any]]
    output_table: list[dict[str, Any]]
    errors: dict[str, str]
    started_at: str
    retry_counts: dict[str, int]
    max_retries: int
    conflicts: list[dict[str, Any]]
    report_ready: bool
    features: dict[str, Any]
    supervisor_prediction: dict[str, Any] | None


REQUIRED_KEYS: dict[str, set[str]] = {
    "technical": {"ticker", "trend_signal", "latest_close", "chart_series"},
    "fundamental": {"ticker", "investment_takeaway", "profitability", "valuation_and_ratios"},
    "news": {"ticker", "overall_sentiment", "sentiment_breakdown", "articles"},
    "risk": {"ticker", "overall_risk_level", "risk_score", "alternative_scenarios"},
}


class SupervisorAgent:
    _GB_ARTIFACTS_DIR = Path(__file__).resolve().parents[1] / "notebooks" / "artifacts"
    _gb_bundle: tuple[Any, Any, list[str]] | None = None
    _gb_bundle_loaded: bool = False

    def __init__(
        self,
        technical_agent: Any = None,
        fundamental_agent: Any = None,
        news_agent: Any = None,
        risk_agent: Any = None,
    ) -> None:
        self.agents = {
            "technical": technical_agent,
            "fundamental": fundamental_agent,
            "news": news_agent,
            "risk": risk_agent,
        }
        self.graph = self._build_graph()

    def _build_graph(self):
        builder = StateGraph(SupervisorState)
        builder.add_node("understand_request", self._understand_request)
        builder.add_node("plan_steps", self._plan_steps)
        builder.add_node("assign_and_run_agents", self._assign_and_run_agents)
        builder.add_node("track_progress", self._track_progress)
        builder.add_node("validate_results", self._validate_results)

        builder.add_edge(START, "understand_request")
        builder.add_edge("understand_request", "plan_steps")
        builder.add_edge("plan_steps", "assign_and_run_agents")
        builder.add_edge("assign_and_run_agents", "track_progress")
        builder.add_edge("track_progress", "validate_results")
        builder.add_edge("validate_results", END)
        return builder.compile()

    @staticmethod
    def _understand_request(state: SupervisorState) -> SupervisorState:
        ticker = (state.get("raw_ticker") or "").strip().upper()
        market = (state.get("market") or "NSE").strip().upper()
        requested = state.get("requested_agents") or [
            "technical",
            "fundamental",
            "news",
            "risk",
        ]
        normalized = [a.strip().lower() for a in requested if a]

        return {
            "request_understanding": {
                "ticker": ticker,
                "market": market,
                "requested_agents": normalized,
                "is_valid_request": bool(ticker),
            },
            "started_at": datetime.now(timezone.utc).isoformat(),
            "task_progress": {name: "pending" for name in normalized},
            "agent_outputs": {},
            "errors": {},
        }

    @staticmethod
    def _plan_steps(state: SupervisorState) -> SupervisorState:
        req = state.get("request_understanding", {})
        agents = req.get("requested_agents", [])

        ordered = [a for a in ("technical", "fundamental", "news") if a in agents]
        if "risk" in agents:
            ordered.append("risk")

        plan = [f"run_{name}_agent" for name in ordered]
        plan.extend(["track_progress", "validate_results"])
        return {"plan": plan}

    def _assign_and_run_agents(self, state: SupervisorState) -> SupervisorState:
        req = state.get("request_understanding", {})
        ticker = req.get("ticker", "")
        market = req.get("market", "NSE")
        plan = state.get("plan", [])

        outputs = dict(state.get("agent_outputs", {}))
        progress = dict(state.get("task_progress", {}))
        errors = dict(state.get("errors", {}))

        for step in plan:
            if not step.startswith("run_") or not step.endswith("_agent"):
                continue
            name = step[4:-6]
            agent = self.agents.get(name)
            progress[name] = "running"

            if agent is None:
                progress[name] = "unavailable"
                errors[name] = f"{name}_agent not configured"
                continue

            try:
                if name == "risk":
                    result = agent.run(
                        raw_ticker=ticker,
                        market=market,
                        technical_data=outputs.get("technical"),
                        fundamental_data=outputs.get("fundamental"),
                        news_data=outputs.get("news"),
                    )
                else:
                    result = agent.run(raw_ticker=ticker, market=market)

                outputs[name] = result if isinstance(result, dict) else {"raw": result}
                progress[name] = "completed"
            except Exception as exc:
                progress[name] = "failed"
                errors[name] = str(exc)

        return {
            "agent_outputs": outputs,
            "task_progress": progress,
            "errors": errors,
        }

    @staticmethod
    def _track_progress(state: SupervisorState) -> SupervisorState:
        progress = {
            k: v for k, v in state.get("task_progress", {}).items() if not k.startswith("_")
        }
        outputs = state.get("agent_outputs", {})
        completed = [k for k, v in progress.items() if v == "completed"]
        failed = [k for k, v in progress.items() if v in ("failed", "unavailable")]

        tracked = {
            name: {
                "status": status,
                "has_output": isinstance(outputs.get(name), dict) and bool(outputs.get(name)),
            }
            for name, status in progress.items()
        }
        return {
            "task_progress": {
                **progress,
                "_summary": f"{len(completed)}/{len(tracked)} completed, {len(failed)} failed/unavailable",
            },
            "request_understanding": {
                **state.get("request_understanding", {}),
                "tracked_tasks": tracked,
            },
        }

    @staticmethod
    def _validate_results(state: SupervisorState) -> SupervisorState:
        outputs = state.get("agent_outputs", {})
        progress = state.get("task_progress", {})
        report: dict[str, dict[str, Any]] = {}

        for name, status in progress.items():
            if name.startswith("_"):
                continue
            payload = outputs.get(name)
            required = REQUIRED_KEYS.get(name, set())

            if not isinstance(payload, dict) or not payload:
                report[name] = {
                    "valid": False,
                    "status": status,
                    "missing_keys": sorted(required),
                    "reason": "Missing or non-dict structured output",
                }
                continue

            missing = sorted(k for k in required if k not in payload or payload[k] is None)
            report[name] = {
                "valid": len(missing) == 0,
                "status": status,
                "missing_keys": missing,
                "reason": "OK" if not missing else f"Missing keys: {', '.join(missing)}",
            }

        table = SupervisorAgent._build_output_table(outputs, progress, report)
        conflicts = SupervisorAgent._detect_conflicts(outputs)
        supervisor_prediction = SupervisorAgent._predict_supervisor_gb(state, outputs)
        if supervisor_prediction:
            tech_signal = str(
                (outputs.get("technical") or {}).get("trend_signal") or ""
            ).lower()
            pred_label = supervisor_prediction["prediction"].lower()
            if ("bull" in pred_label or "up" in pred_label) and (
                "bear" in tech_signal or "down" in tech_signal
            ):
                conflicts.append(
                    {
                        "agents": ["supervisor_gb", "technical"],
                        "severity": "medium",
                        "summary": (
                            f"Supervisor GB prediction ({supervisor_prediction['prediction']}) "
                            f"conflicts with technical trend ({tech_signal})."
                        ),
                    }
                )
        report_ready = SupervisorAgent._compute_report_ready(progress)

        return {
            "validation_report": report,
            "output_table": table,
            "conflicts": conflicts,
            "supervisor_prediction": supervisor_prediction,
            "report_ready": report_ready,
            "retry_counts": state.get("retry_counts") or {},
            "errors": state.get("errors") or {},
        }

    @staticmethod
    def _detect_conflicts(outputs: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
        conflicts: list[dict[str, Any]] = []
        tech = outputs.get("technical") if isinstance(outputs.get("technical"), dict) else {}
        fund = outputs.get("fundamental") if isinstance(outputs.get("fundamental"), dict) else {}
        news = outputs.get("news") if isinstance(outputs.get("news"), dict) else {}
        risk = outputs.get("risk") if isinstance(outputs.get("risk"), dict) else {}

        tech_signal = str(tech.get("trend_signal") or "").lower()
        risk_level = str(risk.get("overall_risk_level") or "").lower()
        risk_score = risk.get("risk_score")
        sentiment = str(news.get("overall_sentiment") or "").lower()
        takeaway = str(fund.get("investment_takeaway") or "").lower()

        if ("up" in tech_signal or "bull" in tech_signal) and (
            "high" in risk_level or (isinstance(risk_score, (int, float)) and risk_score >= 65)
        ):
            conflicts.append(
                {
                    "agents": ["technical", "risk"],
                    "severity": "medium",
                    "summary": "Upward technical trend paired with elevated risk exposure.",
                }
            )

        if ("positive" in sentiment or "bull" in sentiment) and any(
            word in takeaway for word in ("decline", "weak", "deteriorat", "caution")
        ):
            conflicts.append(
                {
                    "agents": ["news", "fundamental"],
                    "severity": "low",
                    "summary": "Positive news sentiment diverges from cautionary fundamental takeaway.",
                }
            )

        return conflicts

    @staticmethod
    def _build_output_table(
        outputs: dict[str, dict[str, Any]],
        progress: dict[str, Any],
        validation: dict[str, dict[str, Any]],
    ) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        for agent in ("technical", "fundamental", "news", "risk"):
            if agent not in progress:
                continue
            payload = outputs.get(agent) if isinstance(outputs.get(agent), dict) else {}
            val = validation.get(agent, {})

            if agent == "technical":
                metric = payload.get("trend_signal") or "N/A"
                extra = (
                    f"Close: {payload.get('latest_close')}"
                    if payload.get("latest_close") is not None
                    else "—"
                )
            elif agent == "fundamental":
                metric = payload.get("as_of_date") or "N/A"
                takeaway = str(payload.get("investment_takeaway") or "")
                extra = (takeaway[:70] + "…") if len(takeaway) > 70 else (takeaway or "—")
            elif agent == "news":
                metric = payload.get("overall_sentiment") or "N/A"
                total_art = (payload.get("sentiment_breakdown") or {}).get("total_articles")
                extra = f"Articles: {total_art}" if total_art is not None else "—"
            else:
                metric = payload.get("overall_risk_level") or "N/A"
                score = payload.get("risk_score")
                extra = f"Score: {score}/100" if score is not None else "—"

            news_sources = payload.get("sources")
            if isinstance(news_sources, list) and news_sources:
                derived_source = ", ".join(str(s) for s in news_sources[:3])
            elif isinstance(payload.get("articles"), list) and payload["articles"]:
                publishers = [
                    a.get("source") or a.get("publisher")
                    for a in payload["articles"]
                    if isinstance(a, dict) and (a.get("source") or a.get("publisher"))
                ]
                unique_pubs = list(dict.fromkeys(str(p) for p in publishers))
                derived_source = ", ".join(unique_pubs[:3]) if unique_pubs else None
            else:
                derived_source = None

            source = (
                payload.get("source")
                or payload.get("data_source")
                or payload.get("provider")
                or payload.get("feed")
                or derived_source
                or ("Live News Feed" if agent == "news" else "—")
            )

            rows.append(
                {
                    "agent": agent,
                    "status": progress.get(agent, "pending"),
                    "valid": bool(val.get("valid", False)),
                    "missing_keys": ", ".join(val.get("missing_keys") or []) or "None",
                    "primary_signal": metric,
                    "details": extra,
                    "source": source,
                }
            )
        return rows

    def run(
        self,
        raw_ticker: str,
        market: str | None = "NSE",
        requested_agents: list[str] | None = None,
    ) -> dict[str, Any]:
        agents = requested_agents or ["technical", "fundamental", "news", "risk"]
        state = dict(
            self.graph.invoke(
                {
                    "raw_ticker": raw_ticker,
                    "market": market or "NSE",
                    "requested_agents": agents,
                }
            )
        )
        progress = state.get("task_progress") or {}
        validation = state.get("validation_report") or {}
        outputs = state.get("agent_outputs") or {}

        requested_statuses = [progress.get(a) for a in agents if a in progress]
        ready_from_progress = bool(requested_statuses) and all(
            s == "completed" for s in requested_statuses
        )
        state["report_ready"] = bool(
            state.get("report_ready")
            if "report_ready" in state
            else validation.get("report_ready", ready_from_progress)
        )

        gb_pred = state.get("supervisor_prediction")
        if gb_pred is None and isinstance(validation, dict):
            gb_pred = validation.get("supervisor_prediction")
        if gb_pred is None:
            gb_pred = self._predict_supervisor_gb(state, outputs)
        state["supervisor_prediction"] = gb_pred
        return state

    @staticmethod
    def _run_agent_with_retry(
        state: SupervisorState,
        agent: str,
        runner_fn,
    ) -> dict[str, Any]:
        max_retries = int(state.get("max_retries", 1))
        retry_counts = dict(state.get("retry_counts") or {})
        agent_outputs = dict(state.get("agent_outputs") or {})
        task_progress = dict(state.get("task_progress") or {})
        errors = dict(state.get("errors") or {})

        attempts = int(retry_counts.get(agent, 0))
        last_error = ""

        while attempts <= max_retries:
            attempts += 1
            retry_counts[agent] = attempts - 1
            try:
                payload = runner_fn()
                if isinstance(payload, dict) and payload:
                    agent_outputs[agent] = payload
                    task_progress[agent] = "completed"
                    errors.pop(agent, None)
                    return {
                        "retry_counts": retry_counts,
                        "agent_outputs": agent_outputs,
                        "task_progress": task_progress,
                        "errors": errors,
                    }
                last_error = "Empty or non-dict agent output"
            except Exception as exc:
                last_error = str(exc)

        retry_counts[agent] = max_retries
        errors[agent] = last_error or "Agent failed after retries"
        task_progress[agent] = "unavailable"
        agent_outputs.setdefault(agent, {})

        return {
            "retry_counts": retry_counts,
            "agent_outputs": agent_outputs,
            "task_progress": task_progress,
            "errors": errors,
        }

    @staticmethod
    def _compute_report_ready(progress: dict[str, Any]) -> bool:
        statuses = [
            v
            for k, v in progress.items()
            if not str(k).startswith("_") and k in ("technical", "fundamental", "news", "risk")
        ]
        return bool(statuses) and all(s == "completed" for s in statuses)

    def _invoke_with_retry(self, state: SupervisorState, agent: str, fn):
        max_retries = int(state.get("max_retries", 1))
        retries = dict(state.get("retry_counts") or {})
        errors = dict(state.get("errors") or {})
        progress = dict(state.get("task_progress") or {})
        outputs = dict(state.get("agent_outputs") or {})

        for attempt in range(max_retries + 1):
            retries[agent] = attempt
            try:
                data = fn()
                if isinstance(data, dict) and data:
                    outputs[agent] = data
                    progress[agent] = "completed"
                    errors.pop(agent, None)
                    return outputs, progress, retries, errors
                last_err = "Empty response from agent"
            except Exception as exc:
                last_err = str(exc)

        outputs[agent] = {}
        progress[agent] = "unavailable"
        errors[agent] = last_err
        return outputs, progress, retries, errors

    @staticmethod
    def _flatten_numeric_features(
        obj: Any,
        prefix: str = "",
        out: dict[str, float] | None = None,
    ) -> dict[str, float]:
        if out is None:
            out = {}
        if not isinstance(obj, dict):
            return out

        for k, v in obj.items():
            key_str = str(k).strip()
            norm_key = (
                key_str.lower()
                .replace("%", "pct_")
                .replace("-", "_")
                .replace(" ", "_")
            )
            full_norm = f"{prefix}_{norm_key}" if prefix else norm_key

            if isinstance(v, (int, float)) and not isinstance(v, bool):
                val = float(v)
                if not np.isnan(val) and not np.isinf(val):
                    out.setdefault(key_str, val)
                    out.setdefault(norm_key, val)
                    out.setdefault(full_norm, val)
            elif isinstance(v, dict):
                SupervisorAgent._flatten_numeric_features(v, full_norm, out)
        return out

    @classmethod
    def _get_gb_bundle(cls) -> tuple[Any, Any, list[str]] | None:
        if cls._gb_bundle_loaded:
            return cls._gb_bundle

        model_path = cls._GB_ARTIFACTS_DIR / "nse_gb_clf_model.joblib"
        scaler_path = cls._GB_ARTIFACTS_DIR / "nse_clf_scaler.joblib"
        fallback_scaler_path = cls._GB_ARTIFACTS_DIR / "nse_scaler.joblib"
        cols_path = cls._GB_ARTIFACTS_DIR / "nse_feature_cols.json"
        feat_path = cls._GB_ARTIFACTS_DIR / "nse_clf_features.joblib"

        if not model_path.exists():
            cls._gb_bundle_loaded = True
            return None

        try:
            model = joblib.load(model_path)
            if scaler_path.exists():
                scaler = joblib.load(scaler_path)
            elif fallback_scaler_path.exists():
                scaler = joblib.load(fallback_scaler_path)
            else:
                scaler = None

            if cols_path.exists():
                cols = json.loads(cols_path.read_text(encoding="utf-8"))
            elif feat_path.exists():
                loaded_feat = joblib.load(feat_path)
                cols = list(loaded_feat) if isinstance(loaded_feat, (list, tuple)) else []
            else:
                cols = []

            if not isinstance(cols, list) or not cols:
                cls._gb_bundle_loaded = True
                return None

            cls._gb_bundle = (model, scaler, [str(c) for c in cols])
            cls._gb_bundle_loaded = True
            return cls._gb_bundle
        except Exception:
            cls._gb_bundle_loaded = True
            return None

    @staticmethod
    def _load_latest_ohlcv_features(ticker: str, market: str | None = "NSE") -> dict[str, float]:
        """Pull raw OHLCV bar fields from the latest row via Yahoo Finance."""
        ticker_u = ticker.strip().upper()
        mkt = (market or "NSE").strip().upper()
        if not ticker_u.endswith((".NS", ".BO")):
            if "NSE" in mkt:
                yf_sym = f"{ticker_u}.NS"
            elif "BSE" in mkt:
                yf_sym = f"{ticker_u}.BO"
            else:
                yf_sym = ticker_u
        else:
            yf_sym = ticker_u

        try:
            hist = yf.Ticker(yf_sym).history(period="5d", interval="1d")
            if hist is None or hist.empty:
                return {}
            latest = hist.reset_index().iloc[-1].to_dict()
        except Exception:
            return {}

        ohlcv_pool: dict[str, float] = {}
        for k, v in latest.items():
            key_str = str(k).strip()
            norm_k = (
                key_str.lower()
                .replace("%", "pct_")
                .replace(" ", "_")
                .replace("-", "_")
            )
            try:
                num = float(v)
            except (TypeError, ValueError):
                continue
            if not np.isnan(num) and not np.isinf(num):
                ohlcv_pool[key_str] = num
                ohlcv_pool[norm_k] = num

        high_val = ohlcv_pool.get("high")
        low_val = ohlcv_pool.get("low")
        if high_val is not None and low_val is not None:
            ohlcv_pool.setdefault("intraday_range", high_val - low_val)

        return ohlcv_pool

    @staticmethod
    def _predict_supervisor_gb(
        state: SupervisorState,
        outputs: dict[str, Any],
    ) -> dict[str, Any] | None:
        model, scaler, cols = SupervisorAgent._get_gb_bundle()
        if model is None or not cols:
            return None

        pool = SupervisorAgent._flatten_numeric_features(outputs)

        req = state.get("request_understanding") or {}
        ticker = str(
            req.get("ticker")
            or state.get("raw_ticker")
            or "TCS"
        ).strip().upper()
        market = str(req.get("market") or state.get("market") or "NSE").strip().upper()

        raw_ohlcv = SupervisorAgent._load_latest_ohlcv_features(ticker, market)
        for k, v in raw_ohlcv.items():
            pool.setdefault(k, v)

        row: list[float] = []
        matched = 0
        missing_cols: list[str] = []

        for col in cols:
            norm_col = (
                str(col)
                .strip()
                .lower()
                .replace("%", "pct_")
                .replace(" ", "_")
                .replace("-", "_")
            )
            val = pool.get(col)
            if val is None:
                val = pool.get(norm_col)

            if isinstance(val, (int, float)) and not np.isnan(float(val)):
                matched += 1
                row.append(float(val))
            else:
                missing_cols.append(col)
                row.append(0.0)

        if matched == 0:
            return None

        try:
            x = np.array([row], dtype=float)
            if scaler is not None and getattr(scaler, "n_features_in_", len(cols)) == x.shape[1]:
                x = scaler.transform(x)

            pred = model.predict(x)[0]
            confidence = (
                float(np.max(model.predict_proba(x)[0]))
                if hasattr(model, "predict_proba")
                else None
            )
            return {
                "model": "nse_gb_clf_model",
                "prediction": str(pred),
                "confidence": confidence,
                "features_matched": matched,
                "features_total": len(cols),
                "missing_features_imputed": missing_cols[:15],
            }
        except Exception:
            return None