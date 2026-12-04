import fs from "fs";
import { NextRequest, NextResponse } from "next/server";
import { jsonError, requireDoctor } from "@/lib/api";
import { getRecording } from "@/lib/liveRecording";

// Sinaliza pro processo Python (vision.pipeline.run_session live-record,
// iniciado em /record/start) parar de gravar. A partir daí o próprio processo
// roda o iCatcher+ e manda o resultado pro dashboard sozinho — esta rota não
// espera por isso, só confirma que o sinal foi enviado.
export async function POST(_request: NextRequest, { params }: { params: Promise<{ id: string }> }) {
  const { response } = await requireDoctor();
  if (response) return response;

  const { id } = await params;

  const recording = getRecording(id);
  if (!recording) return jsonError("Nenhuma gravação em andamento para essa sessão", 409);

  fs.writeFileSync(recording.stopFlagPath, "");

  return NextResponse.json({ ok: true }, { status: 202 });
}
