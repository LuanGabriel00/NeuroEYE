import PDFDocument from "pdfkit";
import type { Doctor, Patient, Session, TrackingPoint } from "./generated/prisma/client";
import { ageInMonths, formatDate, formatDuration, genderLabels } from "./format";

export type SessionReportData = Session & {
  patient: Patient;
  doctor: Doctor | null;
  trackingPoints: TrackingPoint[];
};

const statusLabels: Record<Session["status"], string> = {
  EM_ANDAMENTO: "Em andamento",
  CONCLUIDA: "Concluída",
  EM_ANALISE: "Em Análise",
  SINALIZADA: "Sinalizada",
};

const OBJECT_COLOR = "#2563eb";
const EYE_COLOR = "#f97316";

export function buildSessionReportPdf(session: SessionReportData): Promise<Buffer> {
  return new Promise((resolve, reject) => {
    const doc = new PDFDocument({ size: "A4", margin: 50 });
    const chunks: Buffer[] = [];
    doc.on("data", (chunk) => chunks.push(chunk));
    doc.on("end", () => resolve(Buffer.concat(chunks)));
    doc.on("error", reject);

    renderSessionReport(doc, session);

    doc.end();
  });
}

function renderSessionReport(doc: PDFKit.PDFDocument, session: SessionReportData) {
  const left = doc.page.margins.left;
  const right = doc.page.width - doc.page.margins.right;

  doc.font("Helvetica-Bold").fontSize(20).fillColor("#18181b").text("NeuroTrack");
  doc.font("Helvetica").fontSize(13).fillColor("#52525b").text("Relatório de Sessão");
  doc.moveDown(0.6);
  ruleAt(doc, doc.y, left, right, "#18181b", 1);
  doc.moveDown(0.8);

  sectionTitle(doc, "Paciente");
  field(doc, "Nome", session.patient.name);
  field(doc, "Código", session.patient.code);
  field(
    doc,
    "Idade",
    `${ageInMonths(session.patient.birthDate)} meses (nascimento: ${formatDate(session.patient.birthDate)})`
  );
  field(doc, "Gênero", genderLabels[session.patient.gender]);
  field(doc, "Responsável", `${session.patient.guardianName} — ${session.patient.guardianContact}`);

  sectionTitle(doc, "Sessão");
  field(doc, "Status", statusLabels[session.status]);
  field(doc, "Início", new Date(session.startedAt).toLocaleString("pt-BR"));
  field(doc, "Duração", session.durationSeconds != null ? formatDuration(session.durationSeconds) : "—");
  field(doc, "Médica responsável", session.doctor?.name ?? "—");

  sectionTitle(doc, "Métricas");
  field(
    doc,
    "Precisão de rastreamento",
    session.trackingAccuracy != null ? `${session.trackingAccuracy.toFixed(1)}%` : "—"
  );
  field(doc, "Latência Média", session.avgLatencyMs != null ? `${session.avgLatencyMs.toFixed(0)} ms` : "—");
  field(doc, "Contagem de Sacadas", session.saccadeCount != null ? `${session.saccadeCount} eventos` : "—");
  field(
    doc,
    "Duração de Fixação",
    session.fixationDurationMs != null ? `${session.fixationDurationMs.toFixed(0)} ms` : "—"
  );

  sectionTitle(doc, "Posição do Objeto vs. Posição do Olhar");
  drawTrackingChart(doc, session.trackingPoints, left, right);

  if (session.notes) {
    sectionTitle(doc, "Observações");
    doc.font("Helvetica").fontSize(10).fillColor("#18181b").text(session.notes);
  }

  doc.moveDown(1.2);
  ruleAt(doc, doc.y, left, right, "#e4e4e7", 0.5);
  doc.moveDown(0.4);
  doc
    .font("Helvetica")
    .fontSize(8)
    .fillColor("#a1a1aa")
    .text(`Gerado em ${new Date().toLocaleString("pt-BR")} pelo NeuroTrack`);
}

