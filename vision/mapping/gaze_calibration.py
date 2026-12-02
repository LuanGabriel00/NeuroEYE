from dataclasses import dataclass
from typing import Callable, List

import numpy as np

from gaze.iris_tracker import IrisSample


@dataclass
class CalibrationFit:
    slope: float
    intercept: float

    def predict(self, offset: float) -> float:
        value = self.slope * offset + self.intercept
        return max(-1.0, min(1.0, value))


def fit_calibration(
    iris_samples: List[IrisSample],
    object_position_fn: Callable[[float], float],
) -> CalibrationFit:
    """Learns how to turn the eye camera's raw iris offset into a position
    on the same -1..1 scale the scene camera's object tracking uses, by
    fitting a line between each iris sample's offset and where the tracked
    object was at that same instant.

    This leans on the object itself as the calibration target: whatever
    recording is used here should be one where the subject is actually
    following the object, since this has no way to tell whether that's true
    — it just fits whatever pairing it's given.
    """
    if len(iris_samples) < 2:
        # Not enough data to fit a line — fall back to treating the raw
        # offset as already being on the -1..1 scale, which keeps the
        # pipeline running (uncalibrated) instead of crashing.
        return CalibrationFit(slope=1.0, intercept=0.0)

    offsets = np.array([s.offset for s in iris_samples])
    targets = np.array([object_position_fn(s.time_seconds) for s in iris_samples])

    if np.allclose(offsets, offsets[0]):
        # No variation in the iris signal to regress against — same
        # reasoning as above, and avoids a degenerate/divide-by-zero fit.
        return CalibrationFit(slope=1.0, intercept=0.0)

    slope, intercept = np.polyfit(offsets, targets, 1)
    return CalibrationFit(slope=float(slope), intercept=float(intercept))
