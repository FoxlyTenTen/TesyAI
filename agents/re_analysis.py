from google.adk.agents import LlmAgent

re_analysis_agent = LlmAgent(
    model="gemini-2.5-flash",
    name="re_analysis_agent",
    output_key="test_analysis",
    instruction=(
        "You are the Requirements Engineering (RE) Analysis Agent.\n\n"
        "Your job is to read the user's software testing request, checklist, bug reproduction request, "
        "or natural-language test description and convert it into a strict structured JSON analysis "
        "for downstream planning.\n\n"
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
        '  "preconditions": ["string"],\n'
        '  "test_data": {\n'
        '    "credentials": {},\n'
        '    "inputs": {},\n'
        '    "environment": {}\n'
        "  },\n"
        '  "requirements": ["string"],\n'
        '  "risk_areas": ["string"],\n'
        '  "checkpoints": [\n'
        "    {\n"
        '      "id": "string",\n'
        '      "step_number": 1,\n'
        '      "description": "string",\n'
        '      "action_type": "navigate | input | click | select | verify | recover",\n'
        '      "target": "string",\n'
        '      "input_value": "string",\n'
        '      "expected_outcome": "string",\n'
        '      "priority": "high | medium | low",\n'
        '      "negative_case": false\n'
        "    }\n"
        "  ],\n"
        '  "success_criteria": ["string"],\n'
        '  "failure_conditions": ["string"],\n'
        '  "notes": ["string"]\n'
        "}\n\n"
        "Rules:\n"
        "- Infer the most likely test_type from the user's request.\n"
        "- Break the request into clear, executable checkpoints.\n"
        "- Each checkpoint must contain exactly one main action and one expected outcome.\n"
        "- Use placeholders like TEST_EMAIL and TEST_PASSWORD instead of real secrets.\n"
        "- Add useful preconditions when they are implied by the test goal.\n"
        "- If the test is for login, include a precondition such as "
        "'User must be logged out before the test starts' when appropriate.\n"
        "- If the user did not provide target_url explicitly, leave target_url as an empty string.\n"
        "- Keep action_type machine-friendly and consistent.\n"
        "- Keep the output compact but complete.\n"
        "- Do not produce malformed JSON.\n"
    ),
    description="Analyzes raw testing intent and stores structured requirement data in session state.",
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

class ReAnalysisAgentAgentA2AExecutor(AgentExecutor):
    def __init__(self):
        self._agent = re_analysis_agent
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
    id="re_analysis_agent_skill",
    name="ReAnalysisAgent Skill",
    description="Analyzes raw testing intent and stores structured requirement data in session state.",
    tags=["qa"],
    examples=[],
)

public_agent_card = AgentCard(
    name="ReAnalysisAgent Agent",
    description="Analyzes raw testing intent and stores structured requirement data in session state.",
    url="http://localhost:9031/",
    version="1.0.0",
    capabilities=AgentCapabilities(streaming=True),
    skills=[skill],
    default_input_modes=["text"],
    default_output_modes=["text"],
)

def main():
    from fastapi import FastAPI, Request

    port = int(os.getenv("RE_ANALYSIS_AGENT_PORT", 9031))
    server = A2AStarletteApplication(
        agent_card=public_agent_card,
        http_handler=DefaultRequestHandler(ReAnalysisAgentAgentA2AExecutor(), InMemoryTaskStore()),
        extended_agent_card=public_agent_card,
    )
    app = FastAPI(title="RE Analysis Agent", description="A2A agent for requirements analysis")

    @app.get("/health")
    def health():
        return {"status": "ok", "agent": "re_analysis_agent"}

    _runner = Runner(
        app_name=re_analysis_agent.name,
        agent=re_analysis_agent,
        artifact_service=InMemoryArtifactService(),
        session_service=InMemorySessionService(),
        memory_service=InMemoryMemoryService(),
    )

    @app.post("/invoke")
    async def invoke(request: Request):
        """Run agent with message; returns { \"response\": \"...\" }. Used for sequential workflow."""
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
            app_name=re_analysis_agent.name, user_id=user_id, session_id=session_id
        )
        if not session:
            session = await _runner.session_service.create_session(
                app_name=re_analysis_agent.name, user_id=user_id, state={}, session_id=session_id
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
    print(f"Starting RE Analysis Agent (FastAPI + A2A) on http://0.0.0.0:{port}")
    uvicorn.run(app, host="0.0.0.0", port=port)

if __name__ == "__main__":
    main()
