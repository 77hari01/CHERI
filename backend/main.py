from fastapi import FastAPI

app = FastAPI(title="CHERI")

@app.get("/health")
async def health():
    return {"status": "ok"}