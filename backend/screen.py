"""On-demand screenshot, described by Qwen vision. Nothing is saved to disk."""
import asyncio, ctypes, io, re, time

import mss
from PIL import Image

from backend.core.model_gateway import stream_chat

MAX_SIDE = 768

try:  # capture real pixels when Windows display scaling is on
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except (AttributeError, OSError):
    pass

SCREEN_RE = re.compile(
    r"\b(what(?:'s|’s| is| do you see)\b.*\bon (?:my|the) screen"
    r"|(?:describe|read|look at|see) (?:my|the) screen)\b", re.I)

def is_screen_question(text: str) -> bool:
    return bool(SCREEN_RE.search(text))

def capture() -> bytes:
    with mss.MSS() as sct:
        shot = sct.grab(sct.monitors[1])  # primary monitor
    img = Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")
    img.thumbnail((MAX_SIDE, MAX_SIDE), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()

async def describe_screen(question: str = "What is on my screen?"):
    image = await asyncio.to_thread(capture)  # capture before the slow load
    prompt = (
        f"{question}\n"
        "Describe the main window, not the CHERI Chat pop-up. "
        "Answer in plain text using exactly these four lines:\n"
        "App: the program in front\n"
        "Page or file: its title\n"
        "What is happening: 2 sentences about the content\n"
        "Next step: 1 sentence on what I could do\n"
        "If you can't read something, say so. Don't guess."
    )
    messages = [{"role": "user", "content": prompt, "images": [image]}]
    async for chunk in stream_chat("reason", messages, temperature=0.2, num_predict=200):
        yield chunk

async def main():
    print("Switch to the window you want read...")
    await asyncio.sleep(3)
    start = time.perf_counter()
    async for piece in describe_screen():
        print(piece, end="", flush=True)
    print(f"\n[{time.perf_counter() - start:.1f} s]")

if __name__ == "__main__":
    asyncio.run(main())