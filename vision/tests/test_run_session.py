from pathlib import Path
from unittest.mock import MagicMock

import pipeline.run_session as run_session
from gaze.icatcher_adapter import GazeSample


def test_process_wires_gaze_and_object_tracking_into_dashboard_call(monkeypatch, tmp_path):
    fake_paths = MagicMock(eye_video=tmp_path / "eye.mp4", scene_video=tmp_path / "scene.mp4")
    monkeypatch.setattr(run_session, "paths_for", lambda session_id: fake_paths)
    monkeypatch.setattr(
        run_session,
        "run_icatcher",
        lambda video, timestamps_path=None: [GazeSample(time_seconds=0.0, label="left", confidence=0.9)],
    )
    monkeypatch.setattr(run_session, "track_object", lambda video, template, timestamps_path=None: [])

    fake_client = MagicMock()
    monkeypatch.setattr(run_session, "DashboardClient", lambda: fake_client)

    run_session.process("session123", Path("template.jpg"))

    fake_client.login.assert_called_once()
    assert fake_client.finish_session.called
    args, _ = fake_client.finish_session.call_args
    assert args[0] == "session123"


def test_process_passes_tracking_percentage_to_dashboard(monkeypatch, tmp_path):
    fake_paths = MagicMock(eye_video=tmp_path / "eye.mp4", scene_video=tmp_path / "scene.mp4")
    monkeypatch.setattr(run_session, "paths_for", lambda session_id: fake_paths)
    monkeypatch.setattr(
        run_session,
        "run_icatcher",
        lambda video, timestamps_path=None: [
            GazeSample(time_seconds=0.0, label="left", confidence=0.9),
            GazeSample(time_seconds=1.0, label="right", confidence=0.9),
        ],
    )
    # object_position_fn always returns 0.0 (default, no object samples), so
    # neither point lands on either side -> 0% by the same-side criterion.
    monkeypatch.setattr(run_session, "track_object", lambda video, template, timestamps_path=None: [])

    fake_client = MagicMock()
    monkeypatch.setattr(run_session, "DashboardClient", lambda: fake_client)

    run_session.process("session123", Path("template.jpg"))

    _, kwargs = fake_client.finish_session.call_args
    assert kwargs["tracking_accuracy"] == 0.0


def test_process_passes_none_tracking_percentage_when_no_points(monkeypatch, tmp_path):
    fake_paths = MagicMock(eye_video=tmp_path / "eye.mp4", scene_video=tmp_path / "scene.mp4")
    monkeypatch.setattr(run_session, "paths_for", lambda session_id: fake_paths)
    monkeypatch.setattr(run_session, "run_icatcher", lambda video, timestamps_path=None: [])
    monkeypatch.setattr(run_session, "track_object", lambda video, template, timestamps_path=None: [])

    fake_client = MagicMock()
    monkeypatch.setattr(run_session, "DashboardClient", lambda: fake_client)

    run_session.process("session123", Path("template.jpg"))

    _, kwargs = fake_client.finish_session.call_args
    assert kwargs["tracking_accuracy"] is None


def test_process_reports_zero_duration_when_no_points_found(monkeypatch, tmp_path):
    fake_paths = MagicMock(eye_video=tmp_path / "eye.mp4", scene_video=tmp_path / "scene.mp4")
    monkeypatch.setattr(run_session, "paths_for", lambda session_id: fake_paths)
    monkeypatch.setattr(run_session, "run_icatcher", lambda video, timestamps_path=None: [])
    monkeypatch.setattr(run_session, "track_object", lambda video, template, timestamps_path=None: [])

    fake_client = MagicMock()
    monkeypatch.setattr(run_session, "DashboardClient", lambda: fake_client)

    run_session.process("session123", Path("template.jpg"))

    _, kwargs = fake_client.finish_session.call_args
    args, _ = fake_client.finish_session.call_args
    assert args[1] == 0


def test_record_until_stopped_starts_and_stops_the_recorder(monkeypatch, tmp_path):
    fake_recorder = MagicMock()
    monkeypatch.setattr(run_session, "SessionRecorder", lambda session_id, eye_url, scene_url: fake_recorder)

    stop_flag = tmp_path / ".stop"
    # start() is non-blocking in the real recorder (spawns threads and
    # returns immediately) — simulate the flag appearing right after, so the
    # polling loop's first check already sees it.
    fake_recorder.start.side_effect = lambda: stop_flag.write_text("")

    run_session.record_until_stopped(
        "session123", "http://eye", "http://scene", stop_flag, poll_interval_seconds=0.01
    )

    fake_recorder.start.assert_called_once()
    fake_recorder.stop.assert_called_once()


def test_record_until_stopped_waits_for_the_flag_file(monkeypatch, tmp_path):
    fake_recorder = MagicMock()
    monkeypatch.setattr(run_session, "SessionRecorder", lambda session_id, eye_url, scene_url: fake_recorder)

    stop_flag = tmp_path / ".stop"
    assert not stop_flag.exists()

    calls = []

    def fake_sleep(seconds):
        calls.append(seconds)
        if len(calls) >= 3:
            stop_flag.write_text("")

    monkeypatch.setattr(run_session.time, "sleep", fake_sleep)

    run_session.record_until_stopped(
        "session123", "http://eye", "http://scene", stop_flag, poll_interval_seconds=0.01
    )

    assert len(calls) == 3
    fake_recorder.stop.assert_called_once()


def test_record_until_stopped_stops_the_recorder_even_if_something_raises(monkeypatch, tmp_path):
    fake_recorder = MagicMock()
    monkeypatch.setattr(run_session, "SessionRecorder", lambda session_id, eye_url, scene_url: fake_recorder)

    stop_flag = tmp_path / "unreachable" / ".stop"  # .exists() never raises, but keep this realistic
    monkeypatch.setattr(run_session.time, "sleep", MagicMock(side_effect=RuntimeError("boom")))

    try:
        run_session.record_until_stopped(
            "session123", "http://eye", "http://scene", stop_flag, poll_interval_seconds=0.01
        )
    except RuntimeError:
        pass

    fake_recorder.stop.assert_called_once()
