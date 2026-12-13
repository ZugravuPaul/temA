FROM python:3.12-slim

# ping este necesar pentru endpoint-ul /api/v2/tools/ping (demo command injection)
RUN apt-get update \
    && apt-get install -y --no-install-recommends iputils-ping \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app

# rulăm ca utilizator neprivilegiat (limitează impactul unui command injection)
RUN useradd --create-home --uid 10001 labuser
USER labuser

ENV PYTHONUNBUFFERED=1 SECURE_MODE=0 PORT=8000
EXPOSE 8000
HEALTHCHECK --interval=5s --timeout=3s --retries=20 \
  CMD python -c "import urllib.request,sys; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2)" || exit 1

CMD ["python", "-m", "app"]
