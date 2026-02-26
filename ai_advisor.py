import hashlib
import json
import re
from datetime import date, datetime
from urllib import error, request
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import streamlit as st
import yfinance as yf


@st.cache_data(ttl=900)
def fetch_ticker_news_cached(ticker: str, limit: int = 8) -> list[dict]:
    t = str(ticker).upper().strip()
    if not t:
        return []
    try:
        news = yf.Ticker(t).news
    except Exception:
        news = []
    if not news:
        return []

    rows = []
    for n in news[: max(limit, 1) * 3]:
        ts = n.get("providerPublishTime")
        published = pd.NaT
        if pd.notna(ts):
            try:
                published = pd.to_datetime(int(ts), unit="s", utc=True)
            except Exception:
                published = pd.NaT

        rows.append(
            {
                "ticker": t,
                "title": str(n.get("title") or "").strip(),
                "publisher": str(n.get("publisher") or "").strip(),
                "summary": str(n.get("summary") or "").strip(),
                "url": str(n.get("link") or n.get("url") or "").strip(),
                "published_at": published,
            }
        )

    out = pd.DataFrame(rows)
    if out.empty:
        return []
    out = out.drop_duplicates(subset=["title", "url"]).sort_values("published_at", ascending=False).head(limit)
    for c in ["title", "publisher", "summary", "url"]:
        out[c] = out[c].fillna("").astype(str)
    out["summary"] = out["summary"].str.slice(0, 240)
    return out.to_dict(orient="records")


