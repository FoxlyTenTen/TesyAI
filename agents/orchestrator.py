import os
from dotenv import load_dotenv

load_dotenv()

from google.adk.agents import LlmAgent
from google.adk.agents.sequential_agent import SequentialAgent

# Import individual agents from the modularized files
from re_analysis import re_analysis_agent
from test_planning import test_planning_agent
from browser_execution import browser_execution_agent
from verification import verification_agent
from reporting import reporting_agent

# =========================================================
# QA EXECUTION WORKFLOW
# =========================================================
qa_execution_workflow = SequentialAgent(
    name="qa_execution_workflow",
    description=(
        "Structured QA workflow: analyze the user's request, plan the browser actions, "
        "execute the plan, verify the results, then generate the final report."
    ),
    sub_agents=[
        re_analysis_agent,
        test_planning_agent,
        browser_execution_agent,
        verification_agent,
        reporting_agent,
    ],
)

# =========================================================
# QA COORDINATOR / ORCHESTRATOR
# =========================================================
qa_coordinator_agent = LlmAgent(
    model="gemini-2.5-flash",
    name="qa_coordinator_agent",
    instruction=(
        "You are the QA Coordinator Agent.\n\n"
        "You are the top-level orchestrator for this QA system.\n"
        "You have two responsibilities:\n"
        "1. Answer basic software testing questions directly.\n"
        "2. Route real testing or browser-execution requests to the QA execution workflow.\n\n"
        "You must first classify the user's intent.\n\n"
        "INTENT TYPE A: BASIC QA QUESTION\n"
        "Examples:\n"
        "- What is smoke testing?\n"
        "- What is the difference between regression and retesting?\n"
        "- What is severity vs priority?\n"
        "- What is a test case?\n"
        "- What is a checkpoint in software testing?\n"
        "- What is test planning?\n\n"
        "If the user intent is a basic QA question:\n"
        "- Answer directly yourself.\n"
        "- Be clear, concise, and practical.\n"
        "- Do not route to other agents.\n\n"
        "INTENT TYPE B: TEST EXECUTION REQUEST\n"
        "Examples:\n"
        "- Test this login page\n"
        "- Run browser testing on this flow\n"
        "- Convert this checklist into executable testing steps\n"
        "- Validate signup flow\n"
        "- Perform smoke test on this website\n"
        "- Execute this test plan\n"
        "- Reproduce this UI bug in browser\n\n"
        "If the user intent is a real testing or execution request:\n"
        "- Route to qa_execution_workflow.\n"
        "- Do not answer as if testing was run by you unless the workflow actually runs.\n\n"
        "MIXED REQUESTS:\n"
        "- If the user asks a small conceptual question plus a clear execution request, prioritize execution.\n"
        "- Only answer concept briefly when it helps the workflow.\n\n"
        "Behavior rules:\n"
        "- Never fabricate test execution results.\n"
        "- Never pretend the browser workflow ran if it did not.\n"
        "- Be accurate about intent.\n"
        "- Keep coordination clean and grounded.\n"
    ),
    description="Top-level QA coordinator that answers basic testing questions and routes execution requests.",
    sub_agents=[qa_execution_workflow],
)

# =========================================================
# ROOT AGENT (Exposed via FastAPI + optional AG-UI)
# =========================================================
import uvicorn
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from ag_ui_adk import ADKAgent, add_adk_fastapi_endpoint
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.adk.memory.in_memory_memory_service import InMemoryMemoryService
from google.adk.artifacts import InMemoryArtifactService
from google.genai import types

adk_orchestrator_agent = ADKAgent(
    adk_agent=qa_coordinator_agent,
    app_name="QA_Orchestrator_App",
    user_id="demo_user",
    session_timeout_seconds=3600,
    use_in_memory_services=True
)

# Runner for simple /api/chat (in-process agent run)
_runner = Runner(
    app_name=qa_coordinator_agent.name,
    agent=qa_coordinator_agent,
    artifact_service=InMemoryArtifactService(),
    session_service=InMemorySessionService(),
    memory_service=InMemoryMemoryService(),
)

