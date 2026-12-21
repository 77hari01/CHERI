from typing import Literal

from pydantic import BaseModel


class Intent(BaseModel):
    evidence: str                       # one short sentence, written first
    intent: Literal["chat", "memory_query", "note", "task", "computer_use",
                    "coding", "observation_control", "other"]
    needs_screen: bool
    needs_memory: bool
    risk: Literal[0, 1, 2, 3]