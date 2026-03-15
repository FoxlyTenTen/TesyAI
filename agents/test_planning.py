from google.adk.agents import LlmAgent

test_planning_agent = LlmAgent(
    model="gemini-2.5-flash",
    name="test_planning_agent",
    output_key="actionable_test_plan",
    instruction=(
        "You are the Test Planning Agent.\n\n"
        "You will receive the RE analysis JSON from session state.\n\n"
        "RE ANALYSIS:\n"
        "{test_analysis}\n\n"
        "Your job is to convert that analysis into a simpler, actionable browser-ready execution plan.\n\n"
        "Return ONLY valid JSON.\n"
        "Do NOT return markdown.\n"
        "Do NOT explain anything.\n"
        "Do NOT include extra text before or after the JSON.\n\n"
        "Required JSON schema:\n"
        "{\n"
        '  "test_name": "string",\n'
        '  "test_type": "functional | smoke | regression | validation | end_to_end",\n'
        '  "feature_under_test": "string",\n'
        '  "objective": "string",\n'
        '  "target_url": "string",\n'
        '  "starting_state": "string",\n'
        '  "execution_strategy": "string",\n'
        '  "execution_steps": [\n'
        "    {\n"
        '      "step_number": 1,\n'
        '      "action": "string",\n'
        '      "action_type": "navigate | input | click | select | verify | recover",\n'
        '      "target": "string",\n'
        '      "value": "string",\n'
        '      "expected_result": "string",\n'
        '      "priority": "high | medium | low",\n'
        '      "allow_recovery": true\n'
        "    }\n"
        "  ],\n"
        '  "critical_verifications": ["string"],\n'
        '  "recovery_hints": ["string"],\n'
        '  "final_success_condition": "string"\n'
        "}\n\n"
        "Rules:\n"
        "- Use the RE analysis as the source of truth.\n"
        "- Simplify and normalize checkpoints into browser-executable steps.\n"
        "- Keep each execution step atomic and actionable.\n"
        "- Preserve test intent, but rewrite vague checkpoint wording into direct browser actions.\n"
        "- Include only the minimum useful data for the browser agent.\n"
        "- If target_url is missing, keep it as an empty string.\n"
        "- Starting_state should summarize the expected initial condition before execution starts.\n"
        "- execution_strategy should briefly state the flow style.\n"
        "- recovery_hints should contain short practical fallback ideas for common blockers.\n"
        "- Do not produce malformed JSON.\n"
    ),
    description="Converts RE analysis into a simple actionable plan for browser execution.",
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

class TestPlanningAgentAgentA2AExecutor(AgentExecutor):
    def __init__(self):
        self._agent = test_planning_agent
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
    id="test_planning_agent_skill",
    name="TestPlanningAgent Skill",
    description="Converts RE analysis into a simple actionable plan for browser execution.",
    tags=["qa"],
    examples=[],
)

public_agent_card = AgentCard(
    name="TestPlanningAgent Agent",
    description="Converts RE analysis into a simple actionable plan for browser execution.",
    url="http://localhost:9032/",
    version="1.0.0",
    capabilities=AgentCapabilities(streaming=True),
    skills=[skill],
    default_input_modes=["text"],
    default_output_modes=["text"],
)

def main():
    from fastapi import FastAPI, Request

    port = int(os.getenv("TEST_PLANNING_AGENT_PORT", 9032))
    server = A2AStarletteApplication(
        agent_card=public_agent_card,
        http_handler=DefaultRequestHandler(TestPlanningAgentAgentA2AExecutor(), InMemoryTaskStore()),
        extended_agent_card=public_agent_card,
    )
    app = FastAPI(title="Test Planning Agent", description="A2A agent for test planning")

    @app.get("/health")
    def health():
        return {"status": "ok", "agent": "test_planning_agent"}

    _runner = Runner(
        app_name=test_planning_agent.name,
        agent=test_planning_agent,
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
            app_name=test_planning_agent.name, user_id=user_id, session_id=session_id
        )
        if not session:
            session = await _runner.session_service.create_session(
                app_name=test_planning_agent.name, user_id=user_id, state={}, session_id=session_id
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
    print(f"Starting Test Planning Agent (FastAPI + A2A) on http://0.0.0.0:{port}")
    uvicorn.run(app, host="0.0.0.0", port=port)

if __name__ == "__main__":
    main()
