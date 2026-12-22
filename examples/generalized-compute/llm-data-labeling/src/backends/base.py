"""The small interface every inference backend implements."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass
class Generation:
    text: str
    prompt_tokens: int
    output_tokens: int


class Backend(Protocol):
    # The longest prompt (in tokens) the engine accepts, or None if it has no fixed limit.
    prompt_token_limit: int | None

    def generate(self, conversations: list[list[dict]], json_schema: dict | None) -> list[Generation]:
        """Run one batch of chat conversations and return one Generation per conversation.

        If `json_schema` is given and the backend supports it, output is constrained to it.
        """
        ...

    def count_prompt_tokens(self, conversation: list[dict]) -> int:
        """Number of tokens the conversation takes up as a prompt."""
        ...
