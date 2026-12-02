FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 RCE_ROOT=/app RCE_DEMO=1
WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir .
COPY config ./config
RUN useradd --create-home rce && chown -R rce /app
USER rce
EXPOSE 8890
HEALTHCHECK --interval=30s --timeout=3s CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8890/healthz').status==200 else 1)"
CMD ["rce", "serve", "--port", "8890"]
