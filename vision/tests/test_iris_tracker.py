import cv2
import numpy as np

from gaze.iris_features import RIGHT_EYE_CORNERS, RIGHT_IRIS_CENTER
from gaze.iris_tracker import track_iris


def _make_video(tmp_path, n_frames, width=64, height=48, name="eye.mp4"):
    path = tmp_path / name
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 20, (width, height))
    for _ in range(n_frames):
        writer.write(np.zeros((height, width, 3), dtype=np.uint8))
    writer.release()
    return path


def _landmarks_with_offset(offset, size=478):
    landmarks = [(0.0, 0.0)] * size
    corner_a, corner_b = RIGHT_EYE_CORNERS
    landmarks[corner_a] = (0.0, 0.5)
    landmarks[corner_b] = (1.0, 0.5)
    landmarks[RIGHT_IRIS_CENTER] = ((offset + 1.0) / 2.0, 0.5)
    return landmarks


def test_produces_one_sample_per_detected_frame_using_fps_math(tmp_path):
    video_path = _make_video(tmp_path, n_frames=3)
    frames_seen = []

    def fake_detector(frame):
        frames_seen.append(frame)
        return _landmarks_with_offset(0.5)

    samples = track_iris(video_path, fps=10.0, detector=fake_detector)

    assert len(frames_seen) == 3
    assert [round(s.time_seconds, 3) for s in samples] == [0.0, 0.1, 0.2]
    assert all(s.offset == 0.5 for s in samples)


def test_skips_frames_where_the_detector_finds_nothing(tmp_path):
    video_path = _make_video(tmp_path, n_frames=3)
    calls = {"n": 0}

    def fake_detector(frame):
        calls["n"] += 1
        return None if calls["n"] == 2 else _landmarks_with_offset(0.0)

    samples = track_iris(video_path, fps=10.0, detector=fake_detector)

    assert len(samples) == 2
    assert [round(s.time_seconds, 3) for s in samples] == [0.0, 0.2]


def test_uses_real_frame_times_when_given_instead_of_fps(tmp_path):
    video_path = _make_video(tmp_path, n_frames=2)
    timestamps_path = tmp_path / "eye.timestamps.csv"
    timestamps_path.write_text("frame_idx,time_seconds\n0,0.0\n1,0.284\n")

    samples = track_iris(
        video_path,
        fps=10.0,
        timestamps_path=timestamps_path,
        detector=lambda frame: _landmarks_with_offset(0.0),
    )

    assert [round(s.time_seconds, 3) for s in samples] == [0.0, 0.284]
