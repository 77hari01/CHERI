import asyncio
import io
import time
from pathlib import Path

import ollama
import psutil
import yaml
from PIL import Image
from pydantic import BaseModel, ValidationError

CFG = yaml.safe_load(
    (Path(__file__).resolve().parents[2] / "config" / "models.yaml").read_text(encoding="utf-8")
)
client = ollama.AsyncClient()

RAM_MARGIN_GB = CFG.get("ollama", {}).get("ram_margin_gb", 1.0)


class ModelOutputError(Exception):
    pass


class ResourceError(Exception):
    pass


def resolve(logical: str) -> dict:
    spec = CFG["models"][logical]
    while "use" in spec:
        spec = CFG["models"][spec["use"]]
    return spec


def prepare_image(path: str, max_edge: int = 768) -> bytes:
    """Shrink a screenshot so the vision model has far fewer image tokens."""
    img = Image.open(path).convert("RGB")
    img.thumbnail((max_edge, max_edge))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=85)
    return buf.getvalue()


class ModelManager:
    """Only one model is loaded at a time, including models loaded outside CHERI."""

    def __init__(self):
        self.resident: str | None = None

    async def loaded_models(self) -> list[str]:
        ps = await client.ps()
        return [m.model for m in ps.models]

    async def unload_all_except(self, keep: str | None = None):
        for m in await self.loaded_models():
            if m != keep:
                await client.generate(model=m, keep_alive=0)

    async def ensure(self, logical: str) -> dict:
        spec = resolve(logical)
        name = spec["name"]

        running = await self.loaded_models()
        if name in running:
            await self.unload_all_except(keep=name)
            self.resident = name
            return spec

        await self.unload_all_except(keep=None)
        self.resident = None
        await asyncio.sleep(1)

        free_gb = psutil.virtual_memory().available / 1e9
        need_gb = spec["est_ram_gb"] + RAM_MARGIN_GB
        if free_gb < need_gb:
            msg = (f"Only {free_gb:.1f} GB free; need about {need_gb:.1f} GB. "
                   f"Close some apps and try again.")
            if CFG["ollama"].get("ram_check", "enforce") == "enforce":
                raise ResourceError(msg)
            print("WARNING:", msg)

        await client.generate(model=name, keep_alive=CFG["ollama"]["keep_alive"])
        self.resident = name
        return spec


manager = ModelManager()


async def structured(logical: str, system: str, user: str, out: type[BaseModel],
                     images: list | None = None, think: bool = False,
                     retries: int = 2, **opts):
    t_swap = time.perf_counter()
    spec = await manager.ensure(logical)
    swap_s = round(time.perf_counter() - t_swap, 2)

    user_msg = {"role": "user", "content": user}
    if images:
        user_msg["images"] = images
    msgs = [{"role": "system", "content": system}, user_msg]
    options = {"temperature": 0, "num_ctx": spec["num_ctx"], "num_predict": 300, **opts}
    last_err = None
    for _ in range(retries + 1):
        t0 = time.perf_counter()
        try:
            r = await client.chat(model=spec["name"], messages=msgs,
                                  format=out.model_json_schema(), think=think, options=options)
        except ollama.ResponseError as e:
            if "think" in str(e).lower():
                r = await client.chat(model=spec["name"], messages=msgs,
                                      format=out.model_json_schema(), options=options)
            else:
                raise
        try:
            obj = out.model_validate_json(r.message.content)
            stats = {"swap_s": swap_s,
                     "chat_s": round(time.perf_counter() - t0, 2),
                     "tokens": r.eval_count}
            return obj, stats
        except ValidationError as e:
            last_err = e
            msgs.append({"role": "user",
                         "content": f"Invalid JSON for the schema: {e.errors()[:2]}. Reply again."})
    raise ModelOutputError(str(last_err))

async def stream_chat(logical: str, messages: list[dict], think: bool = False, **opts):
    """Yield text chunks as the model produces them."""
    spec = await manager.ensure(logical)
    options = {"temperature": 0.3, "num_ctx": spec["num_ctx"], "num_predict": 500, **opts}
    try:
        stream = await client.chat(model=spec["name"], messages=messages,
                                   stream=True, think=think, options=options)
        async for part in stream:
            if part.message.content:
                yield part.message.content
    except ollama.ResponseError as e:
        if "think" not in str(e).lower():
            raise
        stream = await client.chat(model=spec["name"], messages=messages,
                                   stream=True, options=options)      # model without think flag
        async for part in stream:
            if part.message.content:
                yield part.message.content