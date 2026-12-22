import asyncio
import time
from pathlib import Path

from backend import control
from backend.agents.intent_router import route
from backend.core.model_gateway import ModelOutputError, ResourceError, manager, resolve, stream_chat
from backend.memory import conversations as convs
from backend.screen import describe_screen, is_screen_question

CHAT_PROMPT = (Path(__file__).resolve().parents[1] / "agents" / "prompts" / "chat.md").read_text(encoding="utf-8")
LLM_LOCK = asyncio.Lock()          # one request uses the models at a time

NOT_BUILT = {
    "memory_query": "I understood this as a question about your history. Memory search arrives in Step 6.",
    "note": "I understood this as a notes request. Notes arrive in Step 9.",
    "task": "I understood this as a task or reminder. Tasks arrive in Step 9.",
    "computer_use": "I can't do that action yet.",
    "observation_control": "I understood this as a screen-observation command. Observation arrives in Step 7.",
}


async def handle_message(conv_id: int | None, text: str, emit) -> int:
    if conv_id is None:
        conv_id = await convs.create_conversation(text[:40])
    await convs.add_message(conv_id, "user", text)

    async with LLM_LOCK:
        t0 = time.perf_counter()
        try:
            await emit({"type": "status", "text": "Thinking..."})

            macro = control.parse(text)
            if macro:
                intent, risk, source = "computer_use", 1, "rule"
                await convs.log_run("intent_router", "rules", source, 0, 0, True)
            elif is_screen_question(text):
                intent, risk, source = "screen_question", 0, "rule"
                await convs.log_run("intent_router", "rules", source, 0, 0, True)
            else:
                intent_obj, st = await route(text)
                intent, risk, source = intent_obj.intent, intent_obj.risk, st["source"]
                await convs.log_run("intent_router", "rules" if source == "rule" else "fast",
                                    source, st.get("chat_s", 0), st.get("tokens", 0), True)
            await emit({"type": "route", "intent": intent, "risk": risk, "source": source})

            if macro:
                reply, model_name = await control.run(*macro), None
                await emit({"type": "token", "text": reply})
            elif intent == "screen_question":
                model_name = resolve("reason")["name"]
                await emit({"type": "status", "text": "Looking at your screen (about 30 seconds)..."})
                parts = []
                async for chunk in describe_screen(text):
                    parts.append(chunk)
                    await emit({"type": "token", "text": chunk})
                reply = "".join(parts)
            elif intent in NOT_BUILT:
                reply, model_name = NOT_BUILT[intent], None
                await emit({"type": "token", "text": reply})
            else:
                loaded = await manager.loaded_models()
                if intent == "coding" or resolve("reason")["name"] in loaded:
                    logical = "reason"           # coding, or Qwen is already loaded: stay on it
                else:
                    logical = "fast"
                model_name = resolve(logical)["name"]
                if model_name not in loaded:
                    await emit({"type": "status", "text": "Loading the model (about 10 seconds)..."})
                history = await convs.recent_messages(conv_id, limit=8)
                messages = [{"role": "system", "content": CHAT_PROMPT}] + history
                parts = []
                async for chunk in stream_chat(logical, messages):
                    parts.append(chunk)
                    await emit({"type": "token", "text": chunk})
                reply = "".join(parts)

            seconds = round(time.perf_counter() - t0, 2)
            await convs.add_message(conv_id, "assistant", reply, intent, model_name, seconds)
            await emit({"type": "done", "conversation_id": conv_id, "seconds": seconds})
        except (ResourceError, ModelOutputError) as e:
            await emit({"type": "error", "text": str(e)})
        except Exception as e:
            await emit({"type": "error", "text": f"{type(e).__name__}: {e}"})
    return conv_id