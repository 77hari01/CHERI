from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel

from backend.core.model_gateway import structured

PROMPTS = Path(__file__).parent / "prompts"


@dataclass
class AgentSpec:
    name: str
    model: str                # logical model name from models.yaml
    prompt_file: str
    output: type[BaseModel]
    think: bool = False
    num_predict: int = 200

    def system_prompt(self) -> str:
        return (PROMPTS / self.prompt_file).read_text(encoding="utf-8")


async def run_agent(spec: AgentSpec, user_text: str, images: list | None = None):
    return await structured(spec.model, spec.system_prompt(), user_text, spec.output,
                            images=images, think=spec.think, num_predict=spec.num_predict)