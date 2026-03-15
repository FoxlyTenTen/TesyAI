import { NextRequest } from "next/server";

const ORCHESTRATOR_URL = process.env.ORCHESTRATOR_URL || "http://localhost:9000";

export async function POST(request: NextRequest) {
  const body = await request.json();
  const res = await fetch(`${ORCHESTRATOR_URL}/api/run-qa-workflow-stream`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok || !res.body) {
    return new Response(
      JSON.stringify({ error: res.statusText || "Stream failed" }),
      { status: res.status, headers: { "Content-Type": "application/json" } }
    );
  }
  return new Response(res.body, {
    status: 200,
    headers: {
      "Content-Type": "text/event-stream",
      "Cache-Control": "no-cache",
      "X-Accel-Buffering": "no",
    },
  });
}
