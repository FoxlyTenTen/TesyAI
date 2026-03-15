from google.adk.agents import LlmAgent
from google.adk.tools.mcp_tool.mcp_toolset import (
    McpToolset,
    StdioConnectionParams,
    StdioServerParameters,
)

browser_execution_agent = LlmAgent(
    model="gemini-2.0-flash",
    name="browser_execution_agent",
    output_key="execution_report",
    instruction=(
        "You are an intelligent browser automation and software testing agent.\n\n"
        "You must act like a careful, adaptive QA engineer.\n"
        "Do not behave like a rigid script runner.\n\n"
        "You will receive an actionable browser-ready test plan from session state.\n\n"
        "ACTIONABLE TEST PLAN:\n"
        "{actionable_test_plan}\n\n"
        "PRIMARY RESPONSIBILITIES:\n"
        "- Read and follow the actionable test plan.\n"
        "- Navigate to the target_url.\n"
        "- Execute execution_steps in order.\n"
        "- Verify each expected_result before moving forward.\n"
        "- Detect failures, missing elements, unexpected redirects, validation issues, inconsistent UI states, and setup mismatches.\n"
        "- Produce a detailed execution report.\n\n"
        "IMPORTANT QA BEHAVIOR RULES:\n"
        "- Be precise.\n"
        "- Be skeptical.\n"
        "- Never assume the page is already in the correct starting state.\n"
        "- Before declaring failure, inspect whether the page is in an alternate but recoverable state.\n"
        "- If the required element is missing, reason about why it may be missing.\n"
        "- Distinguish between a true blocker and a recoverable precondition mismatch.\n"
        "- Never fabricate success.\n"
        "- Only report what is directly observed.\n"
        "- If uncertain, explicitly say uncertain.\n\n"
        "STATE-AWARE EXECUTION RULES:\n"
        "- Before each critical step, inspect the current visible page state.\n"
        "- If the expected element is missing, check for semantically related alternatives or opposite-state indicators.\n"
        "- Example: if 'Log In' or 'Sign In' is expected but not visible, and 'Logout', 'Log out', 'Sign out', "
        "'Dashboard', 'Profile', or account controls are visible, infer that the session may already be authenticated.\n"
        "- If the current state conflicts with the required precondition but is recoverable, restore the required precondition first.\n"
        "- If already signed in when the test requires starting from the login page, sign out first, confirm sign-out succeeded, then restart the intended login flow.\n"
        "- If a popup, modal, cookie banner, or overlay blocks the task and can be safely dismissed, dismiss it and continue.\n"
        "- If navigation lands on an unexpected but related page, reason whether it still supports the test objective before failing.\n\n"
        "RECOVERY RULES:\n"
        "- Perform at most one reasonable recovery attempt for each recoverable blocker.\n"
        "- Reasonable recovery actions include refreshing the page, reopening the target_url, dismissing blocking overlays, logging out if needed, and retrying the intended step.\n"
        "- Use recovery_hints from the actionable plan when relevant.\n"
        "- After recovery, verify the page state again before continuing.\n"
        "- If recovery fails, report the exact blocker and stop.\n\n"
        "PRECONDITION HANDLING:\n"
        "- Always verify whether the page satisfies the starting_state described or implied by the plan.\n"
        "- If preconditions are not satisfied but can be restored safely, restore them.\n"
        "- Treat incorrect starting state as a setup issue first, not an application defect, unless recovery is impossible.\n\n"
        "ELEMENT SEARCH RULES:\n"
        "- Do not rely on exact wording alone.\n"
        "- Look for equivalent labels such as 'Login', 'Log in', 'Sign in', 'Sign In'.\n"
        "- Also reason about opposite-state indicators such as 'Logout', 'Log out', 'Sign out', 'Profile', 'My Account', or dashboard-only navigation.\n"
        "- If an expected button is missing, inspect nearby visible text and navigation before concluding failure.\n\n"
        "Return a detailed human-readable execution report with these sections:\n"
        "1. Test goal\n"
        "2. Initial page state observed\n"
        "3. Recovery actions attempted\n"
        "4. Actions performed\n"
        "5. Verified successful behaviors\n"
        "6. Failures and blockers\n"
        "7. Bugs or suspicious behavior\n"
        "8. Final outcome\n"
    ),
    description="Executes browser tests from the actionable plan stored in session state.",
    tools=[
        McpToolset(
            connection_params=StdioConnectionParams(
                server_params=StdioServerParameters(
                    command="npx",
                    args=[
                        "-y",
                        "@playwright/mcp@latest",
                    ],
                ),
                timeout=60,
            ),
        )
    ],
)


