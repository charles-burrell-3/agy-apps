"""Unit tests for persistent track generation history."""

from __future__ import annotations

from pathlib import Path

import pytest

from local_itunes_tools.history import (
    GenerationHistory,
    default_history_path,
    format_local_timestamp,
)


def test_default_history_path_respects_env_override(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    custom = tmp_path / "custom_history.json"
    monkeypatch.setenv("LOCAL_ITUNES_TOOLS_HISTORY_PATH", str(custom))
    assert default_history_path() == custom

    monkeypatch.delenv("LOCAL_ITUNES_TOOLS_HISTORY_PATH", raising=False)
    assert default_history_path().name == "history.json"


def test_history_records_persists_reloads_and_clears(tmp_path: Path) -> None:
    path = tmp_path / "nested" / "history.json"
    history = GenerationHistory(path)
    assert history.get_used_track_ids("Workout") == frozenset()

    added = history.record_tracks("Workout", ["ID1", "ID2", "", "ID1"])
    assert added == 2
    assert history.record_tracks("Workout", ["ID2", "ID3"]) == 1
    assert history.record_tracks("", ["ID9"]) == 0
    assert history.record_tracks("Workout", []) == 0

    reloaded = GenerationHistory(path)
    assert reloaded.get_used_track_ids("Workout") == frozenset({"ID1", "ID2", "ID3"})

    assert reloaded.clear_grouping("Workout") is True
    assert reloaded.clear_grouping("Workout") is False
    assert reloaded.get_used_track_ids("Workout") == frozenset()

    reloaded.record_tracks("A", ["T1"])
    reloaded.record_tracks("B", ["T2"])
    reloaded.clear_all()
    assert GenerationHistory(path).get_used_track_ids("A") == frozenset()
    assert GenerationHistory(path).get_used_track_ids("B") == frozenset()


def test_history_tolerates_corrupt_or_unexpected_json(tmp_path: Path) -> None:
    path = tmp_path / "history.json"
    path.write_text("{not valid json", encoding="utf-8")
    assert GenerationHistory(path).get_used_track_ids("Any") == frozenset()

    path.write_text("[]", encoding="utf-8")
    assert GenerationHistory(path).get_used_track_ids("Any") == frozenset()

    path.write_text('{"groupings": "bad"}', encoding="utf-8")
    assert GenerationHistory(path).get_used_track_ids("Any") == frozenset()

    path.write_text(
        '{"groupings": {"Bad": "not-a-dict", "Good": {"used_track_ids": ["T1", 123, ""]}}, '
        '"runs": ["bad", {"run_id": "missing-fields"}]}',
        encoding="utf-8",
    )
    assert GenerationHistory(path).get_used_track_ids("Good") == frozenset({"T1"})


def test_history_records_appends_and_orders_runs_per_grouping(tmp_path: Path) -> None:
    path = tmp_path / "history.json"
    history = GenerationHistory(path)

    run1 = history.record_run(
        grouping="Workout",
        folder_name="Temp Workouts",
        prefix="Run",
        playlist_names=["Run-1", "Run-2"],
        track_ids=["T1", "T2", "T3"],
        zero_pad=False,
        timestamp="2026-12-25T10:00:00+00:00",
    )
    assert run1.created_at == "2026-12-25T10:00:00+00:00"
    assert run1.updated_at == "2026-12-25T10:00:00+00:00"
    assert run1.playlist_count == 2
    assert run1.track_count == 3

    run2 = history.record_run(
        grouping="Chill",
        folder_name="Temp Chill",
        prefix="Chill",
        playlist_names=["Chill-1"],
        track_ids=["C1"],
        timestamp="2026-12-25T11:00:00+00:00",
    )

    updated_run1 = history.append_to_run(
        run1.run_id,
        playlist_names=["Run-3", "Run-4"],
        track_ids=["T3", "T4", "T5"],
        timestamp="2026-12-25T12:30:00+00:00",
    )
    assert updated_run1.created_at == "2026-12-25T10:00:00+00:00"
    assert updated_run1.updated_at == "2026-12-25T12:30:00+00:00"
    assert updated_run1.playlist_names == ("Run-1", "Run-2", "Run-3", "Run-4")
    assert updated_run1.track_ids == ("T1", "T2", "T3", "T4", "T5")

    with pytest.raises(KeyError):
        history.append_to_run("nonexistent", playlist_names=["X-1"], track_ids=["X1"])

    reloaded = GenerationHistory(path)
    assert reloaded.get_run(run1.run_id) == updated_run1
    assert [r.run_id for r in reloaded.get_all_runs()] == [run1.run_id, run2.run_id]
    assert [r.run_id for r in reloaded.get_runs_for_grouping("Workout")] == [run1.run_id]
    assert reloaded.get_used_track_ids("Workout") == frozenset({"T1", "T2", "T3", "T4", "T5"})

    assert reloaded.clear_grouping("Workout") is True
    assert reloaded.get_runs_for_grouping("Workout") == []
    assert [r.run_id for r in reloaded.get_runs_for_grouping("Chill")] == [run2.run_id]


def test_format_local_timestamp_handles_utc_naive_empty_and_invalid() -> None:
    formatted_utc = format_local_timestamp("2026-12-25T12:00:00+00:00")
    assert len(formatted_utc) == 19
    assert formatted_utc[4] == "-" and formatted_utc[13] == ":"
    assert len(format_local_timestamp("2026-12-25T12:00:00")) == 19
    assert format_local_timestamp("") == ""
    assert format_local_timestamp("not-a-timestamp") == "not-a-timestamp"
