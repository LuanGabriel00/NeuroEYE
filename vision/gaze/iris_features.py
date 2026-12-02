from typing import Optional, Sequence, Tuple

Landmark = Tuple[float, float]  # (x, y), same image-pixel (or normalized) space for every point

# Indices into mediapipe's 478-point face mesh (FaceLandmarker's default
# output already includes the iris refinement, no extra flag needed). These
# are the same eye-corner / iris-center indices mediapipe's own iris sample
# and most community tutorials use. Verified directly against a real face
# (see gaze-projection branch history) that iris 468 sits between corners
# 33/133, and iris 473 between corners 263/362 — not the other way around,
# which is an easy mix-up since mediapipe's own "left eye"/"right eye"
# naming is anatomical (mirrored on screen) and doesn't matter here as long
# as each iris is paired with the corners it actually sits between.
RIGHT_EYE_CORNERS = (33, 133)
RIGHT_IRIS_CENTER = 468
LEFT_EYE_CORNERS = (263, 362)
LEFT_IRIS_CENTER = 473


def _eye_offset(landmarks: Sequence[Landmark], corners: Tuple[int, int], iris_center: int) -> Optional[float]:
    """-1..1 horizontal position of the iris between this eye's two corners,
    in image space (-1 = at the corner with the smaller x, 1 = at the corner
    with the larger x) — not tied to which corner is anatomically inner or
    outer, so both eyes move the same direction in this scale when the gaze
    shifts, and averaging them in compute_combined_offset is meaningful."""
    needed = max(corners[0], corners[1], iris_center)
    if needed >= len(landmarks):
        return None
    x1, _ = landmarks[corners[0]]
    x2, _ = landmarks[corners[1]]
    iris_x, _ = landmarks[iris_center]
    x_min, x_max = min(x1, x2), max(x1, x2)
    width = x_max - x_min
    if width <= 0:
        return None
    offset = ((iris_x - x_min) / width) * 2.0 - 1.0
    return max(-1.0, min(1.0, offset))


def compute_combined_offset(landmarks: Sequence[Landmark]) -> Optional[float]:
    """Averages whichever eye(s) are readable from `landmarks` into one -1..1
    horizontal iris-offset value for the frame. Returns None if neither eye
    could be read (face missing, out of frame, or too few landmarks)."""
    offsets = [
        o
        for o in (
            _eye_offset(landmarks, RIGHT_EYE_CORNERS, RIGHT_IRIS_CENTER),
            _eye_offset(landmarks, LEFT_EYE_CORNERS, LEFT_IRIS_CENTER),
        )
        if o is not None
    ]
    if not offsets:
        return None
    return sum(offsets) / len(offsets)