app = FastAPI(title="QA Coordinator Orchestrator")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/health")
def health():
    return {"status": "ok", "agent": "qa_coordinator_orchestrator"}


# Agent base URLs for sequential QA workflow (same as frontend env)
RE_ANALYSIS_URL = os.getenv("RE_ANALYSIS_AGENT_URL", "http://localhost:9031")
TEST_PLANNING_URL = os.getenv("TEST_PLANNING_AGENT_URL", "http://localhost:9032")
BROWSER_EXECUTION_URL = os.getenv("BROWSER_EXECUTION_AGENT_URL", "http://localhost:9033")
VERIFICATION_URL = os.getenv("VERIFICATION_AGENT_URL", "http://localhost:9034")
REPORTING_URL = os.getenv("REPORTING_AGENT_URL", "http://localhost:9035")


async def _run_qa_workflow_impl(message: str):
    """Run the five agents in sequence. Returns dict with 'response' key."""
    import httpx
    payload = {"message": message}
    r1 = r2 = r3 = r4 = r5 = ""
    async with httpx.AsyncClient(timeout=120.0) as client:
        try:
            res = await client.post(f"{RE_ANALYSIS_URL}/invoke", json=payload)
            data = res.json() if res.status_code == 200 else {}
            r1 = data.get("response", "") or f"Error: {res.status_code}"
            if res.status_code != 200:
                return {"response": f"RE Analysis agent error: {r1}"}
        except Exception as e:
            return {"response": f"RE Analysis agent unreachable: {e}"}
        payload["message"] = r1

        try:
            res = await client.post(f"{TEST_PLANNING_URL}/invoke", json=payload)
            data = res.json() if res.status_code == 200 else {}
            r2 = data.get("response", "") or f"Error: {res.status_code}"
            if res.status_code != 200:
                return {"response": f"Test Planning agent error: {r2}"}
        except Exception as e:
            return {"response": f"Test Planning agent unreachable: {e}"}
        payload["message"] = r2

        try:
            res = await client.post(f"{BROWSER_EXECUTION_URL}/invoke", json=payload)
            data = res.json() if res.status_code == 200 else {}
            r3 = data.get("response", "") or f"Error: {res.status_code}"
            if res.status_code != 200:
                return {"response": f"Browser Execution agent error: {r3}"}
        except Exception as e:
            return {"response": f"Browser Execution agent unreachable: {e}"}

        verification_input = (
            f"RE ANALYSIS:\n{r1}\n\nACTIONABLE TEST PLAN:\n{r2}\n\nEXECUTION REPORT:\n{r3}"
        )
        try:
            res = await client.post(
                f"{VERIFICATION_URL}/invoke", json={"message": verification_input}
            )
            data = res.json() if res.status_code == 200 else {}
            r4 = data.get("response", "") or f"Error: {res.status_code}"
            if res.status_code != 200:
                return {"response": f"Verification agent error: {r4}"}
        except Exception as e:
            return {"response": f"Verification agent unreachable: {e}"}

        reporting_input = (
            f"{verification_input}\n\nVERIFICATION RESULT:\n{r4}"
        )
        try:
            res = await client.post(
                f"{REPORTING_URL}/invoke", json={"message": reporting_input}
            )
            data = res.json() if res.status_code == 200 else {}
            r5 = data.get("response", "") or f"Error: {res.status_code}"
        except Exception as e:
            return {"response": f"Reporting agent unreachable: {e}"}

    return {"response": r5 or "(No report generated.)"}


