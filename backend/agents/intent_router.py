from backend.agents.base import AgentSpec, run_agent
from backend.agents.rules import rule_route
from backend.agents.schemas import Intent


def make_router(model: str = "fast") -> AgentSpec:
    return AgentSpec("intent_router", model, "intent_router.md", Intent)


async def route(text: str, model: str = "fast", use_rules: bool = True):
    if use_rules:
        hit = rule_route(text)
        if hit:
            return hit, {"swap_s": 0, "chat_s": 0, "tokens": 0, "source": "rule"}
    obj, st = await run_agent(make_router(model), text)
    st["source"] = "llm"
    return obj, st