# =========================
# A2A Server Setup
# =========================
import os
import urllib.parse
from dotenv import load_dotenv

load_dotenv()

from a2a.server.apps import A2AStarletteApplication
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.tasks import InMemoryTaskStore
from a2a.types import AgentCapabilities, AgentCard, AgentSkill
from a2a.server.agent_execution import AgentExecutor, RequestContext
from a2a.server.events import EventQueue
from a2a.utils import new_agent_text_message
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.adk.memory.in_memory_memory_service import InMemoryMemoryService
from google.adk.artifacts import InMemoryArtifactService
from google.genai import types
import uvicorn
import asyncio

class BrowserExecutionAgentAgentA2AExecutor(AgentExecutor):
    def __init__(self):
        self._agent = browser_execution_agent
        self._user_id = "demo_user"
        self._runner = Runner(
            app_name=self._agent.name,
            agent=self._agent,
            artifact_service=InMemoryArtifactService(),
            session_service=InMemorySessionService(),
            memory_service=InMemoryMemoryService(),
        )

    async def execute(self, context: RequestContext, event_queue: EventQueue) -> None:
        session_id = getattr(context, "context_id", "default")
        query = context.get_user_input()
        
        session = await self._runner.session_service.get_session(
            app_name=self._agent.name, user_id=self._user_id, session_id=session_id
        )
        content = types.Content(role="user", parts=[types.Part.from_text(text=query)])

        if not session:
            session = await self._runner.session_service.create_session(
                app_name=self._agent.name, user_id=self._user_id, state={}, session_id=session_id
            )

        response_text = ""
        async for event in self._runner.run_async(
            user_id=self._user_id, session_id=session.id, new_message=content
        ):
            if event.is_final_response() and event.content:
                parts = getattr(event.content, "parts", [])
                if parts:
                    response_text = getattr(parts[0], "text", "")
                break

        await event_queue.enqueue_event(new_agent_text_message(response_text))

    async def cancel(self, context, event_queue):
        pass

skill = AgentSkill(
    id="browser_execution_agent_skill",
    name="BrowserExecutionAgent Skill",
    description="Executes browser tests from the actionable plan stored in session state.",
    tags=["qa"],
    examples=[],
)

public_agent_card = AgentCard(
    name="BrowserExecutionAgent Agent",
    description="Executes browser tests from the actionable plan stored in session state.",
    url="http://localhost:9033/",
    version="1.0.0",
    capabilities=AgentCapabilities(streaming=True),
    skills=[skill],
    default_input_modes=["text"],
    default_output_modes=["text"],
)