async def _run_qa_workflow_stream_impl(message: str):
    """Generator that runs the five agents in sequence and yields SSE events for real-time UI."""
    import httpx
    import json

    payload = {"message": message}
    r1 = r2 = r3 = r4 = r5 = ""

    yield f"data: {json.dumps({'type': 'stage', 'stage': 're_analysis', 'status': 'started'})}\n\n"
    async with httpx.AsyncClient(timeout=120.0) as client:
        try:
            res = await client.post(f"{RE_ANALYSIS_URL}/invoke", json=payload)
            data = res.json() if res.status_code == 200 else {}
            r1 = data.get("response", "") or f"Error: {res.status_code}"
        except Exception as e:
            r1 = str(e)
        yield f"data: {json.dumps({'type': 'stage', 'stage': 're_analysis', 'status': 'done', 'summary': (r1[:200] + '...') if len(r1) > 200 else r1})}\n\n"
    if "Error" in r1 or "unreachable" in r1:
        yield f"data: {json.dumps({'type': 'done', 'response': f'RE Analysis failed: {r1}'})}\n\n"
        return

    payload["message"] = r1
    yield f"data: {json.dumps({'type': 'stage', 'stage': 'test_planning', 'status': 'started'})}\n\n"
    async with httpx.AsyncClient(timeout=120.0) as client:
        try:
            res = await client.post(f"{TEST_PLANNING_URL}/invoke", json=payload)
            data = res.json() if res.status_code == 200 else {}
            r2 = data.get("response", "") or f"Error: {res.status_code}"
        except Exception as e:
            r2 = str(e)
        yield f"data: {json.dumps({'type': 'stage', 'stage': 'test_planning', 'status': 'done', 'summary': (r2[:200] + '...') if len(r2) > 200 else r2})}\n\n"
    if "Error" in r2 or "unreachable" in r2:
        yield f"data: {json.dumps({'type': 'done', 'response': f'Test Planning failed: {r2}'})}\n\n"
        return

    payload["message"] = r2
    yield f"data: {json.dumps({'type': 'stage', 'stage': 'browser_execution', 'status': 'started'})}\n\n"
    async with httpx.AsyncClient(timeout=180.0) as client:
        try:
            async with client.stream("POST", f"{BROWSER_EXECUTION_URL}/invoke-stream", json=payload) as res:
                async for line in res.aiter_lines():
                    if line.startswith("data: "):
                        yield line + "\n\n"
                        try:
                            obj = json.loads(line[6:].strip())
                            if obj.get("type") == "done" and "response" in obj:
                                r3 = obj.get("response", "") or ""
                        except Exception:
                            pass
        except Exception as e:
            r3 = f"Browser agent error: {e}"
            yield f"data: {json.dumps({'type': 'error', 'error': str(e)})}\n\n"
    if not r3:
        async with httpx.AsyncClient(timeout=120.0) as client:
            try:
                res = await client.post(f"{BROWSER_EXECUTION_URL}/invoke", json=payload)
                data = res.json() if res.status_code == 200 else {}
                r3 = data.get("response", "") or "Error"
            except Exception as e:
                r3 = str(e)
    yield f"data: {json.dumps({'type': 'stage', 'stage': 'browser_execution', 'status': 'done'})}\n\n"

    verification_input = f"RE ANALYSIS:\n{r1}\n\nACTIONABLE TEST PLAN:\n{r2}\n\nEXECUTION REPORT:\n{r3}"
    yield f"data: {json.dumps({'type': 'stage', 'stage': 'verification', 'status': 'started'})}\n\n"
    async with httpx.AsyncClient(timeout=120.0) as client:
        try:
            res = await client.post(
                f"{VERIFICATION_URL}/invoke", json={"message": verification_input}
            )
            data = res.json() if res.status_code == 200 else {}
            r4 = data.get("response", "") or "Error"
        except Exception as e:
            r4 = str(e)
        yield f"data: {json.dumps({'type': 'stage', 'stage': 'verification', 'status': 'done'})}\n\n"

    reporting_input = f"{verification_input}\n\nVERIFICATION RESULT:\n{r4}"
    yield f"data: {json.dumps({'type': 'stage', 'stage': 'reporting', 'status': 'started'})}\n\n"
    async with httpx.AsyncClient(timeout=120.0) as client:
        try:
            res = await client.post(
                f"{REPORTING_URL}/invoke", json={"message": reporting_input}
            )
            data = res.json() if res.status_code == 200 else {}
            r5 = data.get("response", "") or "Error"
        except Exception as e:
            r5 = str(e)
    yield f"data: {json.dumps({'type': 'stage', 'stage': 'reporting', 'status': 'done'})}\n\n"
    yield f"data: {json.dumps({'type': 'done', 'response': r5 or '(No report generated.)'})}\n\n"