class AIAdvisorEngine:
    def __init__(
        self,
        api_key: str,
        model: str,
        portfolio_snapshot_fn,
        compute_nav_series_fn,
        fetch_price_history_fn,
    ):
        self.api_key = str(api_key or "").strip()
        self.model = str(model or "gpt-5").strip() or "gpt-5"
        self.portfolio_snapshot_fn = portfolio_snapshot_fn
        self.compute_nav_series_fn = compute_nav_series_fn
        self.fetch_price_history_fn = fetch_price_history_fn

    @staticmethod
    def to_int_default(x, default: int) -> int:
        v = pd.to_numeric(x, errors="coerce")
        if pd.isna(v):
            return int(default)
        return int(v)

    @staticmethod
    def loads_list(x) -> list:
        if x is None or (isinstance(x, float) and np.isnan(x)):
            return []
        try:
            v = json.loads(str(x))
            return v if isinstance(v, list) else []
        except Exception:
            return []

    @staticmethod
    def dumps_safe(x) -> str:
        try:
            return json.dumps(x, ensure_ascii=True)
        except Exception:
            return "[]"

    @staticmethod
    def extract_first_json_object(text: str) -> dict | None:
        if not text:
            return None
        s = str(text).strip()
        try:
            parsed = json.loads(s)
            return parsed if isinstance(parsed, dict) else None
        except Exception:
            pass
        m = re.search(r"\{[\s\S]*\}", s)
        if not m:
            return None
        try:
            parsed = json.loads(m.group(0))
            return parsed if isinstance(parsed, dict) else None
        except Exception:
            return None

    @staticmethod
    def normalize_ai_decision(raw: dict | None) -> dict:
        default = {
            "action": "HOLD",
            "confidence": 0.5,
            "thesis_alignment": "neutral",
            "summary": "Insufficient evidence to change position right now.",
            "decision_rationale": "",
            "reasons": [],
            "key_risks": [],
            "watch_items": [],
            "evidence": [],
        }
        if not isinstance(raw, dict):
            return default

        out = default.copy()
        action = str(raw.get("action", "HOLD")).upper().strip()
        if action not in ["SELL", "REDUCE", "HOLD", "ADD"]:
            action = "HOLD"
        out["action"] = action

        conf = pd.to_numeric(raw.get("confidence", 0.5), errors="coerce")
        out["confidence"] = float(np.clip(conf if pd.notna(conf) else 0.5, 0.0, 1.0))

        align = str(raw.get("thesis_alignment", "neutral")).lower().strip()
        if align not in ["supports", "neutral", "contradicts"]:
            align = "neutral"
        out["thesis_alignment"] = align

        out["summary"] = str(raw.get("summary", default["summary"])).strip() or default["summary"]
        out["decision_rationale"] = str(raw.get("decision_rationale", "")).strip()
        out["reasons"] = raw.get("reasons", []) if isinstance(raw.get("reasons", []), list) else []
        out["key_risks"] = raw.get("key_risks", []) if isinstance(raw.get("key_risks", []), list) else []
        out["watch_items"] = raw.get("watch_items", []) if isinstance(raw.get("watch_items", []), list) else []
        out["evidence"] = raw.get("evidence", []) if isinstance(raw.get("evidence", []), list) else []
        return out

    @staticmethod
    def fetch_ticker_news(ticker: str, limit: int = 8) -> list[dict]:
        return fetch_ticker_news_cached(ticker, limit=limit)

    def build_market_context(
        self,
        pname: str,
        meta: dict,
        snap: dict,
        txns_all: pd.DataFrame,
        baseline_all: pd.DataFrame,
    ) -> dict:
        end = pd.to_datetime(date.today()).normalize()
        nav = self.compute_nav_series_fn(
            pname=pname,
            meta=meta,
            txns_all=txns_all,
            baseline_all=baseline_all,
            end_date=end,
            chart_freq="D",
        ).dropna()

        nav_ret_5d = np.nan
        nav_ret_20d = np.nan
        if len(nav) >= 2:
            if len(nav) > 5:
                nav_ret_5d = float(nav.iloc[-1] / nav.iloc[-6] - 1.0)
            if len(nav) > 20:
                nav_ret_20d = float(nav.iloc[-1] / nav.iloc[-21] - 1.0)

        holdings = []
        tickers = []
        if snap["holdings"] is not None and not snap["holdings"].empty:
            h = snap["holdings"].copy()
            h["abs_mv"] = h["market_value"].abs()
            h = h.sort_values("abs_mv", ascending=False).head(8)
            for _, r in h.iterrows():
                t = str(r["ticker"]).upper().strip()
                tickers.append(t)
                holdings.append(
                    {
                        "ticker": t,
                        "position": str(r.get("position", "")),
                        "shares": float(r.get("shares", 0.0)),
                        "market_value": float(r.get("market_value", 0.0)),
                        "unrealized_pnl": float(r.get("unrealized_pnl", 0.0)),
                    }
                )
        tickers = [t for t in sorted(set(tickers)) if t]

        ticker_prices = []
        if tickers:
            px = self.fetch_price_history_fn(tickers, end - pd.Timedelta(days=45), end)
            if not px.empty:
                for t in tickers:
                    if t not in px.columns:
                        continue
                    s = px[t].dropna()
                    if s.empty:
                        continue
                    row = {
                        "ticker": t,
                        "last_price": float(s.iloc[-1]),
                        "ret_1d": np.nan,
                        "ret_5d": np.nan,
                        "ret_20d": np.nan,
                    }
                    if len(s) > 1:
                        row["ret_1d"] = float(s.iloc[-1] / s.iloc[-2] - 1.0)
                    if len(s) > 5:
                        row["ret_5d"] = float(s.iloc[-1] / s.iloc[-6] - 1.0)
                    if len(s) > 20:
                        row["ret_20d"] = float(s.iloc[-1] / s.iloc[-21] - 1.0)
                    ticker_prices.append(row)

        news_rows = []
        for t in tickers[:4]:
            news_rows.extend(self.fetch_ticker_news(t, limit=3))

        news = []
        if news_rows:
            news_df = pd.DataFrame(news_rows)
            news_df = (
                news_df.drop_duplicates(subset=["title", "url"]).sort_values("published_at", ascending=False).head(12)
            )
            for c in ["ticker", "title", "publisher", "summary", "url"]:
                news_df[c] = news_df[c].fillna("").astype(str)
            if "published_at" in news_df.columns:
                news_df["published_at"] = pd.to_datetime(news_df["published_at"], errors="coerce")
                news_df["published_at"] = news_df["published_at"].dt.strftime("%Y-%m-%d %H:%M:%S%z")
            news = news_df.to_dict(orient="records")

        return {
            "portfolio": pname,
            "as_of_date": str(pd.to_datetime(meta["as_of_date"]).date()),
            "starting_cash": float(meta["starting_cash"]),
            "cash_now": float(snap["cash"]),
            "nav_now": float(snap["nav"]),
            "market_value_signed": float(snap["market_value"]),
            "realized_pnl": float(snap["realized_pnl"]),
            "unrealized_pnl": float(snap["unrealized_pnl"]),
            "nav_return_5d": nav_ret_5d,
            "nav_return_20d": nav_ret_20d,
            "top_holdings": holdings,
            "ticker_price_context": ticker_prices,
            "latest_news": news,
        }

    @staticmethod
    def _openai_http_post(url: str, payload: dict, api_key: str) -> dict:
        req = request.Request(
            url=url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            method="POST",
        )
        with request.urlopen(req, timeout=60) as resp:
            body = resp.read().decode("utf-8")
        return json.loads(body)

    @staticmethod
    def _http_error_detail(e: error.HTTPError) -> str:
        try:
            body = e.read().decode("utf-8", errors="ignore")
        except Exception:
            body = ""
        if body:
            return body[:500]
        return str(e)

    @staticmethod
    def _extract_response_text(data: dict) -> str:
        if not isinstance(data, dict):
            return ""
        if isinstance(data.get("output_text"), str):
            return data["output_text"]
        chunks = []
        for item in data.get("output", []):
            for content in item.get("content", []):
                if content.get("type") in ["output_text", "text"] and content.get("text"):
                    chunks.append(str(content.get("text")))
        if chunks:
            return "\n".join(chunks).strip()
        choices = data.get("choices", [])
        if choices:
            msg = choices[0].get("message", {})
            c = msg.get("content")
            if isinstance(c, str):
                return c
            if isinstance(c, list):
                txt = []
                for part in c:
                    if isinstance(part, dict) and part.get("text"):
                        txt.append(str(part["text"]))
                return "\n".join(txt).strip()
        return ""

    def call_portfolio_decision(self, thesis_text: str, context: dict, risk_level: str, horizon_days: int) -> tuple[dict, str]:
        if not self.api_key:
            return {}, "Missing OPENAI_API_KEY in Streamlit secrets."

        system_prompt = (
            "You are a market monitoring analyst for a portfolio dashboard. "
            "Evaluate if new market/news information supports or contradicts the user thesis. "
            "Be highly detailed, precise, and explicit about causal links from evidence to decision. "
            "Return ONLY strict JSON with this shape: "
            '{"action":"SELL|REDUCE|HOLD|ADD","confidence":0.0,"thesis_alignment":"supports|neutral|contradicts",'
            '"summary":"...",'
            '"decision_rationale":"...",'
            '"reasons":["..."],'
            '"key_risks":["..."],'
            '"watch_items":["..."],'
            '"evidence":[{"type":"news|price|thesis","ticker":"...","detail":"...","url":"..."}]} '
            "Requirements: summary must be at least 120 words and explicitly reference thesis assumptions. "
            "Provide at least 5 reasons. Every reason must name the thesis assumption it affects and why. "
            "Evidence items should include direct URLs when possible."
        )

        user_payload = {
            "risk_level": risk_level,
            "horizon_days": int(horizon_days),
            "thesis": thesis_text,
            "context": context,
        }

        responses_payload = {
            "model": self.model,
            "input": [
                {"role": "system", "content": [{"type": "input_text", "text": system_prompt}]},
                {"role": "user", "content": [{"type": "input_text", "text": json.dumps(user_payload, ensure_ascii=True)}]},
            ],
        }

        try:
            data = self._openai_http_post("https://api.openai.com/v1/responses", responses_payload, self.api_key)
            text = self._extract_response_text(data)
            parsed = self.extract_first_json_object(text)
            if parsed is None:
                return {}, "Could not parse GPT response JSON."
            return parsed, ""
        except error.HTTPError as e:
            return {}, f"OpenAI responses endpoint error: {e.code} | {self._http_error_detail(e)}"
        except Exception as e:
            return {}, f"OpenAI responses endpoint error: {e}"

    @staticmethod
    def _upsert_state_row(state_df: pd.DataFrame, row: dict) -> pd.DataFrame:
        out = state_df.copy()
        p = str(row["portfolio"]).strip()
        if p in set(out["portfolio"].astype(str).str.strip().tolist()):
            for k, v in row.items():
                out.loc[out["portfolio"].astype(str).str.strip() == p, k] = v
        else:
            out = pd.concat([out, pd.DataFrame([row])], ignore_index=True)
        return out

    def _create_alert_row(self, portfolio: str, trigger_type: str, decision: dict, now_utc: pd.Timestamp) -> dict:
        decision_blob = {
            "action": decision.get("action", "HOLD"),
            "summary": decision.get("summary", ""),
            "reasons": decision.get("reasons", []),
        }
        alert_id = hashlib.sha256(
            f"{portfolio}|{now_utc.isoformat()}|{json.dumps(decision_blob, sort_keys=True)}".encode("utf-8")
        ).hexdigest()[:20]

        return {
            "alert_id": alert_id,
            "portfolio": portfolio,
            "created_at": now_utc,
            "trigger_type": trigger_type,
            "action": str(decision.get("action", "HOLD")),
            "confidence": float(decision.get("confidence", 0.5)),
            "thesis_alignment": str(decision.get("thesis_alignment", "neutral")),
            "summary": str(decision.get("summary", "")),
            "reasons": self.dumps_safe(decision.get("reasons", [])),
            "risks": self.dumps_safe(decision.get("key_risks", [])),
            "watch_items": self.dumps_safe(decision.get("watch_items", [])),
            "evidence": self.dumps_safe(decision.get("evidence", [])),
        }

    def run_cycle(
        self,
        pname: str,
        thesis_row: dict,
        meta: dict,
        txns_all: pd.DataFrame,
        baseline_all: pd.DataFrame,
        match_method: str,
        ai_state_df: pd.DataFrame,
        ai_alerts_df: pd.DataFrame,
        trigger_type: str,
    ) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
        now_utc = pd.Timestamp.utcnow()
        tz_name = str(thesis_row.get("timezone", "America/New_York")).strip() or "America/New_York"
        try:
            now_local = datetime.now(ZoneInfo(tz_name))
        except Exception:
            now_local = datetime.now(ZoneInfo("America/New_York"))

        thesis_text = str(thesis_row.get("thesis", "")).strip()
        if not thesis_text:
            return ai_state_df, ai_alerts_df, {"ok": False, "message": "No thesis set for this portfolio yet."}

        p_txns = txns_all[txns_all["portfolio"] == pname].copy()
        p_base = baseline_all[baseline_all["portfolio"] == pname].copy()
        snap = self.portfolio_snapshot_fn(meta, p_txns, p_base, match_method)
        market_context = self.build_market_context(pname, meta, snap, txns_all, baseline_all)

        raw_decision, err = self.call_portfolio_decision(
            thesis_text=thesis_text,
            context=market_context,
            risk_level=str(thesis_row.get("risk_level", "balanced")),
            horizon_days=int(thesis_row.get("horizon_days", 90)),
        )
        if err and not raw_decision:
            err_code = "error"
            wait_minutes = 2
            if "429" in err:
                err_code = "429"
                wait_minutes = 15
            elif "401" in err:
                err_code = "401"
                wait_minutes = 60

            fail_state_row = {
                "portfolio": pname,
                "last_run_at": now_utc,
                "last_decision_json": "",
                "last_summary": f"AI call failed: {err}",
                "next_run_after": now_utc + pd.Timedelta(minutes=wait_minutes),
                "last_error_code": err_code,
                "last_error_message": err[:800],
            }
            out_state_fail = self._upsert_state_row(ai_state_df, fail_state_row)
            return out_state_fail, ai_alerts_df, {
                "ok": False,
                "message": f"{err} (cooldown {wait_minutes} min)",
            }

        decision = self.normalize_ai_decision(raw_decision)
        decision_hash = hashlib.sha256(
            json.dumps(
                {
                    "action": decision["action"],
                    "summary": decision["summary"],
                    "reasons": decision["reasons"],
                    "alignment": decision["thesis_alignment"],
                },
                sort_keys=True,
            ).encode("utf-8")
        ).hexdigest()[:20]

        prev = ai_state_df[ai_state_df["portfolio"] == pname].copy()
        prev_action = str(prev.iloc[0]["last_action"]) if not prev.empty and pd.notna(prev.iloc[0]["last_action"]) else ""
        prev_eod_date = prev.iloc[0]["last_eod_sent_date"] if (not prev.empty and pd.notna(prev.iloc[0]["last_eod_sent_date"])) else None

        action_changed = prev_action != "" and decision["action"] != prev_action
        first_run = prev_action == ""

        add_alert = False
        alert_trigger = trigger_type
        if first_run:
            add_alert = True
            alert_trigger = "initial"
        elif action_changed:
            add_alert = True
            alert_trigger = "action_change"
        else:
            eod_hour = int(thesis_row.get("eod_hour_local", 16))
            if now_local.hour >= eod_hour:
                today_local = now_local.date()
                if prev_eod_date is None or prev_eod_date != today_local:
                    add_alert = True
                    alert_trigger = "eod_summary"

        out_alerts = ai_alerts_df.copy()
        if add_alert:
            new_alert = self._create_alert_row(pname, alert_trigger, decision, now_utc)
            out_alerts = pd.concat([pd.DataFrame([new_alert]), out_alerts], ignore_index=True)

        eod_sent_date = prev_eod_date
        if add_alert and alert_trigger == "eod_summary":
            eod_sent_date = now_local.date()

        state_row = {
            "portfolio": pname,
            "last_run_at": now_utc,
            "last_action": decision["action"],
            "last_confidence": float(decision["confidence"]),
            "last_decision_hash": decision_hash,
            "last_decision_json": self.dumps_safe(decision),
            "last_summary": decision["summary"],
            "last_eod_sent_date": eod_sent_date,
            "next_run_after": pd.NaT,
            "last_error_code": "",
            "last_error_message": "",
        }
        out_state = self._upsert_state_row(ai_state_df, state_row)

        return out_state, out_alerts, {
            "ok": True,
            "decision": decision,
            "alert_created": add_alert,
            "alert_trigger": alert_trigger if add_alert else "",
            "message": err if err else "",
        }
