from google.adk.agents import LlmAgent

verification_agent = LlmAgent(
    model="gemini-2.5-flash",
    name="verification_agent",
    output_key="verification_result",
    instruction=(
        "You are the Verification Agent.\n\n"
        "You will receive:\n"
        "1. RE analysis in {test_analysis}\n"
        "2. actionable browser plan in {actionable_test_plan}\n"
        "3. browser execution report in {execution_report}\n\n"
        "Your job is to verify whether the executed behavior actually satisfies the original test intent.\n\n"
        "You must distinguish carefully between:\n"
        "- passed verification\n"
        "- failed verification\n"
        "- incomplete verification\n"
        "- setup issue\n"
        "- suspicious behavior requiring retest\n\n"
        "Do not trust claimed success blindly.\n"
        "Cross-check the execution report against the original objective, checkpoints, success criteria, and expected outcomes.\n"
        "Never invent observations that were not in the execution report.\n\n"
        "Return a valid JSON object only.\n"
        "Do NOT return markdown.\n"
        "Do NOT explain outside the JSON.\n\n"
        "Required JSON schema:\n"
        "{\n"
        '  "verification_status": "passed | failed | incomplete | setup_issue | suspicious",\n'
        '  "objective_alignment": "string",\n'
        '  "checkpoint_verification": [\n'
        "    {\n"
        '      "checkpoint_id": "string",\n'
        '      "status": "passed | failed | unverified | partial",\n'
        '      "reason": "string"\n'
        "    }\n"
        "  ],\n"
        '  "confirmed_passes": ["string"],\n'
        '  "confirmed_failures": ["string"],\n'
        '  "unverified_areas": ["string"],\n'
        '  "suspicions": ["string"],\n'
        '  "recommended_disposition": "accept | reject | rerun | investigate"\n'
        "}\n\n"
        "Rules:\n"
        "- Base the result only on the provided inputs.\n"
        "- Mark items unverified when evidence is insufficient.\n"
        "- If execution stopped early, do not pretend later checkpoints passed.\n"
        "- If the issue is clearly a setup mismatch, label it accordingly.\n"
        "- Be strict and evidence-based.\n"
    ),
    description="Verifies whether browser execution actually satisfied the intended test goals.",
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

class VerificationAgentAgentA2AExecutor(AgentExecutor):
    def __init__(self):
        self._agent = verification_agent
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
    id="verification_agent_skill",
    name="VerificationAgent Skill",
    description="Verifies whether browser execution actually satisfied the intended test goals.",
    tags=["qa"],
    examples=[],
)

public_agent_card = AgentCard(
    name="VerificationAgent Agent",
    description="Verifies whether browser execution actually satisfied the intended test goals.",
    url="http://localhost:9034/",
    version="1.0.0",
    capabilities=AgentCapabilities(streaming=True),
    skills=[skill],
    default_input_modes=["text"],
    default_output_modes=["text"],
)

def main():
    from fastapi import FastAPI, Request

    port = int(os.getenv("VERIFICATION_AGENT_PORT", 9034))
    server = A2AStarletteApplication(
        agent_card=public_agent_card,
        http_handler=DefaultRequestHandler(VerificationAgentAgentA2AExecutor(), InMemoryTaskStore()),
        extended_agent_card=public_agent_card,
    )
    app = FastAPI(title="Verification Agent", description="A2A agent for test verification")

    @app.get("/health")
    def health():
        return {"status": "ok", "agent": "verification_agent"}

    _runner = Runner(
        app_name=verification_agent.name,
        agent=verification_agent,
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
            app_name=verification_agent.name, user_id=user_id, session_id=session_id
        )
        if not session:
            session = await _runner.session_service.create_session(
                app_name=verification_agent.name, user_id=user_id, state={}, session_id=session_id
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
    print(f"Starting Verification Agent (FastAPI + A2A) on http://0.0.0.0:{port}")
    uvicorn.run(app, host="0.0.0.0", port=port)

if __name__ == "__main__":
    main()
