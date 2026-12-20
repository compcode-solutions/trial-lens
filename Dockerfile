# TrialLens API. The saved records travel in the image and are loaded into an empty database at the first start.
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv
COPY pyproject.toml ./
COPY trials ./trials
RUN pip install --no-cache-dir . && useradd --uid 10001 --create-home app
COPY data/raw ./data/raw
COPY deploy/start-api.sh ./
# A checkout made with a strict umask would otherwise be unreadable for the app user.
RUN chmod -R a+rX /srv
USER app
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=180s --retries=3 CMD python -c "import json,urllib.request,sys; sys.exit(0 if json.load(urllib.request.urlopen('http://127.0.0.1:8000/health',timeout=4))['trials']>0 else 1)"
CMD ["sh", "start-api.sh"]
