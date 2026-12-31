---
title: Football Scouting Agent
emoji: ⚽
colorFrom: blue
colorTo: green
sdk: docker
app_port: 7860
pinned: false
short_description: AI football scouting and player recruitment agent
---

# Football Scouting Agent

Interactive football scouting app built on the committed `data/runtime/` snapshot
of StatsBomb open data. The Streamlit UI talks to a FastAPI backend that serves
deterministic scouting tools and an optional Gemini-powered agent.

- **Player Explorer** — filter players by pool, role, age, team and name
- **Role Ranking** — transparent, reproducible role scores
- **Compare** — side-by-side player metric comparison
- **AI Scouting Report** — natural-language queries (offline mode works without a key;
  add a `GEMINI_API_KEY` Space secret to enable live Gemini reports)
- **Data & Method** — active data snapshot, pools and scoring methodology

Source code: [Medhat04/Football-Scouting-Agent](https://github.com/Medhat04/Football-Scouting-Agent)
