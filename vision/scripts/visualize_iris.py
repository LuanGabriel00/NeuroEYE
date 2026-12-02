import argparse
import sys
from pathlib import Path

import cv2

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from gaze.iris_features import compute_combined_offset
from gaze.iris_tracker import _default_detector


def main():
    parser = argparse.ArgumentParser(
        description="Gera um vídeo com overlay da íris detectada + uma bolinha de deslocamento (-1 a 1), "
        "só pra inspeção visual rápida (não faz calibração - precisa do vídeo de cena pra isso)."
    )
    parser.add_argument("video", type=Path, help="Vídeo do olho/rosto")
    parser.add_argument(
        "--output", type=Path, default=None, help="Vídeo de saída (padrão: <video>_tracked.mp4 ao lado do original)"
    )
    args = parser.parse_args()

    output_path = args.output or args.video.with_name(f"{args.video.stem}_tracked.mp4")

    detect = _default_detector()

    cap = cv2.VideoCapture(str(args.video))
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fps = cap.get(cv2.CAP_PROP_FPS)
    if not fps or fps <= 0:
        fps = 30.0

    writer = cv2.VideoWriter(str(output_path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (width, height))

    frame_count = 0
    detected_count = 0
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            frame_count += 1

            landmarks = detect(frame)
            offset = compute_combined_offset(landmarks) if landmarks is not None else None
            if offset is not None:
                detected_count += 1
                for idx in (468, 473):  # left/right iris centers, see gaze.iris_features
                    if idx < len(landmarks):
                        x, y = landmarks[idx]
                        cv2.circle(frame, (int(x * width), int(y * height)), 4, (0, 255, 0), -1)

                gauge_y = height - 30
                cv2.line(frame, (20, gauge_y), (width - 20, gauge_y), (255, 255, 255), 2)
                dot_x = int(20 + (offset + 1.0) / 2.0 * (width - 40))
                cv2.circle(frame, (dot_x, gauge_y), 8, (0, 0, 255), -1)
                cv2.putText(
                    frame,
                    f"offset: {offset:+.2f}",
                    (20, gauge_y - 15),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.6,
                    (255, 255, 255),
                    2,
                )
            writer.write(frame)
    finally:
        cap.release()
        writer.release()

    print(f"{detected_count}/{frame_count} frames com olho detectado.")
    print(f"Vídeo salvo em {output_path}")


if __name__ == "__main__":
    main()
