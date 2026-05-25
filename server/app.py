"""FastAPI app exposing the WebRTC signaling endpoint for the Spell Bee bot."""

from __future__ import annotations

import asyncio
import os
import sys
from contextlib import asynccontextmanager

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from loguru import logger
from pipecat.transports.smallwebrtc.connection import SmallWebRTCConnection

from bot import run_bot

load_dotenv()

# Reconfigure loguru with the env-driven level.
logger.remove()
logger.add(sys.stderr, level=os.getenv("LOG_LEVEL", "INFO"))

# Track active connections so we can clean them up on shutdown.
_active_connections: set[SmallWebRTCConnection] = set()


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield
    logger.info(f"Shutting down — closing {len(_active_connections)} connections.")
    for conn in list(_active_connections):
        try:
            await conn.disconnect()
        except Exception:
            logger.exception("Error closing connection on shutdown")


app = FastAPI(lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],   # tighten for production
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
async def health() -> dict:
    return {
        "ok": True,
        "active_connections": len(_active_connections),
        "use_llm_flavor": os.getenv("USE_LLM_FLAVOR", "true").lower() == "true",
    }


@app.post("/api/offer")
async def offer(request: dict) -> dict:
    """Two-phase endpoint used by @pipecat-ai/client-js + SmallWebRTCTransport:

    1. **Handshake POST** (no `sdp` key) — the RTVI client hits this once
       before the transport starts ICE; the body just has `config`/`services`.
       We return an empty bundle so the client proceeds to phase 2.
    2. **SDP offer POST** (has `sdp`/`type`) — the SmallWebRTCTransport posts
       its WebRTC offer here; we build the answer and start the bot task.
    """
    if "sdp" not in request:
        # Phase 1: handshake. authBundle is ignored by SmallWebRTCTransport.
        return {}

    connection = SmallWebRTCConnection()
    await connection.initialize(sdp=request["sdp"], type=request["type"])
    answer = connection.get_answer()

    _active_connections.add(connection)

    @connection.event_handler("closed")
    async def _on_closed(_conn):
        _active_connections.discard(connection)
        logger.info("WebRTC connection closed.")

    # Run the bot for this connection in the background.
    asyncio.create_task(_run_and_cleanup(connection))

    return answer


async def _run_and_cleanup(connection: SmallWebRTCConnection) -> None:
    try:
        await run_bot(connection)
    except Exception:
        logger.exception("Bot crashed")
    finally:
        _active_connections.discard(connection)
        try:
            await connection.disconnect()
        except Exception:
            logger.exception("Error while disconnecting peer")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "app:app",
        host="0.0.0.0",
        port=int(os.getenv("PORT", "7860")),
        reload=False,
    )
