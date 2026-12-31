# Hugging Face Space (Docker SDK): FastAPI backend + Streamlit UI in one container.
# The Space exposes port 7860; Streamlit is served there and talks to the local API.
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PYTHONPATH=/app \
    SCOUTAI_SEASON_CSV=/app/data/runtime/player_season.csv \
    SCOUTAI_RANKING_CSV=/app/data/runtime/ranking.csv \
    SCOUTAI_API_URL=http://127.0.0.1:8000 \
    STREAMLIT_SERVER_ADDRESS=0.0.0.0 \
    STREAMLIT_SERVER_PORT=7860 \
    STREAMLIT_BROWSER_GATHER_USAGE_STATS=false

WORKDIR /app
COPY pyproject.toml ./
RUN pip install --no-cache-dir .

COPY configs/ ./configs/
COPY data/runtime/ ./data/runtime/
COPY scoutai/ ./scoutai/
COPY ui/ ./ui/
COPY scripts/ ./scripts/
COPY deploy/start_app.sh ./deploy/start_app.sh

RUN useradd --create-home appuser && chown -R appuser:appuser /app
USER appuser

EXPOSE 7860
CMD ["bash", "deploy/start_app.sh"]
