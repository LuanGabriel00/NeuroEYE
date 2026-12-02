import argparse
import sys
from pathlib import Path

import cv2

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from gaze.iris_tracker import track_iris
from mapping.calibration_quality import assess_calibration_quality
from mapping.gaze_calibration import fit_calibration
from mapping.gaze_mapper import TrackingPoint
from mapping.target_zone import build_object_position_fn, track_object
from pipeline.results import save_results, summarize


def detect_fps(video_path: Path) -> float:
    cap = cv2.VideoCapture(str(video_path))
    fps = cap.get(cv2.CAP_PROP_FPS)
    cap.release()
    return fps if fps and fps > 0 else 30.0


def main():
    parser = argparse.ArgumentParser(
        description="Testa o mapeamento experimental olho->cena (íris + calibração) com vídeos reais. "
        "Separado do pipeline estável em run_session.py - só pra validar essa abordagem na branch gaze-projection."
    )
    parser.add_argument("eye_video", type=Path, help="Caminho do vídeo do olho (mp4, etc.)")
    parser.add_argument("scene_video", type=Path, help="Caminho do vídeo da cena (mp4, etc.)")
    parser.add_argument("--template", type=Path, required=True, help="Foto de referência do objeto")
    parser.add_argument("--eye-timestamps", type=Path, default=None, help="Sidecar .timestamps.csv do vídeo do olho")
    parser.add_argument("--scene-timestamps", type=Path, default=None, help="Sidecar .timestamps.csv do vídeo da cena")
    parser.add_argument("--eye-fps", type=float, default=None)
    parser.add_argument("--scene-fps", type=float, default=None)
    parser.add_argument(
        "--output", type=Path, default=None, help="Pasta onde salvar CSV/resumo/gráfico (sem isso, só imprime)"
    )
    parser.add_argument("--plot", action="store_true")
    args = parser.parse_args()

    eye_fps = args.eye_fps or detect_fps(args.eye_video)
    scene_fps = args.scene_fps or detect_fps(args.scene_video)

    print(f"Rastreando objeto em {args.scene_video} ({scene_fps:.1f} fps)...")
    object_samples = track_object(
        args.scene_video, args.template, fps=scene_fps, timestamps_path=args.scene_timestamps
    )
    object_position_fn = build_object_position_fn(object_samples)
    print(f"  objeto encontrado em {len(object_samples)} frames.")

    print(f"Rastreando íris em {args.eye_video} ({eye_fps:.1f} fps)...")
    iris_samples = track_iris(args.eye_video, fps=eye_fps, timestamps_path=args.eye_timestamps)
    print(f"  rosto/olho encontrado em {len(iris_samples)} frames.")

    if not iris_samples or not object_samples:
        print("\nSem amostras suficientes de um dos dois lados - confira os vídeos/template.")
        return

    calibration = fit_calibration(iris_samples, object_position_fn)
    print(f"\nCalibração ajustada: eye_position = {calibration.slope:.3f} * offset_iris + {calibration.intercept:.3f}")

    quality = assess_calibration_quality(iris_samples, object_position_fn)
    print(f"Qualidade: erro de validação cruzada={quality.holdout_error:.3f}, deriva={quality.drift:.3f}")
    if quality.warnings:
        for warning in quality.warnings:
            print(f"  aviso: {warning}")
    else:
        print("  sem avisos - calibração internamente consistente (isso NÃO confirma que a criança olhou pro objeto)")

    points = [
        TrackingPoint(
            time_seconds=s.time_seconds,
            object_position=object_position_fn(s.time_seconds),
            eye_position=calibration.predict(s.offset),
        )
        for s in iris_samples
    ]

    if args.output:
        save_results(points, args.output, plot=args.plot)
    else:
        print(summarize(points))


if __name__ == "__main__":
    main()
