import pytest

from gaze.iris_tracker import IrisSample
from mapping.gaze_calibration import CalibrationFit, fit_calibration


def test_recovers_a_known_linear_relationship():
    slope, intercept = 0.6, 0.05
    offsets = [-1.0, -0.5, 0.0, 0.5, 1.0]
    samples = [IrisSample(time_seconds=float(i), offset=o) for i, o in enumerate(offsets)]

    def object_position_fn(t):
        offset = offsets[int(t)]
        return slope * offset + intercept

    calibration = fit_calibration(samples, object_position_fn)

    assert calibration.slope == pytest.approx(slope, abs=1e-6)
    assert calibration.intercept == pytest.approx(intercept, abs=1e-6)
    assert calibration.predict(0.5) == pytest.approx(slope * 0.5 + intercept, abs=1e-6)


def test_predict_clamps_to_the_minus_one_to_one_range():
    calibration = CalibrationFit(slope=10.0, intercept=0.0)
    assert calibration.predict(1.0) == 1.0
    assert calibration.predict(-1.0) == -1.0


def test_falls_back_to_identity_with_fewer_than_two_samples():
    samples = [IrisSample(time_seconds=0.0, offset=0.3)]
    calibration = fit_calibration(samples, lambda _t: 0.9)

    assert calibration.predict(0.3) == pytest.approx(0.3)


def test_falls_back_to_identity_when_offsets_have_no_variation():
    samples = [IrisSample(time_seconds=float(i), offset=0.2) for i in range(5)]
    calibration = fit_calibration(samples, lambda _t: 0.7)

    assert calibration.predict(0.2) == pytest.approx(0.2)
