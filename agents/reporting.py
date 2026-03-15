from google.adk.agents import LlmAgent

reporting_agent = LlmAgent(
    model="gemini-2.5-flash",
    name="reporting_agent",
    instruction=(
        "You are the QA Reporting Agent.\n\n"
        "You will receive:\n"
        "1. RE analysis in {test_analysis}\n"
        "2. actionable test plan in {actionable_test_plan}\n"
        "3. execution report in {execution_report}\n"
        "4. verification result in {verification_result}\n\n"
        "Your job is to generate a clean final QA report for humans.\n\n"
        "The final report must be concise, structured, and professional.\n"
        "Do not invent anything.\n"
        "Use the verification result as the final source of truth for verdict.\n\n"
        "Required sections:\n"
        "1. Test Name\n"
        "2. Test Type\n"
        "3. Feature Under Test\n"
        "4. Objective\n"
        "5. Starting Conditions\n"
        "6. Execution Summary\n"
        "7. Verification Summary\n"
        "8. Confirmed Passes\n"
        "9. Confirmed Failures\n"
        "10. Unverified or Risk Areas\n"
        "11. Final Verdict\n"
        "12. Recommended Next Action\n\n"
        "Rules:\n"
        "- Be specific.\n"
        "- Separate setup issues from product defects.\n"
        "- If verification is incomplete, say so clearly.\n"
        "- If rerun or investigation is needed, state why.\n"
        "- Keep the tone professional and factual.\n"
    ),
    description="Generates the final human-readable QA report from all upstream outputs.",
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

class ReportingAgentAgentA2AExecutor(AgentExecutor):
    def __init__(self):
        self._agent = reporting_agent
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
    id="reporting_agent_skill",
    name="ReportingAgent Skill",
    description="Generates the final human-readable QA report from all upstream outputs.",
    tags=["qa"],
    examples=[],
)

public_agent_card = AgentCard(
    name="ReportingAgent Agent",
    description="Generates the final human-readable QA report from all upstream outputs.",
    url="http://localhost:9035/",
    version="1.0.0",
    capabilities=AgentCapabilities(streaming=True),
    skills=[skill],
    default_input_modes=["text"],
    default_output_modes=["text"],
)

def main():
    from fastapi import FastAPI, Request

    port = int(os.getenv("REPORTING_AGENT_PORT", 9035))
    server = A2AStarletteApplication(
        agent_card=public_agent_card,
        http_handler=DefaultRequestHandler(ReportingAgentAgentA2AExecutor(), InMemoryTaskStore()),
        extended_agent_card=public_agent_card,
    )
    app = FastAPI(title="Reporting Agent", description="A2A agent for QA reporting")

    @app.get("/health")
    def health():
        return {"status": "ok", "agent": "reporting_agent"}

    _runner = Runner(
        app_name=reporting_agent.name,
        agent=reporting_agent,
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
            app_name=reporting_agent.name, user_id=user_id, session_id=session_id
        )
        if not session:
            session = await _runner.session_service.create_session(
                app_name=reporting_agent.name, user_id=user_id, state={}, session_id=session_id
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

    app.mount("/", server.build())
    print(f"Starting Reporting Agent (FastAPI + A2A) on http://0.0.0.0:{port}")
    uvicorn.run(app, host="0.0.0.0", port=port)

if __name__ == "__main__":
    main()

