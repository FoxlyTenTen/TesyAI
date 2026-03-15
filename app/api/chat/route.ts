import { NextRequest, NextResponse } from "next/server";

const ORCHESTRATOR_URL = process.env.ORCHESTRATOR_URL || "http://localhost:9000";

export async function POST(request: NextRequest) {
  try {
    const body = await request.json();
    const res = await fetch(`${ORCHESTRATOR_URL}/api/chat`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      return NextResponse.json(
        { response: data.detail || `Backend error: ${res.status}` },
        { status: res.status }
      );
    }
    return NextResponse.json(data);
  } catch (err) {
    const message = err instanceof Error ? err.message : "Failed to reach orchestrator";
    return NextResponse.json(
      { response: `Error: ${message}. Is the orchestrator running at ${ORCHESTRATOR_URL}?` },
      { status: 502 }
    );
  }
}
