"""Persistence: a single JSON file, written atomically.

No database (per the brief). The file is human-readable and easy to back up or edit
by hand. Location resolution order:
    1. explicit ``path`` argument
    2. ``$ALARMCLOCK_FILE``
    3. ``${XDG_CONFIG_HOME:-~/.config}/alarmclock/alarms.json``
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from .models import Alarm

SCHEMA_VERSION = 1


def default_path() -> str:
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(str(Path.home()), ".config")
    return os.path.join(base, "alarmclock", "alarms.json")


def resolve_path(path: str = None) -> str:
    """Resolve the store path without loading it (explicit > env > default)."""
    return path or os.environ.get("ALARMCLOCK_FILE") or default_path()


def config_dir(path: str = None) -> str:
    """Directory holding the store, ringtone, log and PID file."""
    return os.path.dirname(resolve_path(path)) or "."


class StoreError(Exception):
    pass


class Store:
    def __init__(self, path: str = None):
        self.path = resolve_path(path)
        self.next_id = 1
        self.alarms = []
        self.load()

    # -- persistence ------------------------------------------------------- #
    def load(self) -> None:
        self.alarms = []
        self.next_id = 1
        if not os.path.exists(self.path):
            return
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except (json.JSONDecodeError, OSError) as e:
            raise StoreError(f"could not read alarm store at {self.path}: {e}")
        self.next_id = int(data.get("next_id", 1))
        self.alarms = [Alarm.from_dict(a) for a in data.get("alarms", [])]

    def save(self) -> None:
        directory = os.path.dirname(self.path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        payload = {
            "version": SCHEMA_VERSION,
            "next_id": self.next_id,
            "alarms": [a.to_dict() for a in self.alarms],
        }
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, self.path)  # atomic on POSIX and Windows

    # -- CRUD -------------------------------------------------------------- #
    def add(self, alarm: Alarm) -> Alarm:
        alarm.id = self.next_id
        self.next_id += 1
        self.alarms.append(alarm)
        return alarm

    def get(self, alarm_id: int):
        for a in self.alarms:
            if a.id == alarm_id:
                return a
        return None

    def remove(self, alarm_id: int) -> bool:
        before = len(self.alarms)
        self.alarms = [a for a in self.alarms if a.id != alarm_id]
        return len(self.alarms) != before

    def __len__(self) -> int:
        return len(self.alarms)