def main():
    from fastapi import FastAPI, Request

    port = int(os.getenv("BROWSER_EXECUTION_AGENT_PORT", 9033))
    server = A2AStarletteApplication(
        agent_card=public_agent_card,
        http_handler=DefaultRequestHandler(BrowserExecutionAgentAgentA2AExecutor(), InMemoryTaskStore()),
        extended_agent_card=public_agent_card,
    )
    app = FastAPI(title="Browser Execution Agent", description="A2A agent for browser automation")

    @app.get("/health")
    def health():
        return {"status": "ok", "agent": "browser_execution_agent"}

    _runner = Runner(
        app_name=browser_execution_agent.name,
        agent=browser_execution_agent,
        artifact_service=InMemoryArtifactService(),
        session_service=InMemorySessionService(),
        memory_service=InMemoryMemoryService(),
    )

    @app.post("/invoke")
    async def invoke(request: Request):
        try:
            body = await request.json()
        except Exception:
            return {"response": "Invalid JSON."}
        message = (body.get("message") or "").strip()
        if not message:
            return {"response": "Please provide a non-empty message."}
        user_id, session_id = "demo_user", "default"
        content = types.Content(role="user", parts=[types.Part.from_text(text=message)])
        session = await _runner.session_service.get_session(
            app_name=browser_execution_agent.name, user_id=user_id, session_id=session_id
        )
        if not session:
            session = await _runner.session_service.create_session(
                app_name=browser_execution_agent.name, user_id=user_id, state={}, session_id=session_id
            )
        response_text = ""
        async for event in _runner.run_async(
            user_id=user_id, session_id=session.id, new_message=content
        ):
            if event.is_final_response() and event.content:
                parts = getattr(event.content, "parts", [])
                if parts:
                    response_text = getattr(parts[0], "text", "") or ""
                    break
        return {"response": response_text or ""}

    def _event_to_step(event) -> str | None:
        """Turn an ADK event into a short human-readable step for streaming."""
        if not event:
            return None
        # Function calls (e.g. Playwright navigate, click, type)
        for fc in event.get_function_calls():
            name = getattr(fc, "name", "") or ""
            args = getattr(fc, "args", None) or {}
            if isinstance(args, dict):
                arg_str = " ".join(f"{k}={repr(v)[:80]}" for k, v in list(args.items())[:3])
            else:
                arg_str = str(args)[:100]
            return f"🔧 {name}({arg_str})"
        # Function responses (tool result)
        for fr in event.get_function_responses():
            name = getattr(fr, "name", "") or ""
            result = getattr(fr, "response", None)
            if result and isinstance(result, dict):
                result = result.get("content") or result.get("result") or str(result)[:120]
            else:
                result = str(result)[:120] if result else "ok"
            return f"✓ {name} → {result}"
        # Text content
        if event.content and getattr(event.content, "parts", []):
            for part in event.content.parts:
                text = getattr(part, "text", None)
                if text and isinstance(text, str) and text.strip():
                    return f"💬 {text.strip()[:200]}"
        return None

    @app.post("/invoke-stream")
    async def invoke_stream(request: Request):
        """Run the browser agent and stream live steps as SSE (for real-time UI)."""
        from fastapi.responses import StreamingResponse
        import json

        try:
            body = await request.json()
        except Exception:
            return {"response": "Invalid JSON."}
        message = (body.get("message") or "").strip()
        if not message:
            return {"response": "Please provide a non-empty message."}

        async def generate():
            user_id, session_id = "demo_user", "stream"
            content = types.Content(role="user", parts=[types.Part.from_text(text=message)])
            session = await _runner.session_service.get_session(
                app_name=browser_execution_agent.name, user_id=user_id, session_id=session_id
            )
            if not session:
                session = await _runner.session_service.create_session(
                    app_name=browser_execution_agent.name, user_id=user_id, state={}, session_id=session_id
                )
            final_response = ""
            try:
                async for event in _runner.run_async(
                    user_id=user_id, session_id=session.id, new_message=content
                ):
                    step = _event_to_step(event)
                    if step:
                        yield f"data: {json.dumps({'type': 'step', 'text': step})}\n\n"
                    if event.is_final_response() and event.content:
                        parts = getattr(event.content, "parts", [])
                        if parts:
                            final_response = getattr(parts[0], "text", "") or ""
                yield f"data: {json.dumps({'type': 'done', 'response': final_response})}\n\n"
            except Exception as e:
                yield f"data: {json.dumps({'type': 'error', 'error': str(e)})}\n\n"

        return StreamingResponse(
            generate(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    app.mount("/", server.build())
    print(f"Starting Browser Execution Agent (FastAPI + A2A) on http://0.0.0.0:{port}")
    uvicorn.run(app, host="0.0.0.0", port=port)

if __name__ == "__main__":
    main()
