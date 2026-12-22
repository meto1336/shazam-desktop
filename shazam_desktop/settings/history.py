"""The last few recognized tracks, kept as a small JSON file."""

from __future__ import annotations

import json
import logging
import os
from dataclasses import asdict
from pathlib import Path

from shazam_desktop.recognition.models import Track

log = logging.getLogger(__name__)

MAX_TRACKS = 10


class HistoryStore:
    """Newest first; recognizing a listed song again moves it to the top."""

    def __init__(self, path: Path) -> None:
        self._path = path
        self._tracks = self._load()

    @property
    def tracks(self) -> tuple[Track, ...]:
        return tuple(self._tracks)

    def add(self, track: Track) -> None:
        if track.title is None and track.artist is None:
            return
        others = [
            old for old in self._tracks if (old.title, old.artist) != (track.title, track.artist)
        ]
        self._tracks = [track, *others][:MAX_TRACKS]
        self._persist()

    def clear(self) -> None:
        self._tracks = []
        self._persist()

    def _persist(self) -> None:
        try:
            self._save()
        except OSError:
            log.warning("Could not save the history", exc_info=True)

    def _load(self) -> list[Track]:
        try:
            raw = json.loads(self._path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return []
        except (OSError, ValueError) as exc:
            log.warning("Ignoring unreadable history %s: %s", self._path, exc)
            return []
        if not isinstance(raw, list):
            return []
        tracks = []
        for item in raw:
            if not isinstance(item, dict):
                continue
            title, artist, cover = (
                value if isinstance(value := item.get(key), str) else None
                for key in ("title", "artist", "cover_url")
            )
            if title is not None or artist is not None:
                tracks.append(Track(title, artist, cover))
        return tracks[:MAX_TRACKS]

    def _save(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self._path.with_suffix(".tmp")
        payload = [asdict(track) for track in self._tracks]
        temporary.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        os.replace(temporary, self._path)
