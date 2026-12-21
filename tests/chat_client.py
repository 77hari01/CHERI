import asyncio
import json

import websockets


async def main():
    conv_id = None
    async with websockets.connect("ws://127.0.0.1:8765/ws?token=dev-token") as ws:
        while True:
            text = await asyncio.to_thread(input, "\nYou: ")
            if text.strip().lower() in ("exit", "quit"):
                break
            await ws.send(json.dumps({"type": "chat", "conversation_id": conv_id, "text": text}))
            print("CHERI: ", end="", flush=True)
            while True:
                e = json.loads(await ws.recv())
                if e["type"] == "token":
                    print(e["text"], end="", flush=True)
                elif e["type"] == "route":
                    print(f"[{e['intent']}, risk {e['risk']}, via {e['source']}] ", end="", flush=True)
                elif e["type"] == "status":
                    print(f"({e['text']}) ", end="", flush=True)
                elif e["type"] == "error":
                    print("\nERROR:", e["text"])
                    break
                elif e["type"] == "done":
                    conv_id = e["conversation_id"]
                    print(f"\n[{e['seconds']} s]")
                    break

asyncio.run(main())