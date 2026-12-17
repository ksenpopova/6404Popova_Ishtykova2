FROM python:3.14-slim AS base
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN useradd --create-home --uid 10001 app

# Начинаем отдельный образ gRPC на подготовленной основе.
FROM base AS grpc
COPY requirements-grpc.txt .
RUN pip install --no-cache-dir -r requirements-grpc.txt
COPY recommendations/__init__.py recommendations/server.py recommendations/recommendations_pb2.py recommendations/recommendations_pb2_grpc.py recommendations/
USER app
EXPOSE 50051
CMD ["python", "-m", "recommendations.server"]

FROM base AS notifications
COPY requirements-notifications.txt .
RUN pip install --no-cache-dir -r requirements-notifications.txt
COPY notifications/__init__.py notifications/broker.py notifications/codec.py notifications/message.py notifications/server.py notifications/storage.py notifications/
USER app
EXPOSE 8765
CMD ["python", "-m", "notifications.server"]

FROM base AS api
COPY requirements-api.txt .
RUN pip install --no-cache-dir -r requirements-api.txt
COPY main.py database.py models.py schemas.py security.py ./
COPY routers/ routers/
COPY recommendations/__init__.py recommendations/client.py recommendations/recommendations_pb2.py recommendations/recommendations_pb2_grpc.py recommendations/
COPY notifications/__init__.py notifications/broker.py notifications/codec.py notifications/events.py notifications/message.py notifications/publisher.py notifications/
COPY scripts/lr5_demo.py scripts/
USER app
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
