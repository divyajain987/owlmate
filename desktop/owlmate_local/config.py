"""Where things live. Every path can be overridden with an environment variable."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

DESKTOP_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = DESKTOP_DIR.parent


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    schema_path: Path
    db_path: Path
    backup_dir: Path
    web_dir: Path

    @classmethod
    def from_env(cls) -> "Settings":
        var_dir = Path(os.environ.get("OWLMATE_VAR_DIR", DESKTOP_DIR / "var"))
        data_dir = Path(os.environ.get("OWLMATE_DATA_DIR", REPO_DIR / "data"))
        return cls(
            data_dir=data_dir,
            schema_path=Path(
                os.environ.get("OWLMATE_SCHEMA", data_dir / "schemas" / "question.schema.json")
            ),
            db_path=Path(os.environ.get("OWLMATE_DB", var_dir / "owlmate.db")),
            backup_dir=Path(os.environ.get("OWLMATE_BACKUP_DIR", var_dir / "backups")),
            web_dir=DESKTOP_DIR / "web",
        )
