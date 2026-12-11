FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app/src
WORKDIR /app
COPY src src
RUN mkdir -p /store
EXPOSE 23370
CMD ["python", "-m", "lanterndesk", "--db", "/store/lantern.sqlite", "serve", "--host", "0.0.0.0", "--port", "23370"]
