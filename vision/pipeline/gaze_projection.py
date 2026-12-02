from pathlib import Path
from typing import List

from capture.session_recorder import paths_for
from gaze.iris_tracker import track_iris
from mapping.gaze_calibration import fit_calibration
from mapping.gaze_mapper import TrackingPoint
from mapping.target_zone import build_object_position_fn, track_object


def build_projected_tracking_points(session_id: str, template_path: Path) -> List[TrackingPoint]:
    """Experimental alternative to pipeline.run_session.build_tracking_points.

    Instead of iCatcher+'s left/right/away classification, this estimates a
    continuous iris offset from the eye camera (gaze.iris_tracker) and
    calibrates it against the object's own tracked position in the scene
    camera, using the recording itself as the calibration data (see
    mapping.gaze_calibration) — so the output lands in the same -1..1 scale
    as object_position and can be compared directly against it.

    Lives on the `gaze-projection` branch, deliberately separate from the
    stable pipeline in run_session.py: nothing there depends on this.
    """
    paths = paths_for(session_id)

    object_samples = track_object(paths.scene_video, template_path, timestamps_path=paths.scene_timestamps)
    object_position_fn = build_object_position_fn(object_samples)

    iris_samples = track_iris(paths.eye_video, timestamps_path=paths.eye_timestamps)
    calibration = fit_calibration(iris_samples, object_position_fn)

    return [
        TrackingPoint(
            time_seconds=sample.time_seconds,
            object_position=object_position_fn(sample.time_seconds),
            eye_position=calibration.predict(sample.offset),
        )
        for sample in iris_samples
    ]
