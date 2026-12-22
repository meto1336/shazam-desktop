"""History keeps the ten newest songs and survives a restart."""

from __future__ import annotations

from pathlib import Path

from shazam_desktop.recognition.models import Track
from shazam_desktop.settings.history import HistoryStore


def test_keeps_the_ten_newest_across_restarts(tmp_path: Path) -> None:
    store = HistoryStore(tmp_path / "history.json")
    for number in range(12):
        store.add(Track(f"song {number}", "artist", None))
    titles = [track.title for track in HistoryStore(tmp_path / "history.json").tracks]
    assert titles == [f"song {number}" for number in range(11, 1, -1)]


def test_a_repeat_moves_to_the_top(tmp_path: Path) -> None:
    store = HistoryStore(tmp_path / "history.json")
    for title in ("a", "b", "a"):
        store.add(Track(title, "artist", None))
    assert [track.title for track in store.tracks] == ["a", "b"]


def test_a_damaged_file_is_ignored(tmp_path: Path) -> None:
    (tmp_path / "history.json").write_text("{nonsense", encoding="utf-8")
    assert HistoryStore(tmp_path / "history.json").tracks == ()


def test_clear_survives_a_restart(tmp_path: Path) -> None:
    store = HistoryStore(tmp_path / "history.json")
    store.add(Track("song", "artist", None))
    store.clear()
    assert store.tracks == ()
    assert HistoryStore(tmp_path / "history.json").tracks == ()
