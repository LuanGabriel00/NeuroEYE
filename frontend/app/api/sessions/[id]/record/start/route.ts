import fs from "fs";
import { spawn, type ChildProcess } from "child_process";
import { NextRequest, NextResponse } from "next/server";
import { prisma } from "@/lib/prisma";
import { jsonError, requireDoctor } from "@/lib/api";
import { registerRecording, getRecording, clearRecording } from "@/lib/liveRecording";
import {
  PYTHON_EXECUTABLE,
  VISION_DIR,
  pipelineLogPath,
  sessionDir,
  stopFlagPath,
  templatePath,
  templatesDir,
} from "@/lib/visionPipeline";

// Inicia a gravação de verdade das duas câmeras (vision.capture.SessionRecorder,
// via `python -m pipeline.run_session live-record`) e deixa o próprio processo
// Python rodar o iCatcher+ e mandar o resultado pro dashboard sozinho assim que
// receber o sinal de parada (ver /record/stop). Roda em background — esta rota
// só confirma que o processo começou.
export async function POST(request: NextRequest, { params }: { params: Promise<{ id: string }> }) {
  const { response } = await requireDoctor();
  if (response) return response;

  const { id } = await params;

  const session = await prisma.session.findUnique({ where: { id } });
  if (!session) return jsonError("Sessão não encontrada", 404);
  if (session.status !== "EM_ANDAMENTO") return jsonError("Sessão não está em andamento", 409);
  if (getRecording(id)) return jsonError("Já existe uma gravação em andamento para essa sessão", 409);

  const formData = await request.formData();
  const template = formData.get("template");
  const eyeUrl = formData.get("eyeUrl");
  const sceneUrl = formData.get("sceneUrl");
  if (!(template instanceof File) || typeof eyeUrl !== "string" || typeof sceneUrl !== "string") {
    return jsonError("Esperado multipart/form-data com template (arquivo), eyeUrl e sceneUrl", 422);
  }

  fs.mkdirSync(sessionDir(id), { recursive: true });
  fs.mkdirSync(templatesDir(), { recursive: true });

  const templateBytes = Buffer.from(await template.arrayBuffer());
  fs.writeFileSync(templatePath(id), templateBytes);

  const stopFlag = stopFlagPath(id);
  if (fs.existsSync(stopFlag)) fs.rmSync(stopFlag);

  const logFile = fs.openSync(pipelineLogPath(id), "a");
  const child = spawn(
    PYTHON_EXECUTABLE,
    [
      "-m",
      "pipeline.run_session",
      "live-record",
      id,
      "--eye-url",
      eyeUrl,
      "--scene-url",
      sceneUrl,
      "--template",
      templatePath(id),
      "--stop-flag",
      stopFlag,
    ],
    { cwd: VISION_DIR, stdio: ["ignore", logFile, logFile] }
  );
  child.on("exit", () => {
    fs.closeSync(logFile);
    clearRecordingIfCurrent(id, child);
  });

  registerRecording(id, { process: child, stopFlagPath: stopFlag });

  return NextResponse.json({ ok: true }, { status: 202 });
}

function clearRecordingIfCurrent(id: string, child: ChildProcess) {
  const current = getRecording(id);
  if (current && current.process === child) {
    clearRecording(id);
  }
}
