FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 TWIGGY_DB=/data/twiggy.sqlite3 PORT=8001
WORKDIR /app
COPY requirements.lock ./
RUN python -m pip install --no-cache-dir -r requirements.lock && python -m pip check && useradd -u 10001 -m twiggy && mkdir -p /data && chown twiggy:twiggy /data
COPY genie/ ./genie/
COPY data/restaurants.json data/dishes.json ./data/
COPY public/ ./public/
USER twiggy
EXPOSE 8001
HEALTHCHECK --interval=20s --timeout=5s --start-period=15s --retries=3 CMD python -c "import os,urllib.request; urllib.request.build_opener(urllib.request.ProxyHandler({})).open('http://127.0.0.1:'+os.environ['PORT']+'/health',timeout=3)"

CMD ["sh","-c","exec python -m uvicorn genie.main:app --host 0.0.0.0 --port \"$PORT\" --no-access-log"]
