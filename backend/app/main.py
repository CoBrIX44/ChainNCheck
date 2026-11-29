from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.routers import auth, documents, facts, findings, health, insights, processing, projects, rules


def create_app() -> FastAPI:
    app = FastAPI(title="ChainNCheck API", version="0.1.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=get_settings().cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(projects.router)
    app.include_router(documents.router)
    app.include_router(processing.router)
    app.include_router(facts.router)
    app.include_router(findings.router)
    app.include_router(insights.router)
    app.include_router(rules.router)
    return app


app = create_app()
