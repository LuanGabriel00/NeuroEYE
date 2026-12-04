import type { ChildProcess } from "child_process";

// Um processo Python por sessão em gravação ao vivo (vision/pipeline/run_session.py
// live-record). Registro em memória: este servidor Next.js roda sempre como um
// único processo local, então não precisa sobreviver a reinícios.
type LiveRecording = {
  process: ChildProcess;
  stopFlagPath: string;
};

const recordings = new Map<string, LiveRecording>();

export function registerRecording(sessionId: string, recording: LiveRecording) {
  recordings.set(sessionId, recording);
}

export function getRecording(sessionId: string) {
  return recordings.get(sessionId);
}

export function clearRecording(sessionId: string) {
  recordings.delete(sessionId);
}
