import json
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import List, Optional

from appdirs import user_config_dir

APP_NAME = "BatchRemuxTool"


@dataclass
class Config:
    source: Optional[str] = None
    destination: Optional[str] = None
    eac3to_path: Optional[str] = None
    log_folder: Optional[str] = None
    log_basename: str = "eac3to_log"
    adv_custom_flags: str = ""
    recent_sources: List[str] = None
    recent_destinations: List[str] = None

    @staticmethod
    def path() -> Path:
        d = Path(user_config_dir(APP_NAME))
        d.mkdir(parents=True, exist_ok=True)
        return d / "config.json"

    @classmethod
    def load(cls) -> "Config":
        p = cls.path()
        if not p.exists():
            return cls(recent_sources=[], recent_destinations=[])
        with p.open("r", encoding="utf-8") as f:
            data = json.load(f)
        return cls(
            source=data.get("source"),
            destination=data.get("destination"),
            eac3to_path=data.get("eac3to_path"),
            log_folder=data.get("log_folder"),
            log_basename=data.get("log_basename", "eac3to_log"),
            adv_custom_flags=data.get("adv_custom_flags", ""),
            recent_sources=data.get("recent_sources", []),
            recent_destinations=data.get("recent_destinations", []),
        )

    def save(self) -> None:
        p = self.path()
        with p.open("w", encoding="utf-8") as f:
            json.dump(asdict(self), f, indent=2, ensure_ascii=False)
