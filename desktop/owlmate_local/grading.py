"""Deterministic grading. No AI here: answers are compared with the answer key."""

from __future__ import annotations

from typing import Any

from .qbank import OBJECTIVE_TYPES


class NotGradable(ValueError):
    """The question type needs AI grading (Phase 3), or the answer isn't one of the options."""


def grade(question: dict[str, Any], chosen: str) -> bool:
    if question["type"] not in OBJECTIVE_TYPES:
        raise NotGradable("Written answers are marked by the student after seeing the model answer")
    keys = {o["key"] for o in question.get("options", [])}
    choice = chosen.strip().upper()
    if choice not in keys:
        raise NotGradable(f"{chosen!r} is not one of the options {sorted(keys)}")
    return choice == question["correct_answer"].strip().upper()
