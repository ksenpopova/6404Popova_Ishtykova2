FROM python:3.14-slim AS base
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
RUN useradd --create-home --uid 10001 app
USER app

FROM base AS grpc
COPY recommendations/ recommendations/
EXPOSE 50051
CMD ["python", "-m", "recommendations.server"]

FROM base AS notifications
COPY database.py models.py ./
COPY notifications/ notifications/
EXPOSE 8765
CMD ["python", "-m", "notifications.server"]

FROM base AS api
COPY main.py database.py models.py schemas.py security.py ./
COPY routers/ routers/
COPY recommendations/ recommendations/
COPY notifications/ notifications/
COPY scripts/lr5_demo.py scripts/
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
