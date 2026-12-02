from pathlib import Path
from unittest.mock import MagicMock

import pytest

import pipeline.gaze_projection as gaze_projection
from gaze.iris_tracker import IrisSample
from mapping.target_zone import ObjectSample


def test_wires_iris_tracking_object_tracking_and_calibration_together(monkeypatch, tmp_path):
    fake_paths = MagicMock(eye_video=tmp_path / "eye.mp4", scene_video=tmp_path / "scene.mp4")
    monkeypatch.setattr(gaze_projection, "paths_for", lambda session_id: fake_paths)

    object_samples = [
        ObjectSample(time_seconds=0.0, position=-1.0),
        ObjectSample(time_seconds=1.0, position=1.0),
    ]
    monkeypatch.setattr(
        gaze_projection, "track_object", lambda video, template, timestamps_path=None: object_samples
    )

    iris_samples = [
        IrisSample(time_seconds=0.0, offset=-0.5),
        IrisSample(time_seconds=1.0, offset=0.5),
    ]
    monkeypatch.setattr(gaze_projection, "track_iris", lambda video, timestamps_path=None: iris_samples)

    points = gaze_projection.build_projected_tracking_points("session123", Path("template.jpg"))

    assert [p.time_seconds for p in points] == [0.0, 1.0]
    assert [p.object_position for p in points] == [-1.0, 1.0]
    # offsets -0.5/0.5 line up exactly with object positions -1/1 => slope 2, intercept 0
    assert points[0].eye_position == pytest.approx(-1.0)
    assert points[1].eye_position == pytest.approx(1.0)


def test_returns_empty_list_when_no_iris_samples(monkeypatch, tmp_path):
    fake_paths = MagicMock(eye_video=tmp_path / "eye.mp4", scene_video=tmp_path / "scene.mp4")
    monkeypatch.setattr(gaze_projection, "paths_for", lambda session_id: fake_paths)
    monkeypatch.setattr(gaze_projection, "track_object", lambda video, template, timestamps_path=None: [])
    monkeypatch.setattr(gaze_projection, "track_iris", lambda video, timestamps_path=None: [])

    points = gaze_projection.build_projected_tracking_points("session123", Path("template.jpg"))

    assert points == []
