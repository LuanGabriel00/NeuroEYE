"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { AlertTriangle, Baby, Circle, Settings, Square, Target, Upload, type LucideIcon } from "lucide-react";

const EYE_CAMERA_URL = process.env.NEXT_PUBLIC_EYE_CAMERA_URL || "http://eye-cam-4040.local/stream";
const SCENE_CAMERA_URL = process.env.NEXT_PUBLIC_SCENE_CAMERA_URL || "http://eye-cam-a004.local/stream";

const POLL_INTERVAL_MS = 3000;
const PROCESSING_TIMEOUT_MS = 5 * 60 * 1000;

function formatTimer(totalSeconds: number) {
  const h = Math.floor(totalSeconds / 3600).toString().padStart(2, "0");
  const m = Math.floor((totalSeconds % 3600) / 60).toString().padStart(2, "0");
  const s = Math.floor(totalSeconds % 60).toString().padStart(2, "0");
  return `${h}:${m}:${s}`;
}

// As placas transmitem MJPEG (multipart/x-mixed-replace) puro em /stream — um
// <img> exibe isso nativamente, sem precisar de <video> nem de decodificação
// no navegador. Nome mDNS estável por placa (ver Firmware/README.md); o IP
// pode mudar de rede pra rede, mas o nome `eye-cam-XXXX.local` não.
function CameraFeed({ src, label, Icon }: { src: string; label: string; Icon: LucideIcon }) {
  const [offline, setOffline] = useState(false);

  useEffect(() => {
    if (!offline) return;
    const timeout = setTimeout(() => setOffline(false), 5000);
    return () => clearTimeout(timeout);
  }, [offline]);

  return (
    <div className="rounded-xl border border-zinc-200 bg-white p-3">
      <div className="mb-2 flex items-center justify-between text-sm">
        <span className="flex items-center gap-2 font-medium text-zinc-700">
          <Icon size={15} />
          {label}
        </span>
        <span className={`flex items-center gap-1.5 text-xs ${offline ? "text-red-600" : "text-emerald-600"}`}>
          <span className={`h-1.5 w-1.5 rounded-full ${offline ? "bg-red-500" : "bg-emerald-500"}`} />
          {offline ? "Sem sinal" : "Ao vivo"}
        </span>
      </div>
      <div className="flex aspect-video items-center justify-center overflow-hidden rounded-lg bg-zinc-900 text-zinc-500">
        {offline ? (
          <div className="flex flex-col items-center gap-2 px-4 text-center text-xs text-zinc-500">
            <Icon size={40} strokeWidth={1.2} />
            <span>Câmera não encontrada em {src}</span>
          </div>
        ) : (
          // eslint-disable-next-line @next/next/no-img-element -- stream MJPEG, não dá pra passar por next/image
          <img
            src={src}
            alt={label}
            className="h-full w-full object-cover"
            onError={() => setOffline(true)}
          />
        )}
      </div>
    </div>
  );
}

