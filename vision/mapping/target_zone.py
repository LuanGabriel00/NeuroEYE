import bisect
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

import cv2
import numpy as np

from frame_timestamps import load as load_frame_times


@dataclass
class ObjectSample:
    time_seconds: float
    position: float  # -1..1, horizontal position normalized to frame width


class PlateTracker:
    """Finds a known object in a video frame by color — its dominant HSV hue,
    read off the reference photo.

    Grayscale template matching (this tracker's original approach, ported
    from joaovpavan/child-eye-tracking's postprocessing/plate_tracker.py,
    MIT license) turned out unreliable for a plain, softly-textured plush
    toy: CLAHE's local contrast boost makes a flat wall or floor look
    "textured" enough to outscore the real object. This object class is
    typically a saturated, single-color toy that stands out from the room
    around it, so matching by color is both simpler and far more robust —
    robust and cheap enough, in fact, to just re-detect every frame rather
    than track between detections: a CSRT/MIL tracker started from a good
    detection would still drift onto nearby same-hue clutter (a patterned
    shirt, say) and, unlike the color mask, never self-corrects once it
    locks onto the wrong region.
    """

    @staticmethod
    def _autocrop(template_bgr: np.ndarray, margin: int = 10) -> np.ndarray:
        """Crops a reference photo down to its non-background bounding box,
        so a product shot's white margins don't dilute the color sample
        taken from it."""
        gray = cv2.cvtColor(template_bgr, cv2.COLOR_BGR2GRAY)
        mask = gray < 235
        if not mask.any():
            return template_bgr
        ys, xs = np.where(mask)
        y0, y1 = max(0, ys.min() - margin), min(template_bgr.shape[0], ys.max() + margin)
        x0, x1 = max(0, xs.min() - margin), min(template_bgr.shape[1], xs.max() + margin)
        return template_bgr[y0:y1, x0:x1]

    @classmethod
    def _dominant_hue(cls, template_bgr: np.ndarray) -> int:
        """Median hue (OpenCV's 0-179 scale) of the template's non-background,
        non-washed-out pixels — excluding low-saturation/near-white/near-black
        pixels keeps shadows, highlights and background from skewing it."""
        cropped = cls._autocrop(template_bgr)
        hsv = cv2.cvtColor(cropped, cv2.COLOR_BGR2HSV)
        h, s, v = cv2.split(hsv)
        valid = (s > 60) & (v > 60) & (v < 250)
        if not valid.any():
            raise ValueError("Não consegui achar uma cor dominante no template do objeto")
        return int(np.median(h[valid]))

    def __init__(
        self,
        template_path: Path,
        hue_tolerance: int = 12,
        min_area_fraction: float = 0.003,
    ):
        self.hue_tolerance = hue_tolerance
        self.min_area_fraction = min_area_fraction

        template_bgr = cv2.imread(str(template_path), cv2.IMREAD_COLOR)
        if template_bgr is None:
            raise FileNotFoundError(f"Não consegui ler o template do objeto: {template_path}")
        self.target_hue = self._dominant_hue(template_bgr)

    def _detect(self, frame_bgr: np.ndarray) -> Optional[Tuple[int, int, int, int]]:
        hsv = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2HSV)
        # A printed fabric pattern can carry flecks close enough in hue to the
        # object to pass a looser mask — saturation/value this high mostly
        # survive on a solidly-colored, well-lit object, not a dim pattern.
        lower = np.array([max(0, self.target_hue - self.hue_tolerance), 80, 150])
        upper = np.array([min(179, self.target_hue + self.hue_tolerance), 255, 255])
        mask = cv2.inRange(hsv, lower, upper)
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))

        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if not contours:
            return None
        largest = max(contours, key=cv2.contourArea)
        frame_area = frame_bgr.shape[0] * frame_bgr.shape[1]
        if cv2.contourArea(largest) < self.min_area_fraction * frame_area:
            return None
        return cv2.boundingRect(largest)

    def track(self, frame: np.ndarray) -> Optional[Tuple[int, int, int, int]]:
        """Returns the object's (x, y, w, h) bounding box in `frame`, or None
        if it wasn't found this frame."""
        return self._detect(frame)


def track_object(
    video_path: Path,
    template_path: Path,
    fps: float = 30.0,
    timestamps_path: Optional[Path] = None,
) -> List[ObjectSample]:
    """Runs PlateTracker over every frame of the scene video, returning one
    sample per frame where the object was found.

    `timestamps_path` is the sidecar `.timestamps.csv` capture.camera_source
    writes during a live recording — when given, each frame's real arrival
    time is used instead of assuming a fixed `fps`, so this lines up with
    gaze.icatcher_adapter's samples even if the two cameras' frame rates
    drifted apart over Wi-Fi during the session.
    """
    frame_times: Optional[Dict[int, float]] = (
        load_frame_times(timestamps_path) if timestamps_path and timestamps_path.exists() else None
    )

    tracker = PlateTracker(template_path)
    cap = cv2.VideoCapture(str(video_path))
    samples: List[ObjectSample] = []
    frame_idx = 0
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            bbox = tracker.track(frame)
            if bbox is not None:
                x, y, w, h = bbox
                center_x = x + w / 2.0
                position = (center_x / frame.shape[1]) * 2.0 - 1.0
                time_seconds = frame_times[frame_idx] if frame_times and frame_idx in frame_times else frame_idx / fps
                samples.append(ObjectSample(time_seconds=time_seconds, position=position))
            frame_idx += 1
    finally:
        cap.release()
    return samples


def build_object_position_fn(samples: List[ObjectSample]) -> Callable[[float], float]:
    """Turns a sparse list of object samples into a lookup by timestamp,
    snapping to the nearest sample — frames where the object wasn't found
    just reuse their closest neighbour instead of losing the point."""
    if not samples:
        return lambda _t: 0.0
    times = [s.time_seconds for s in samples]

    def lookup(t: float) -> float:
        idx = bisect.bisect_left(times, t)
        if idx == 0:
            return samples[0].position
        if idx >= len(samples):
            return samples[-1].position
        before, after = samples[idx - 1], samples[idx]
        if (t - before.time_seconds) <= (after.time_seconds - t):
            return before.position
        return after.position

    return lookup
