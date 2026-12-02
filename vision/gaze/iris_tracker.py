from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Tuple

import cv2
import numpy as np

from frame_timestamps import load as load_frame_times

from .iris_features import compute_combined_offset

MODEL_URL = "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task"
DEFAULT_MODEL_PATH = Path(__file__).resolve().parent.parent / "data" / "models" / "face_landmarker.task"

Landmark = Tuple[float, float]
Detector = Callable[[np.ndarray], Optional[Sequence[Landmark]]]


@dataclass
class IrisSample:
    time_seconds: float
    offset: float  # -1..1, see gaze.iris_features.compute_combined_offset


def _ensure_model_downloaded(model_path: Path) -> Path:
    if model_path.exists():
        return model_path
    model_path.parent.mkdir(parents=True, exist_ok=True)
    import requests

    response = requests.get(MODEL_URL, timeout=60)
    response.raise_for_status()
    model_path.write_bytes(response.content)
    return model_path


def _default_detector(model_path: Optional[Path] = None) -> Detector:
    """Builds a mediapipe FaceLandmarker-backed detector (downloads its
    ~4MB model file on first use if it isn't cached yet). Only built when no
    `detector` is injected — tests always inject a fake one instead, so this
    never runs during the test suite."""
    import mediapipe as mp
    from mediapipe.tasks.python import vision
    from mediapipe.tasks.python.core.base_options import BaseOptions

    resolved_model_path = _ensure_model_downloaded(model_path or DEFAULT_MODEL_PATH)
    options = vision.FaceLandmarkerOptions(
        base_options=BaseOptions(model_asset_path=str(resolved_model_path)),
        running_mode=vision.RunningMode.IMAGE,
        num_faces=1,
    )
    landmarker = vision.FaceLandmarker.create_from_options(options)

    def detect(frame_bgr: np.ndarray) -> Optional[List[Landmark]]:
        rgb = np.ascontiguousarray(frame_bgr[:, :, ::-1])
        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
        result = landmarker.detect(mp_image)
        if not result.face_landmarks:
            return None
        return [(lm.x, lm.y) for lm in result.face_landmarks[0]]

    return detect


def track_iris(
    video_path: Path,
    timestamps_path: Optional[Path] = None,
    fps: float = 30.0,
    model_path: Optional[Path] = None,
    detector: Optional[Detector] = None,
) -> List[IrisSample]:
    """Runs a per-frame iris-offset detector over the eye video, returning
    one sample per frame where a face was readable (frames where it wasn't
    are skipped, same convention as mapping.target_zone.track_object).

    `timestamps_path` is the sidecar `.timestamps.csv` capture.camera_source
    writes during a live recording — see gaze.icatcher_adapter for why this
    matters. `detector` is injectable for testing; when omitted, a real
    mediapipe FaceLandmarker is built via `_default_detector`.
    """
    frame_times: Optional[Dict[int, float]] = (
        load_frame_times(timestamps_path) if timestamps_path and timestamps_path.exists() else None
    )
    detect = detector or _default_detector(model_path)

    cap = cv2.VideoCapture(str(video_path))
    samples: List[IrisSample] = []
    frame_idx = 0
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            landmarks = detect(frame)
            if landmarks is not None:
                offset = compute_combined_offset(landmarks)
                if offset is not None:
                    time_seconds = frame_times[frame_idx] if frame_times and frame_idx in frame_times else frame_idx / fps
                    samples.append(IrisSample(time_seconds=time_seconds, offset=offset))
            frame_idx += 1
    finally:
        cap.release()
    return samples
