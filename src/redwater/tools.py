"""Mock tools. Red Water never connects to real company systems (CLAUDE.md rule 9)."""

from __future__ import annotations

import itertools
from typing import Any


class MockTaskTool:
    """In-memory task tracker with undo."""

    name = "create_task"

    def __init__(self) -> None:
        self.tasks: dict[int, str] = {}
        self._ids = itertools.count(1)

    def execute(self, args: dict[str, Any]) -> int:
        task_id = next(self._ids)
        self.tasks[task_id] = str(args["title"])
        return task_id  # undo token

    def undo(self, token: Any) -> None:
        self.tasks.pop(int(token), None)
