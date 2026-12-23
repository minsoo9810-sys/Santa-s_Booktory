FROM python:3.11-slim

WORKDIR /app

RUN apt-get update && apt-get install -y \
    git libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt ./
COPY backend/requirements-live.txt ./

RUN pip install --no-cache-dir -r requirements-live.txt

COPY backend ./backend
COPY shared ./shared
COPY yoloe-26s-seg.pt ./

ENV YOLOE_WEIGHTS=/app/yoloe-26s-seg.pt

CMD ["sh", "-c", "python backend/manage.py runserver 0.0.0.0:$PORT"]