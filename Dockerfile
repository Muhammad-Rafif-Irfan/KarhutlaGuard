FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY backend/requirements.txt ./backend/requirements.txt
RUN python -m pip install --no-cache-dir -r backend/requirements.txt

COPY backend/app ./backend/app
COPY backend/scripts/install_forecast_artifacts.py ./backend/scripts/install_forecast_artifacts.py
COPY backend/start_render.sh ./backend/start_render.sh
COPY data/manifest.json ./data/manifest.json
COPY data/demo/observations.csv ./data/demo/observations.csv
COPY data/raw/firms_viirs_noaa20_nrt_recent.csv ./data/raw/firms_viirs_noaa20_nrt_recent.csv
COPY data/raw/firms_viirs_noaa21_nrt_recent.csv ./data/raw/firms_viirs_noaa21_nrt_recent.csv

RUN chmod +x ./backend/start_render.sh

ENV PYTHONPATH=/app/backend
EXPOSE 10000

CMD ["/app/backend/start_render.sh"]
