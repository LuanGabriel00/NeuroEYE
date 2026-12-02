import pytest

from gaze.iris_tracker import IrisSample
from mapping.calibration_quality import CalibrationQuality, assess_calibration_quality


def _samples(offsets):
    return [IrisSample(time_seconds=float(i), offset=o) for i, o in enumerate(offsets)]


def test_clean_consistent_relationship_has_near_zero_error_and_drift():
    offsets = [-1.0, -0.8, -0.6, -0.4, -0.2, 0.0, 0.2, 0.4, 0.6, 0.8, 1.0]
    samples = _samples(offsets)

    def object_position_fn(t):
        return 0.5 * offsets[int(t)] + 0.1

    quality = assess_calibration_quality(samples, object_position_fn)

    assert quality.holdout_error == pytest.approx(0.0, abs=1e-6)
    assert quality.drift == pytest.approx(0.0, abs=1e-6)
    assert quality.warnings == []
    assert quality.is_reliable


def test_flags_high_holdout_error_when_the_relationship_flips_between_halves():
    offsets = [-1.0, -0.6, -0.2, 0.2, 0.6, 1.0]
    samples = _samples(offsets)

    def object_position_fn(t):
        idx = int(t)
        offset = offsets[idx]
        # first half: target follows the offset; second half: it's reversed,
        # as if the child's gaze stopped corresponding to the object at all.
        return offset if idx < 3 else -offset

    quality = assess_calibration_quality(samples, object_position_fn)

    assert quality.holdout_error > 0.5
    assert any("validação cruzada" in w for w in quality.warnings)
    assert not quality.is_reliable


def test_flags_drift_when_the_offset_shifts_systematically_partway_through():
    offsets = [-1.0, -0.6, -0.2, 0.2, 0.6, 1.0]
    samples = _samples(offsets)

    def object_position_fn(t):
        idx = int(t)
        offset = offsets[idx]
        # same slope throughout, but the second half carries an extra
        # constant bias - as if the child's gaze settled on a different
        # reference point partway through the calibration segment.
        return offset + (0.0 if idx < 3 else 1.2)

    quality = assess_calibration_quality(samples, object_position_fn)

    assert quality.drift > 0.5
    assert any("deriva" in w for w in quality.warnings)
    assert not quality.is_reliable


def test_returns_nan_with_a_warning_when_there_are_too_few_samples():
    samples = _samples([-1.0, 1.0])

    quality = assess_calibration_quality(samples, lambda _t: 0.0)

    assert quality.holdout_error != quality.holdout_error  # NaN != NaN
    assert quality.drift != quality.drift
    assert len(quality.warnings) == 1
    assert not quality.is_reliable


def test_custom_thresholds_change_whether_a_borderline_case_is_flagged():
    offsets = [-1.0, -0.6, -0.2, 0.2, 0.6, 1.0]
    samples = _samples(offsets)

    def object_position_fn(t):
        idx = int(t)
        offset = offsets[idx]
        return offset + (0.0 if idx < 3 else 0.2)

    strict = assess_calibration_quality(samples, object_position_fn, drift_threshold=0.05)
    lenient = assess_calibration_quality(samples, object_position_fn, drift_threshold=0.9)

    assert not strict.is_reliable
    assert lenient.is_reliable


def test_is_reliable_reflects_whether_there_are_warnings():
    assert CalibrationQuality(holdout_error=0.0, drift=0.0, warnings=[]).is_reliable
    assert not CalibrationQuality(holdout_error=0.0, drift=0.0, warnings=["x"]).is_reliable
