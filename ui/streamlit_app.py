"""Streamlit UI for the scouting assistant.

Run the API first, then:
    streamlit run ui/streamlit_app.py

The UI never computes a score, rank or metric: every table and figure comes from
the FastAPI endpoints, which come from the deterministic tools.
"""

from __future__ import annotations

import os

import pandas as pd
import streamlit as st

from scoutai.ui.client import APIError, ScoutAPIClient

PAGES = (
    "Player Explorer",
    "Role Ranking",
    "Compare",
    "AI Scouting Report",
    "Data & Method",
)


def get_client() -> ScoutAPIClient:
    return ScoutAPIClient(base_url=os.getenv("SCOUTAI_API_URL"))


def show_warnings(result: dict) -> None:
    for warning in result.get("warnings", []):
        st.warning(warning)


def show_context(pool: str, metadata: dict) -> None:
    pool_info = metadata["pools"][pool]
    seasons = sorted({comp["season_name"] for comp in pool_info["competitions"]})
    st.caption(
        f"**Active pool:** {pool} ({pool_info['label']}) | "
        f"**Season(s):** {', '.join(seasons)} | "
        f"**Rule:** ≥{metadata['min_minutes']} min | "
        f"**Data version:** {metadata['version']}"
    )


def render_explorer(client: ScoutAPIClient, pool: str, roles: dict[str, str]) -> None:
    st.header("Player Explorer")
    name = st.text_input("Name contains")
    col1, col2 = st.columns(2)
    with col1:
        team = st.text_input("Team contains")
    with col2:
        role = st.selectbox("Role", ["All"] + list(roles))
    col3, col4, col5 = st.columns(3)
    with col3:
        age_min = st.number_input("Min age (optional)", min_value=0, max_value=100, value=None)
    with col4:
        age_max = st.number_input("Max age (optional)", min_value=0, max_value=100, value=None)
    with col5:
        limit = st.number_input("Max rows", min_value=1, max_value=100, value=25)

    if st.button("Search players"):
        try:
            result = client.players(
                pool=pool,
                name=name or None,
                team=team or None,
                role=None if role == "All" else role,
                age_min=age_min,
                age_max=age_max,
                limit=int(limit),
            )
        except APIError as error:
            st.error(f"{error.code}: {error.message}")
            return
        show_warnings(result)
        st.write(f"Returned {result['returned']} of {result['total_matches']} matching players.")
        if result["players"]:
            rows = [
                {
                    "ID": p["player_id"],
                    "Name": p["player_name"],
                    "Team": p["team"],
                    "Role": p["primary_role"],
                    "Minutes": p["minutes"],
                    "Ranked": p["min_minutes_met"],
                    "Rank": (p["ranking"] or {}).get("rank"),
                    "Score": (p["ranking"] or {}).get("score"),
                    "Age": p["age"].get("age_at_season_start"),
                }
                for p in result["players"]
            ]
            st.dataframe(pd.DataFrame(rows), use_container_width=True)
        else:
            st.info("No players match these filters. Try relaxing them.")


def render_ranking(client: ScoutAPIClient, pool: str, roles: dict[str, str]) -> None:
    st.header("Role Ranking")
    role = st.selectbox("Role", list(roles), format_func=lambda code: f"{code} - {roles[code]}")
    top_n = st.slider("Top N", min_value=1, max_value=25, value=10)
    if st.button("Show ranking"):
        try:
            result = client.rank(pool, role, top_n=top_n)
        except APIError as error:
            st.error(f"{error.code}: {error.message}")
            return
        show_warnings(result)
        st.write(f"Group size: {result['group_size']} | sample sufficient: {result['sample_sufficient']}")
        rows = [
            {
                "Rank": p["rank"],
                "Name": p["player_name"],
                "Team": p["team"],
                "Score": p["score"],
                "Minutes": p["minutes"],
                "Matches": p["matches"],
                "Age": p["age"].get("age_at_season_start"),
            }
            for p in result["players"]
        ]
        st.dataframe(pd.DataFrame(rows), use_container_width=True)


