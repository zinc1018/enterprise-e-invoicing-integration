FROM python:3.12-slim AS base
WORKDIR /app
RUN mkdir data && chown 10001:10001 data
USER 10001:10001
ENV PYTHONDONTWRITEBYTECODE=1

FROM base AS worker
COPY middleware/ middleware/
COPY database/schema/ database/schema/
COPY samples/ samples/
ENTRYPOINT ["python","-m","middleware"]
CMD ["seed"]

FROM base AS dashboard
COPY workbench/ workbench/
EXPOSE 8090
HEALTHCHECK --interval=10s --timeout=4s --retries=5 CMD ["python","-c","import urllib.request; urllib.request.urlopen('http://127.0.0.1:8090/health',timeout=3)"]
CMD ["python","-m","workbench","--bind","0.0.0.0"]

# Preserve the standalone docker build / docker run quickstart.
FROM dashboard AS standalone
COPY --from=worker /app/middleware/ middleware/
COPY --from=worker /app/database/ database/
COPY --from=worker /app/samples/ samples/
COPY app.py .
CMD ["python","app.py","serve","--seed","--bind","0.0.0.0"]