export default function LiveSessionPanel({
  patientId,
  existingSessionId,
}: {
  patientId: string;
  existingSessionId: string | null;
}) {
  const router = useRouter();
  const [sessionId, setSessionId] = useState<string | null>(existingSessionId);
  const [template, setTemplate] = useState<File | null>(null);
  const [starting, setStarting] = useState(false);
  const [recording, setRecording] = useState(false);
  const [processing, setProcessing] = useState(false);
  const [finished, setFinished] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const pollTimeoutRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    if (recording) {
      timerRef.current = setInterval(() => setElapsed((e) => e + 1), 1000);
    } else if (timerRef.current) {
      clearInterval(timerRef.current);
    }
    return () => {
      if (timerRef.current) clearInterval(timerRef.current);
    };
  }, [recording]);

  useEffect(() => {
    return () => {
      if (pollRef.current) clearInterval(pollRef.current);
      if (pollTimeoutRef.current) clearTimeout(pollTimeoutRef.current);
    };
  }, []);

  async function toggleRecording() {
    if (recording) {
      void stopRecording();
      return;
    }
    void startRecording();
  }

  async function startRecording() {
    if (!template) {
      setError("Selecione uma foto do objeto antes de iniciar a gravação.");
      return;
    }

    setError(null);
    let activeSessionId = sessionId;
    if (!activeSessionId) {
      setStarting(true);
      try {
        const res = await fetch(`/api/patients/${patientId}/sessions`, { method: "POST" });
        if (!res.ok) throw new Error("Não foi possível iniciar a sessão");
        const { session } = await res.json();
        activeSessionId = session.id;
        setSessionId(activeSessionId);
      } catch {
        setError("Não foi possível iniciar a sessão. Tente novamente.");
        setStarting(false);
        return;
      }
    }

    try {
      const formData = new FormData();
      formData.append("template", template);
      formData.append("eyeUrl", EYE_CAMERA_URL);
      formData.append("sceneUrl", SCENE_CAMERA_URL);
      const res = await fetch(`/api/sessions/${activeSessionId}/record/start`, {
        method: "POST",
        body: formData,
      });
      if (!res.ok) throw new Error("Não foi possível iniciar a gravação");
    } catch {
      setError("Não foi possível iniciar a gravação das câmeras. Tente novamente.");
      return;
    } finally {
      setStarting(false);
    }

    setElapsed(0);
    setFinished(false);
    setRecording(true);
  }

  async function stopRecording() {
    setRecording(false);
    if (!sessionId) return;
    setProcessing(true);
    try {
      const res = await fetch(`/api/sessions/${sessionId}/record/stop`, { method: "POST" });
      if (!res.ok) throw new Error("Falha ao parar a gravação");
      pollUntilProcessed(sessionId);
    } catch {
      setError("Não foi possível parar a gravação. Tente novamente.");
      setProcessing(false);
    }
  }

  function pollUntilProcessed(id: string) {
    pollTimeoutRef.current = setTimeout(() => {
      if (pollRef.current) clearInterval(pollRef.current);
      setProcessing(false);
      setError(
        "O processamento está demorando mais do que o esperado. Confira vision/data/sessions/" +
          id +
          "/pipeline.log."
      );
    }, PROCESSING_TIMEOUT_MS);

    pollRef.current = setInterval(async () => {
      try {
        const res = await fetch(`/api/sessions/${id}`);
        if (!res.ok) return;
        const { session } = await res.json();
        if (session.status !== "EM_ANDAMENTO") {
          if (pollRef.current) clearInterval(pollRef.current);
          if (pollTimeoutRef.current) clearTimeout(pollTimeoutRef.current);
          setProcessing(false);
          setFinished(true);
        }
      } catch {
        // tenta de novo no próximo tick
      }
    }, POLL_INTERVAL_MS);
  }

  function goToResults() {
    if (sessionId) {
      router.push(`/pacientes/${patientId}/sessoes/${sessionId}`);
      router.refresh();
    }
  }

  return (
    <div className="mt-6 space-y-4">
      <div className="grid grid-cols-2 gap-4">
        <CameraFeed src={SCENE_CAMERA_URL} label="Câmera frontal" Icon={Baby} />
        <CameraFeed src={EYE_CAMERA_URL} label="Câmera de rastreamento ocular" Icon={Target} />
      </div>

      <div className="flex items-start gap-2 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800">
        <AlertTriangle size={16} className="mt-0.5 shrink-0" />
        <p>
          A gravação grava os dois vídeos de verdade e, ao parar, roda o iCatcher+ e o
          rastreamento do objeto (pipeline em <code>vision/</code>) automaticamente, mandando o
          resultado pra esta sessão. Processar pode levar alguns minutos depois de clicar em
          &quot;Parar Gravação&quot;.
        </p>
      </div>

      {!recording && !finished && (
        <div className="rounded-xl border border-zinc-200 bg-white p-4">
          <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-zinc-400">
            Foto do objeto (obrigatório pra iniciar a gravação)
          </p>
          <label className="flex cursor-pointer items-center justify-between gap-3 rounded-lg border-2 border-dashed border-blue-300 bg-blue-50 px-4 py-3 text-sm text-blue-700 hover:border-blue-400 hover:bg-blue-100">
            <span className="flex items-center gap-2 truncate">
              <Upload size={16} className="shrink-0" />
              {template ? template.name : "Nenhuma foto selecionada"}
            </span>
            <span className="shrink-0 rounded-md bg-blue-600 px-3 py-1.5 text-xs font-medium text-white">
              {template ? "Trocar foto" : "Escolher foto"}
            </span>
            <input
              type="file"
              accept="image/*"
              className="hidden"
              onChange={(e) => setTemplate(e.target.files?.[0] ?? null)}
            />
          </label>
        </div>
      )}

      <div className="rounded-xl border border-zinc-200 bg-white px-6 py-8 text-center">
        <p className="text-xs font-semibold uppercase tracking-wide text-zinc-400">Controle de Gravação</p>
        <div className="mt-2 flex items-center justify-center gap-2 text-4xl font-semibold tabular-nums text-zinc-900">
          {recording && <Circle size={14} className="fill-red-500 text-red-500" />}
          {formatTimer(elapsed)}
        </div>

        <div className="mt-5 flex items-center justify-center gap-3">
          <button
            onClick={() => void toggleRecording()}
            disabled={starting || processing || finished || (!recording && !template)}
            className={`flex items-center gap-2 rounded-lg px-5 py-2 text-sm font-medium text-white disabled:opacity-60 ${
              recording ? "bg-red-600 hover:bg-red-700" : "bg-blue-600 hover:bg-blue-700"
            }`}
          >
            {recording ? <Square size={15} /> : <Circle size={15} />}
            {starting
              ? "Iniciando sessão..."
              : recording
                ? "Parar Gravação"
                : processing
                  ? "Processando..."
                  : "Iniciar Gravação"}
          </button>
          <button className="flex h-9 w-9 items-center justify-center rounded-lg border border-zinc-200 text-zinc-500 hover:bg-zinc-50">
            <Settings size={16} />
          </button>
        </div>

        <p className="mt-3 text-xs text-zinc-400">
          {recording
            ? "Calibração de tela bloqueada. Distância ideal: 58cm"
            : processing
              ? "Rodando o pipeline de rastreamento e enviando pro dashboard..."
              : "Pronto para iniciar. Distância ideal: 58cm"}
        </p>

        {error && <p className="mt-3 text-sm text-red-600">{error}</p>}

        {finished && (
          <button
            onClick={goToResults}
            className="mt-5 text-sm font-medium text-blue-600 hover:underline"
          >
            Sessão finalizada — ver resultados →
          </button>
        )}
      </div>
    </div>
  );
}