def render_compare(client: ScoutAPIClient, pool: str, metadata: dict) -> None:
    st.header("Compare Players")
    st.caption("Enter 2 to 5 StatsBomb player IDs from the same pool and primary role.")
    raw = st.text_input("Player IDs (comma separated)", placeholder="5246, 5503")
    if st.button("Compare"):
        try:
            ids = [int(part.strip()) for part in raw.split(",") if part.strip()]
            result = client.compare(pool, ids)
        except (ValueError, APIError) as error:
            st.error(str(error))
            return
        show_warnings(result)
        rows = [
            {
                "ID": p["player_id"],
                "Name": p["player_name"],
                "Team": p["team"],
                "Rank": p["rank"],
                "Score": p["score"],
                "Minutes": p["minutes"],
                "Age": p["age"].get("age_at_season_start"),
            }
            for p in result["players"]
        ]
        st.dataframe(pd.DataFrame(rows), use_container_width=True)
        if "deltas" in result:
            st.caption("Deltas = first minus second, from table values only.")
            st.json(result["deltas"])


def render_report(client: ScoutAPIClient, pool: str, roles: dict[str, str]) -> None:
    st.header("AI Scouting Report")
    tab_cited, tab_ask = st.tabs(["Fast cited report", "Ask in Arabic (Gemini)"])

    with tab_cited:
        role = st.selectbox("Role", list(roles), format_func=lambda code: f"{code} - {roles[code]}", key="report_role")
        top_n = st.slider("Top N", min_value=1, max_value=10, value=5, key="report_top_n")
        if st.button("Build cited report"):
            try:
                result = client.report(pool, role, top_n=top_n)
            except APIError as error:
                st.error(f"{error.code}: {error.message}")
                return
            if result["status"] != "ok":
                st.error("Verification failed; showing the table only.")
            else:
                st.write(result["narrative"])
            show_warnings(result)
            st.expander("Citations").json(result["citations"])

    with tab_ask:
        question = st.text_area("Ask a scouting question", placeholder="مين أحسن مهاجم في الرجالة؟")
        offline = st.checkbox("Offline (tool table only, no Gemini call)")
        if st.button("Ask"):
            with st.spinner("Writing the report..."):
                try:
                    result = client.ask(question, offline=offline)
                except APIError as error:
                    st.error(f"{error.code}: {error.message}")
                    return
            if result["status"] == "ok" and result.get("report"):
                st.write(result["report"])
            elif result["status"] == "ok":
                st.info("Offline result: tool table only.")
            else:
                st.warning(result.get("error") or "Request refused.")
                if result.get("warnings"):
                    show_warnings(result)
            if result.get("tool_result"):
                st.expander("Tool output").json(result["tool_result"])


def render_method(metadata: dict) -> None:
    st.header("Data & Method")
    st.json(
        {
            "min_minutes": metadata["min_minutes"],
            "min_group_size_for_display": metadata["min_group_size_for_display"],
            "near_minutes_band": metadata["near_minutes_band"],
            "version": metadata["version"],
            "pools": list(metadata["pools"]),
            "roles": metadata["roles"],
            "sources": metadata["sources"],
        }
    )
    st.info(
        "Pools are never mixed. Rankings are inside one (pool, primary_role). Age is context only. "
        "The LLM never computes or invents numbers; every number in a report must trace back to the tool output. "
        "Market value, transfer fees, contracts and current-season (2026) data are not available."
    )


def main() -> None:
    st.set_page_config(page_title="ScoutAI", layout="wide")
    st.title("ScoutAI - Football Scouting Assistant")
    client = get_client()
    try:
        metadata = client.metadata()
    except APIError as error:
        st.error(f"Cannot load API metadata: {error.message}. Start the API first with `python scripts/run_api.py`.")
        return

    pool = st.sidebar.selectbox("Pool", list(metadata["pools"]), format_func=lambda code: metadata["pools"][code]["label"])
    page = st.sidebar.radio("Page", PAGES)
    show_context(pool, metadata)
    roles = metadata["roles"]

    if page == "Player Explorer":
        render_explorer(client, pool, roles)
    elif page == "Role Ranking":
        render_ranking(client, pool, roles)
    elif page == "Compare":
        render_compare(client, pool, metadata)
    elif page == "AI Scouting Report":
        render_report(client, pool, roles)
    else:
        render_method(metadata)


if __name__ == "__main__":
    main()
