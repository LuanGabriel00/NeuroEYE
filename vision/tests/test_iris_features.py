import pytest

from gaze.iris_features import (
    LEFT_EYE_CORNERS,
    LEFT_IRIS_CENTER,
    RIGHT_EYE_CORNERS,
    RIGHT_IRIS_CENTER,
    compute_combined_offset,
)


def _make_landmarks(overrides, size=478):
    landmarks = [(0.0, 0.0)] * size
    for idx, point in overrides.items():
        landmarks[idx] = point
    return landmarks


def _right_eye_landmarks(iris_x, outer_x=0.40, inner_x=0.46, y=0.5):
    corner_a, corner_b = RIGHT_EYE_CORNERS
    return {
        corner_a: (outer_x, y),
        corner_b: (inner_x, y),
        RIGHT_IRIS_CENTER: (iris_x, y),
    }


def test_offset_is_zero_when_iris_is_centered_between_corners():
    landmarks = _make_landmarks(_right_eye_landmarks(iris_x=0.43))
    assert compute_combined_offset(landmarks) == pytest.approx(0.0, abs=1e-9)


def test_offset_is_minus_one_at_the_smaller_x_corner():
    landmarks = _make_landmarks(_right_eye_landmarks(iris_x=0.40))
    assert compute_combined_offset(landmarks) == -1.0


def test_offset_is_plus_one_at_the_larger_x_corner():
    landmarks = _make_landmarks(_right_eye_landmarks(iris_x=0.46))
    assert compute_combined_offset(landmarks) == 1.0


def test_offset_clamps_beyond_the_corner_range():
    landmarks = _make_landmarks(_right_eye_landmarks(iris_x=10.0))
    assert compute_combined_offset(landmarks) == 1.0


def test_averages_both_eyes_when_both_are_visible():
    overrides = {}
    overrides.update(_right_eye_landmarks(iris_x=0.40))  # right eye offset -1
    corner_a, corner_b = LEFT_EYE_CORNERS
    overrides.update(
        {
            corner_a: (0.60, 0.5),
            corner_b: (0.66, 0.5),
            LEFT_IRIS_CENTER: (0.66, 0.5),  # left eye offset +1
        }
    )
    landmarks = _make_landmarks(overrides)
    assert compute_combined_offset(landmarks) == 0.0


def test_uses_whichever_single_eye_is_readable():
    landmarks = _make_landmarks(_right_eye_landmarks(iris_x=0.46))  # offset +1, left eye left at (0,0)/(0,0)
    assert compute_combined_offset(landmarks) == 1.0


def test_returns_none_when_no_eye_is_readable():
    landmarks = _make_landmarks({})
    assert compute_combined_offset(landmarks) is None


def test_returns_none_when_landmarks_list_is_too_short():
    assert compute_combined_offset([(0.0, 0.0)] * 10) is None
