FROM python:3.12-slim
WORKDIR /app
RUN mkdir data && chown 10001:10001 data
COPY adapter.py app.py invoice.py ledger.py index.html ./
COPY samples/ samples/
USER 10001:10001
ENV PYTHONDONTWRITEBYTECODE=1
EXPOSE 8090
HEALTHCHECK --interval=10s --timeout=4s --retries=5 CMD ["python","-c","import urllib.request; urllib.request.urlopen('http://127.0.0.1:8090/health',timeout=3)"]
CMD ["python","app.py","serve","--seed","--bind","0.0.0.0"]