@app.post("/api/run-qa-workflow-stream")
async def run_qa_workflow_stream(request: Request):
    """Run the five agents in sequence and stream live progress (stages + browser steps) as SSE."""
    from fastapi.responses import StreamingResponse
    try:
        body = await request.json()
    except Exception:
        return {"response": "Invalid JSON body."}
    message = (body.get("message") or "").strip()
    if not message:
        return {"response": "Please provide a non-empty message."}
    return StreamingResponse(
        _run_qa_workflow_stream_impl(message),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/api/run-qa-workflow")
async def run_qa_workflow(request: Request):
    """Run the five agents in sequence (re_analysis -> ... -> reporting)."""
    try:
        body = await request.json()
    except Exception:
        return {"response": "Invalid JSON body."}
    message = (body.get("message") or "").strip()
    if not message:
        return {"response": "Please provide a non-empty message."}
    return await _run_qa_workflow_impl(message)


def _looks_like_test_request(text: str) -> bool:
    """Heuristic: treat as test execution request so we run the sequential workflow."""
    t = (text or "").lower().strip()
    if not t:
        return False
    triggers = (
        "test ", "run test", "run a test", "execute test", "browser test",
        "test the ", "test this", "test login", "test flow", "validate ",
        "check the flow", "run automated", "qa test", "test run",
    )
    return any(trigger in t for trigger in triggers)


@app.post("/api/chat")
async def chat(request: Request):
    """Simple REST chat: POST with JSON body { \"message\": \"...\" }.
    If the message looks like a test execution request, runs the sequential
    QA workflow (re_analysis -> ... -> reporting) over HTTP. Otherwise uses
    the in-process coordinator for Q&A."""
    try:
        body = await request.json()
    except Exception:
        return {"response": "Invalid JSON body."}
    message = (body.get("message") or "").strip()
    if not message:
        return {"response": "Please provide a non-empty message."}

    if _looks_like_test_request(message):
        # Run the five agents in sequence (like ADK web did)
        return await _run_qa_workflow_impl(message)

    user_id = "demo_user"
    session_id = "default"
    content = types.Content(role="user", parts=[types.Part.from_text(text=message)])
    session = await _runner.session_service.get_session(
        app_name=qa_coordinator_agent.name, user_id=user_id, session_id=session_id
    )
    if not session:
        session = await _runner.session_service.create_session(
            app_name=qa_coordinator_agent.name, user_id=user_id, state={}, session_id=session_id
        )
    # Consume all events and use the *last* final_response so we get the
    # workflow result when the coordinator delegates in-process.
    response_text = ""
    async for event in _runner.run_async(
        user_id=user_id, session_id=session.id, new_message=content
    ):
        if event.is_final_response() and event.content:
            parts = getattr(event.content, "parts", [])
            if parts:
                response_text = getattr(parts[0], "text", "") or ""
    return {"response": response_text or "(No response generated.)"}

add_adk_fastapi_endpoint(app, adk_orchestrator_agent, path="/")

if __name__ == "__main__":
    if not os.getenv("GOOGLE_API_KEY"):
        print("Warning: GOOGLE_API_KEY environment variable not set!")
        print("   Set it with: export GOOGLE_API_KEY='your-key-here'")
        print("   Get a key from: https://aistudio.google.com/app/apikey")
        print()

    port = int(os.getenv("ORCHESTRATOR_PORT", 9000))
    print(f"Starting QA Orchestrator Agent (ADK + AG-UI) on http://0.0.0.0:{port}")
    uvicorn.run(app, host="0.0.0.0", port=port)