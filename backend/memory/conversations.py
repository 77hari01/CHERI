from backend.memory.database import get_db


async def create_conversation(title: str) -> int:
    async with get_db() as db:
        cur = await db.execute("INSERT INTO conversations(title) VALUES (?)", (title,))
        await db.commit()
        return cur.lastrowid


async def add_message(conv_id: int, role: str, content: str, intent=None, model=None, latency_s=None):
    async with get_db() as db:
        await db.execute(
            "INSERT INTO messages(conversation_id, role, content, intent, model, latency_s) "
            "VALUES (?,?,?,?,?,?)", (conv_id, role, content, intent, model, latency_s))
        await db.execute("UPDATE conversations SET updated_at=CURRENT_TIMESTAMP WHERE id=?", (conv_id,))
        await db.commit()


async def recent_messages(conv_id: int, limit: int = 8) -> list[dict]:
    async with get_db() as db:
        rows = await db.execute_fetchall(
            "SELECT role, content FROM messages WHERE conversation_id=? ORDER BY id DESC LIMIT ?",
            (conv_id, limit))
    return [{"role": r["role"], "content": r["content"]} for r in reversed(rows)]


async def list_conversations() -> list[dict]:
    async with get_db() as db:
        rows = await db.execute_fetchall(
            "SELECT id, title, updated_at FROM conversations ORDER BY updated_at DESC LIMIT 50")
    return [dict(r) for r in rows]


async def get_messages(conv_id: int) -> list[dict]:
    async with get_db() as db:
        rows = await db.execute_fetchall(
            "SELECT role, content, intent, model, created_at FROM messages "
            "WHERE conversation_id=? ORDER BY id", (conv_id,))
    return [dict(r) for r in rows]


async def log_run(agent: str, model: str, source: str, seconds: float, tokens: int, ok: bool):
    async with get_db() as db:
        await db.execute(
            "INSERT INTO agent_runs(agent, model, source, seconds, tokens, ok) VALUES (?,?,?,?,?,?)",
            (agent, model, source, seconds, tokens, int(ok)))
        await db.commit()