function sectionTitle(doc: PDFKit.PDFDocument, title: string) {
  const left = doc.page.margins.left;
  const right = doc.page.width - doc.page.margins.right;
  doc.moveDown(0.9);
  doc.font("Helvetica-Bold").fontSize(13).fillColor("#18181b").text(title);
  doc.moveDown(0.25);
  ruleAt(doc, doc.y, left, right, "#e4e4e7", 0.5);
  doc.moveDown(0.5);
}

function field(doc: PDFKit.PDFDocument, label: string, value: string) {
  doc.font("Helvetica-Bold").fontSize(10).fillColor("#3f3f46").text(`${label}: `, { continued: true });
  doc.font("Helvetica").fillColor("#18181b").text(value);
}

function ruleAt(doc: PDFKit.PDFDocument, y: number, x0: number, x1: number, color: string, width: number) {
  doc.save();
  doc.moveTo(x0, y).lineTo(x1, y).lineWidth(width).strokeColor(color).stroke();
  doc.restore();
}

function drawTrackingChart(doc: PDFKit.PDFDocument, points: TrackingPoint[], left: number, right: number) {
  if (points.length === 0) {
    doc.font("Helvetica").fontSize(10).fillColor("#71717a").text("Sem dados de rastreamento registrados nesta sessão.");
    return;
  }

  const chartWidth = right - left;
  const chartHeight = 180;
  const top = doc.y;

  const times = points.map((p) => p.timeSeconds);
  const timeMin = Math.min(...times);
  const timeMax = Math.max(...times);
  const timeRange = timeMax - timeMin || 1;

  const scaleX = (t: number) => left + ((t - timeMin) / timeRange) * chartWidth;
  const scaleY = (v: number) => top + chartHeight - ((v + 1) / 2) * chartHeight;

  doc.save();
  doc.rect(left, top, chartWidth, chartHeight).lineWidth(0.5).strokeColor("#e4e4e7").stroke();
  doc
    .moveTo(left, scaleY(0))
    .lineTo(left + chartWidth, scaleY(0))
    .dash(2, { space: 2 })
    .lineWidth(0.5)
    .strokeColor("#e4e4e7")
    .stroke();
  doc.undash();
  doc.restore();

  drawLine(doc, points, (p) => p.objectPosition, scaleX, scaleY, OBJECT_COLOR);
  drawLine(doc, points, (p) => p.eyePosition, scaleX, scaleY, EYE_COLOR);

  doc
    .font("Helvetica")
    .fontSize(8)
    .fillColor("#71717a")
    .text("1", left - 15, top - 3, { lineBreak: false })
    .text("0", left - 15, scaleY(0) - 4, { lineBreak: false })
    .text("-1", left - 18, top + chartHeight - 3, { lineBreak: false })
    .text(`${timeMin.toFixed(1)}s`, left, top + chartHeight + 5, { lineBreak: false })
    .text(`${timeMax.toFixed(1)}s`, left + chartWidth - 25, top + chartHeight + 5, { lineBreak: false });

  const legendY = top + chartHeight + 20;
  drawLegendItem(doc, left, legendY, OBJECT_COLOR, "Objeto");
  drawLegendItem(doc, left + 90, legendY, EYE_COLOR, "Olhar");

  doc.x = left;
  doc.y = legendY + 16;
}

function drawLine(
  doc: PDFKit.PDFDocument,
  points: TrackingPoint[],
  valueOf: (p: TrackingPoint) => number,
  scaleX: (t: number) => number,
  scaleY: (v: number) => number,
  color: string
) {
  doc.save();
  doc.lineWidth(2).strokeColor(color);
  points.forEach((p, i) => {
    const x = scaleX(p.timeSeconds);
    const y = scaleY(valueOf(p));
    if (i === 0) {
      doc.moveTo(x, y);
    } else {
      doc.lineTo(x, y);
    }
  });
  doc.stroke();
  doc.restore();
}

function drawLegendItem(doc: PDFKit.PDFDocument, x: number, y: number, color: string, label: string) {
  doc.save();
  doc.rect(x, y, 10, 10).fill(color);
  doc.restore();
  doc
    .font("Helvetica")
    .fontSize(9)
    .fillColor("#3f3f46")
    .text(label, x + 15, y - 1, { lineBreak: false });
}
