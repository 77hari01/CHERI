import asyncio
import json
import time
from pathlib import Path

from backend.agents.intent_router import route

CASES = [json.loads(l) for l in
         Path("tests/golden/intent.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]


async def run(label: str, model: str, use_rules: bool):
    right, wrong, times, by_rule, rule_wrong = 0, [], [], 0, 0
    for c in CASES:
        t0 = time.perf_counter()
        try:
            obj, st = await route(c["text"], model, use_rules)
            got, src = obj.intent, st["source"]
        except Exception as e:
            got, src = f"ERROR {type(e).__name__}", "llm"
        times.append(time.perf_counter() - t0)
        if src == "rule":
            by_rule += 1
            rule_wrong += got != c["intent"]
        if got == c["intent"]:
            right += 1
        else:
            wrong.append((c["text"], c["intent"], got, src))
    print(f"\n== {label}: {right}/{len(CASES)} correct, average {sum(times)/len(times):.1f} s per call, "
          f"{by_rule} handled by rules ({rule_wrong} rule errors) ==")
    for text, want, got, src in wrong:
        print(f"  WRONG [{src}]: {text!r}  expected={want}  got={got}")


async def main():
    await run("Gemma + rules", "fast", True)
    await run("Gemma only", "fast", False)

asyncio.run(main())