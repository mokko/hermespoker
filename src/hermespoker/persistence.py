"""JSON file persistence for poker game state."""

from __future__ import annotations

import json
import os
from pathlib import Path

from .game import GameState

DEFAULT_SAVE = Path.home() / ".hermespoker.json"

# Override via env var (allows separate games per Hermes profile)
if (env_save := os.environ.get("POKER_SAVE")):
    DEFAULT_SAVE = Path(env_save)


def save(state: GameState, path: Path | str = DEFAULT_SAVE) -> None:
    path = Path(path)
    path.write_text(json.dumps(state.to_dict(), indent=2))


def load(path: Path | str = DEFAULT_SAVE) -> GameState | None:
    path = Path(path)
    if not path.exists():
        return None
    return GameState.from_dict(json.loads(path.read_text()))


def delete(path: Path | str = DEFAULT_SAVE) -> None:
    path = Path(path)
    if path.exists():
        path.unlink()
