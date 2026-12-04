import path from "path";

// O dashboard (Next.js) e o pipeline Python (vision/) rodam na mesma máquina
// local, lado a lado neste monorepo — ver vision/README.md.
export const VISION_DIR = path.join(process.cwd(), "..", "vision");

export const PYTHON_EXECUTABLE =
  process.platform === "win32"
    ? path.join(VISION_DIR, ".venv", "Scripts", "python.exe")
    : path.join(VISION_DIR, ".venv", "bin", "python");

export function sessionDir(sessionId: string) {
  return path.join(VISION_DIR, "data", "sessions", sessionId);
}

export function stopFlagPath(sessionId: string) {
  return path.join(sessionDir(sessionId), ".stop");
}

export function templatesDir() {
  return path.join(VISION_DIR, "data", "templates");
}

export function templatePath(sessionId: string) {
  return path.join(templatesDir(), `${sessionId}.jpg`);
}

export function pipelineLogPath(sessionId: string) {
  return path.join(sessionDir(sessionId), "pipeline.log");
}
