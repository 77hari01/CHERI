import asyncio
import sys

from pydantic import BaseModel

from backend.core.model_gateway import client, prepare_image, structured


class Answer(BaseModel):
    answer: str


async def loaded():
    return [m.model for m in (await client.ps()).models]


async def main():
    image = sys.argv[1] if len(sys.argv) > 1 else None

    print("== Text and swap test ==")
    for logical in ["fast", "reason", "fast", "reason"]:
        obj, st = await structured(logical, "Answer in one short sentence.",
                                   "What is the capital of France?", Answer)
        print(logical, "->", obj.answer, st)

    if image:
        print("\n== Image test: name the application ==")
        for logical in ["fast", "reason"]:
            for edge in (512, 768, 1024):
                obj, st = await structured(
                    logical,
                    "You read screenshots. Name the application window that is in front.",
                    "Which application is in front, and what file or page is open?",
                    Answer, images=[prepare_image(image, edge)])
                print(f"{logical} @{edge}px -> {obj.answer} {st}")
            print("loaded:", await loaded())


asyncio.run(main())