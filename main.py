import asyncio
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

# Импорт ваших настроек БД
from database import engine
import models
from recommendations.client import recommendation_lifespan
from notifications.publisher import publish_forever

# Импорт всех роутеров
from routers import auth, clients, claims, agents, contracts, products, properties, recommendations

# Автоматическое создание таблиц в БД
models.Base.metadata.create_all(bind=engine)

# Инициализация приложения с настройками для Swagger-документации
@asynccontextmanager
async def lifespan(app: FastAPI):
    if not os.getenv("JWT_SECRET_KEY"):
        raise RuntimeError("Для ЛР4 задайте общий JWT_SECRET_KEY для API и Notification Service")
    async with recommendation_lifespan(app):
        publisher = asyncio.create_task(publish_forever())
        try:
            yield
        finally:
            publisher.cancel()
            await asyncio.gather(publisher, return_exceptions=True)


app = FastAPI(
    title="Insurance System API",
    description="REST API для управления распределенной системой страховой компании",
    version="1.0.0",
    lifespan=lifespan,
)

# Настройка CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Подключение всех роутеров
app.include_router(auth.router, prefix="/auth", tags=["Аутентификация"])
app.include_router(clients.router, prefix="/clients", tags=["Клиенты"])
app.include_router(recommendations.router, prefix="/clients", tags=["Рекомендации"])
app.include_router(claims.router, prefix="/claims", tags=["Страховые случаи"])
app.include_router(agents.router, prefix="/agents", tags=["Агенты"])
app.include_router(contracts.router, prefix="/contracts", tags=["Договоры"])
app.include_router(products.router, prefix="/products", tags=["Страховые продукты"])
app.include_router(properties.router, prefix="/properties", tags=["Имущество"])

@app.get("/", tags=["Служебные"])
def root():
    return {"message": "Добро пожаловать в API Страховой компании. Документация доступна по адресу /docs"}
