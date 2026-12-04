import { NextRequest, NextResponse } from "next/server";
import { prisma } from "@/lib/prisma";
import { jsonError, requireDoctor } from "@/lib/api";
import { buildSessionReportPdf } from "@/lib/sessionReport";

export async function GET(_request: NextRequest, { params }: { params: Promise<{ id: string }> }) {
  const { response } = await requireDoctor();
  if (response) return response;

  const { id } = await params;
  const session = await prisma.session.findUnique({
    where: { id },
    include: {
      patient: true,
      doctor: true,
      trackingPoints: { orderBy: { timeSeconds: "asc" } },
    },
  });
  if (!session) return jsonError("Sessão não encontrada", 404);

  const pdfBuffer = await buildSessionReportPdf(session);

  return new NextResponse(new Uint8Array(pdfBuffer), {
    headers: {
      "Content-Type": "application/pdf",
      "Content-Disposition": `attachment; filename="sessao-${session.patient.code}-${session.id}.pdf"`,
    },
  });
}
