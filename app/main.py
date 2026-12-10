import os
import sys
import logging
from contextlib import asynccontextmanager

# --- Tratamento para erros de desconexão abrupta do Proactor Event Loop no Windows ---
if sys.platform == "win32":
    from asyncio.proactor_events import _ProactorBasePipeTransport

    _old_call_connection_lost = _ProactorBasePipeTransport._call_connection_lost

    def _call_connection_lost_patched(self, exc=None):
        try:
            _old_call_connection_lost(self, exc)
        except (ConnectionResetError, ConnectionAbortedError, RuntimeError):
            pass

    _ProactorBasePipeTransport._call_connection_lost = _call_connection_lost_patched
# --------------------------------------------------------------------------------------

import httpx
import uvicorn
from fastapi import FastAPI, Request, Query, Response
from fastapi.exceptions import HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.orm import configure_mappers

from app.core.config import settings
from app.core.router import api_router
from app.core.database import engine

# 1. Importa todas as models para garantir o registro no SQLAlchemy MetaData
import app.models  # noqa: F401

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Configura Mappers antes de iniciar
configure_mappers()


@asynccontextmanager
async def lifespan(app_instance: FastAPI):
    yield
    engine.dispose()


app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.VERSION,
    description=settings.DESCRIPTION,
    openapi_url=f"{settings.API_V1_STR}/openapi.json",
    docs_url=settings.DOCS_URL,
    redoc_url=settings.REDOC_URL,
    lifespan=lifespan,
    swagger_ui_parameters={
        "persistAuthorization": True,
        "displayRequestDuration": True,
    },
)


# Handler global para padronização de exceções HTTP
@app.exception_handler(HTTPException)
async def custom_http_exception_handler(request: Request, exc: HTTPException):
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "success": False,
            "message": exc.detail,
            "data": None,
        },
    )


# Configuração de CORS para o FastAPI (cookies/credenciais SSO e navegação web)
app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=".*",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["WWW-Authenticate"],
)

# Registra as rotas da API sob settings.API_V1_STR (/api/v1)
app.include_router(api_router, prefix=settings.API_V1_STR)


@app.get("/health", tags=["Health Check"])
def health_check():
    return {
        "status": "online",
        "message": f"API {settings.PROJECT_NAME} operacional!",
        "docs": f"Acesse '{settings.DOCS_URL}' para visualizar a documentação.",
    }


@app.get("/api/tts")
async def get_tts(text: str = Query(..., description="Texto para sintetizar")):
    try:
        google_tts_url = "https://translate.google.com/translate_tts"
        params = {
            "ie": "UTF-8",
            "q": text,
            "tl": "pt-BR",
            "client": "tw-ob",
        }
        headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            )
        }

        async with httpx.AsyncClient(timeout=10.0) as client:
            res = await client.get(
                google_tts_url, params=params, headers=headers, follow_redirects=True
            )

            if res.status_code != 200:
                raise HTTPException(
                    status_code=res.status_code, detail="Erro ao obter áudio do Google"
                )

            return Response(content=res.content, media_type="audio/mpeg")

    except httpx.RequestError:
        raise HTTPException(
            status_code=502, detail="Erro de conexão com o serviço de voz"
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


if __name__ == "__main__":
    host = os.getenv("HOST", getattr(settings, "HOST", "0.0.0.0"))
    port = int(os.getenv("PORT", getattr(settings, "PORT", 8000)))
    reload_enabled = os.getenv("UVICORN_RELOAD", "false").lower() == "true"

    uvicorn.run(
        "app.main:app",
        host=host,
        port=port,
        reload=reload_enabled,
        loop="asyncio",
    )