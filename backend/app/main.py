from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.types import ASGIApp, Receive, Scope, Send

from app.config import get_settings
from app.routers import auth, documents, facts, findings, health, insights, processing, projects, rules


class _ApiPrefixMiddleware:
    """Strip a leading /api prefix so the app works behind Vercel's /api/(.*) rewrite and directly."""

    def __init__(self, app: ASGIApp, prefix: str = "/api") -> None:
        self.app = app
        self.prefix = prefix
        self._prefix_bytes = prefix.encode("ascii")

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] in ("http", "websocket"):
            path: str = scope.get("path", "")
            if path == self.prefix or path.startswith(f"{self.prefix}/"):
                scope = dict(scope)
                scope["path"] = path[len(self.prefix) :] or "/"
                raw_path: bytes | None = scope.get("raw_path")
                if raw_path is not None and (
                    raw_path == self._prefix_bytes or raw_path.startswith(self._prefix_bytes + b"/")
                ):
                    scope["raw_path"] = raw_path[len(self._prefix_bytes) :] or b"/"
                scope["root_path"] = self.prefix
        await self.app(scope, receive, send)


def create_app() -> FastAPI:
    app = FastAPI(title="ChainNCheck API", version="0.1.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=get_settings().cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(_ApiPrefixMiddleware)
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
