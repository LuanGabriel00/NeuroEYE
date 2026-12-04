import argparse
import time
from pathlib import Path

from capture.session_recorder import SessionRecorder, paths_for, session_dir
from gaze.icatcher_adapter import run_icatcher
from mapping.calibration import load_calibration
from mapping.gaze_mapper import compute_tracking_percentage, map_to_tracking_points
from mapping.target_zone import build_object_position_fn, track_object
from pipeline.api_client import DashboardClient
from pipeline.results import save_results


def record(session_id: str, eye_url: str, scene_url: str, duration_seconds: int):
    recorder = SessionRecorder(session_id, eye_url, scene_url)
    recorder.start()
    time.sleep(duration_seconds)
    recorder.stop()


def record_until_stopped(
    session_id: str,
    eye_url: str,
    scene_url: str,
    stop_flag_path: Path,
    poll_interval_seconds: float = 0.2,
):
    """Like record(), but for the dashboard's Iniciar/Parar Gravação buttons,
    which don't know the recording length in advance: records until
    stop_flag_path exists instead of for a fixed duration_seconds."""
    recorder = SessionRecorder(session_id, eye_url, scene_url)
    recorder.start()
    try:
        while not stop_flag_path.exists():
            time.sleep(poll_interval_seconds)
    finally:
        recorder.stop()


def build_tracking_points(session_id: str, template_path: Path, profile: str = "default"):
    paths = paths_for(session_id)
    gaze_samples = run_icatcher(paths.eye_video, timestamps_path=paths.eye_timestamps)
    object_samples = track_object(paths.scene_video, template_path, timestamps_path=paths.scene_timestamps)
    object_position_fn = build_object_position_fn(object_samples)

    calibration = load_calibration(profile)
    return map_to_tracking_points(gaze_samples, calibration, object_position_fn)


def process(session_id: str, template_path: Path, profile: str = "default"):
    points = build_tracking_points(session_id, template_path, profile)

    client = DashboardClient()
    client.login()
    duration_seconds = int(points[-1].time_seconds) if points else 0
    tracking_accuracy = compute_tracking_percentage(points)
    return client.finish_session(session_id, duration_seconds, points, tracking_accuracy=tracking_accuracy)


def main():
    parser = argparse.ArgumentParser(description="Grava e processa sessões de rastreamento ocular.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    record_parser = subparsers.add_parser("record", help="Grava os dois streams de câmera durante a sessão.")
    record_parser.add_argument("session_id")
    record_parser.add_argument("--eye-url", required=True)
    record_parser.add_argument("--scene-url", required=True)
    record_parser.add_argument("--duration", type=int, required=True, help="Duração da gravação, em segundos.")

    process_parser = subparsers.add_parser(
        "process", help="Roda o iCatcher+ e o rastreamento do objeto numa sessão já gravada e envia o resultado pro dashboard."
    )
    process_parser.add_argument("session_id")
    process_parser.add_argument("--template", required=True, help="Foto de referência do objeto (ver mapping/target_zone.py).")
    process_parser.add_argument("--profile", default="default")

    results_parser = subparsers.add_parser(
        "results",
        help="Calcula os tracking points de uma sessão já gravada e salva localmente (CSV + resumo), sem mandar pro dashboard.",
    )
    results_parser.add_argument("session_id")
    results_parser.add_argument("--template", required=True, help="Foto de referência do objeto (ver mapping/target_zone.py).")
    results_parser.add_argument("--profile", default="default")
    results_parser.add_argument("--plot", action="store_true", help="Também salva um gráfico PNG (objeto vs. olho ao longo do tempo).")

    live_parser = subparsers.add_parser(
        "live-record",
        help="Grava até o arquivo --stop-flag aparecer, depois processa e manda pro dashboard sozinho. "
        "Usado pelos botões Iniciar/Parar Gravação do dashboard (não precisa rodar 'process' depois).",
    )
    live_parser.add_argument("session_id")
    live_parser.add_argument("--eye-url", required=True)
    live_parser.add_argument("--scene-url", required=True)
    live_parser.add_argument("--template", required=True, help="Foto de referência do objeto (ver mapping/target_zone.py).")
    live_parser.add_argument("--profile", default="default")
    live_parser.add_argument("--stop-flag", required=True, help="Caminho de um arquivo que, ao existir, sinaliza pra parar a gravação.")

    args = parser.parse_args()
    if args.command == "record":
        record(args.session_id, args.eye_url, args.scene_url, args.duration)
    elif args.command == "process":
        result = process(args.session_id, Path(args.template), args.profile)
        print(result)
    elif args.command == "results":
        points = build_tracking_points(args.session_id, Path(args.template), args.profile)
        save_results(points, session_dir(args.session_id), plot=args.plot)
    elif args.command == "live-record":
        record_until_stopped(args.session_id, args.eye_url, args.scene_url, Path(args.stop_flag))
        result = process(args.session_id, Path(args.template), args.profile)
        print(result)


if __name__ == "__main__":
    main()
