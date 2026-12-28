import hmac
import os

from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.routes import (
    add_a2a_routes_to_fastapi,
    create_agent_card_routes,
    create_jsonrpc_routes,
)
from a2a.server.tasks import InMemoryTaskStore
from a2a.types.a2a_pb2 import (
    AgentCapabilities,
    AgentCard,
    AgentInterface,
    AgentSkill,
    HTTPAuthSecurityScheme,
    SecurityRequirement,
    SecurityScheme,
    StringList,
)
from a2a.utils.constants import (
    AGENT_CARD_WELL_KNOWN_PATH,
    PROTOCOL_VERSION_1_0,
    TransportProtocol,
)
from fastapi import FastAPI
from fastapi.responses import JSONResponse

from .executor import WorkshopAgentExecutor


def build_agent_card(base_url: str, auth_enabled: bool) -> AgentCard:
    card = AgentCard(
        name="Workshop Analysis Agent",
        description=(
            "Turns workshop recordings, notes and decks into a KDD catalogue, action items and "
            "risks & dependencies, and meeting recordings into minutes of meeting (Word, Excel, PPT)."
        ),
        version="0.1.0",
        supported_interfaces=[
            AgentInterface(
                url=base_url,
                protocol_binding=TransportProtocol.JSONRPC.value,
                protocol_version=PROTOCOL_VERSION_1_0,
            )
        ],
        capabilities=AgentCapabilities(streaming=False),
        default_input_modes=["application/json", "text/plain"],
        default_output_modes=["application/json", "text/plain"],
        skills=[
            AgentSkill(
                id="analyse-workshop",
                name="Analyse workshop",
                description="Transcribe and analyse a workshop and generate Word, Excel and PPT outputs.",
                tags=["sap", "workshop", "meeting", "mom", "kdd"],
                examples=['{"name": "O2C Workshop", "recording": "meeting.mp3", "scope": "BD6, J45"}'],
            )
        ],
    )
    if auth_enabled:
        card.security_schemes["bearer"].CopyFrom(
            SecurityScheme(http_auth_security_scheme=HTTPAuthSecurityScheme(scheme="Bearer"))
        )
        card.security_requirements.append(SecurityRequirement(schemes={"bearer": StringList()}))
    return card


def create_app(base_url: str | None = None) -> FastAPI:
    base_url = base_url or os.getenv("PUBLIC_URL", "http://localhost:8000")
    token = os.getenv("WORKSHOP_AGENT_TOKEN", "")  # empty = auth off (local dev only)

    card = build_agent_card(base_url, bool(token))
    handler = DefaultRequestHandler(
        agent_executor=WorkshopAgentExecutor(),
        task_store=InMemoryTaskStore(),
        agent_card=card,
    )

    from workshop_agent.db import database as db

    db.init_db()
    db.fail_interrupted()  # runs orphaned by a restart would otherwise stay 'in progress' forever

    app = FastAPI(title="Workshop Analysis Agent")
    add_a2a_routes_to_fastapi(
        app,
        agent_card_routes=create_agent_card_routes(card),
        jsonrpc_routes=create_jsonrpc_routes(handler, rpc_url="/"),
    )

    from fastapi.middleware.cors import CORSMiddleware

    from .api import router as api_router

    app.include_router(api_router)

    @app.get("/healthz", include_in_schema=False)
    def healthz():
        return {"status": "ok"}
    app.add_middleware(
        CORSMiddleware,
        allow_origins=os.getenv("CORS_ORIGINS", "http://localhost:5173").split(","),
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def require_bearer_token(request, call_next):
        # /api/* is protected by Entra ID (server/auth.py); the static token guards the A2A routes
        if token and request.url.path != AGENT_CARD_WELL_KNOWN_PATH and not request.url.path.startswith("/api"):
            supplied = request.headers.get("authorization", "")
            if not hmac.compare_digest(supplied, f"Bearer {token}"):
                return JSONResponse(
                    {"error": "unauthorized"}, status_code=401, headers={"WWW-Authenticate": "Bearer"}
                )
        return await call_next(request)

    dist = os.getenv("FRONTEND_DIST")  # built React UI, served from the same port (Kyma image)
    if dist and os.path.isdir(dist):
        from fastapi.staticfiles import StaticFiles

        app.mount("/", StaticFiles(directory=dist, html=True), name="ui")  # last: API routes win

    return app


def main() -> None:
    import uvicorn

    uvicorn.run(create_app(), host=os.getenv("WORKSHOP_API_HOST", "127.0.0.1"), port=int(os.getenv("WORKSHOP_API_PORT", "8000")))


if __name__ == "__main__":
    main()