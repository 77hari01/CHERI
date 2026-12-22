from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, WebSocket, WebSocketDisconnect
from pydantic import BaseModel

from backend.core.model_gateway import CFG, manager
from backend.core.orchestrator import handle_message
from backend.core.security import TOKEN, require_token
from backend.memory import conversations as convs
from backend.memory.database import migrate
from fastapi.middleware.cors import CORSMiddleware


@asynccontextmanager
async def lifespan(app: FastAPI):
    await migrate()
    yield


app = FastAPI(title="CHERI", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:1420", "http://tauri.localhost",
                   "https://tauri.localhost", "tauri://localhost"],
    allow_methods=["*"],
    allow_headers=["*"],
)
auth = [Depends(require_token)]


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/models", dependencies=auth)
async def models():
    configured = {k: v.get("name") or f"uses {v['use']}" for k, v in CFG["models"].items()}
    return {"configured": configured, "loaded": await manager.loaded_models()}


class ChatIn(BaseModel):
    text: str
    conversation_id: int | None = None


@app.post("/chat", dependencies=auth)
async def chat(body: ChatIn):
    events = []

    async def emit(e):
        events.append(e)

    conv_id = await handle_message(body.conversation_id, body.text, emit)
    reply = "".join(e["text"] for e in events if e["type"] == "token")
    return {"conversation_id": conv_id, "reply": reply,
            "events": [e for e in events if e["type"] != "token"]}


@app.get("/conversations", dependencies=auth)
async def conversations():
    return await convs.list_conversations()


@app.get("/conversations/{conv_id}/messages", dependencies=auth)
async def conversation_messages(conv_id: int):
    return await convs.get_messages(conv_id)


@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket, token: str = ""):
    if token != TOKEN:
        await ws.close(code=4401)
        return
    await ws.accept()
    try:
        while True:
            msg = await ws.receive_json()
            if msg.get("type") == "chat" and msg.get("text"):
                await handle_message(msg.get("conversation_id"), msg["text"], ws.send_json)
    except WebSocketDisconnect:
        pass