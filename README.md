# 🧪 TesyAI

> **AI agents that plan, run and verify browser tests from one plain-English request.**

![Next.js](https://img.shields.io/badge/Next.js%2016-000000?style=for-the-badge&logo=nextdotjs&logoColor=white)
![React](https://img.shields.io/badge/React%2019-20232A?style=for-the-badge&logo=react&logoColor=61DAFB)
![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?style=for-the-badge&logo=typescript&logoColor=white)
![Python](https://img.shields.io/badge/Python-3776AB?style=for-the-badge&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![Google ADK](https://img.shields.io/badge/Google%20ADK-4285F4?style=for-the-badge&logo=google&logoColor=white)
![Playwright](https://img.shields.io/badge/Playwright%20MCP-2EAD33?style=for-the-badge&logo=playwright&logoColor=white)

---

## 📝 Overview

Writing and running UI tests by hand is slow: someone has to turn a requirement into steps, click through the browser, check each result and write the report.

TesyAI hands that cycle to a team of agents. You type something like *"Test the login flow at https://example.com"*, and five agents analyse the request, plan the steps, drive a real browser, verify the outcome and write a QA report. Progress streams to the UI while the test is running.

---

## ✨ Features

- **Plain-English testing:** no test scripts needed, just describe what to check
- **Five-agent workflow:** analyse → plan → execute → verify → report
- **Real browser execution:** the execution agent controls a browser with Playwright through MCP
- **Live progress:** each stage and browser step streams to the chat through Server-Sent Events (SSE)
- **State-aware execution:** the agent is told to check the page state first (for example, already logged in) and try one recovery before reporting a blocker
- **Independent verification:** a separate agent reviews the execution report before the final verdict
- **QA assistant:** the same chat answers testing questions such as *"What is the difference between regression and retesting?"*

---

## 🏗️ Technical Architecture

```mermaid
flowchart TD
    U["User"] --> UI["Next.js 16 and React 19 UI"]
    UI --> API["Next.js API routes"]
    API --> O["QA Coordinator<br/>FastAPI and Google ADK, port 9000"]
    O -->|"QA question"| QA["Answered directly by Gemini"]
    O -->|"Test request"| A1["1. RE Analysis Agent, port 9031"]
    A1 --> A2["2. Test Planning Agent, port 9032"]
    A2 --> A3["3. Browser Execution Agent, port 9033"]
    A3 <-->|"MCP over stdio"| PW["Playwright MCP server"]
    PW <--> WEB["Website under test"]
    A3 --> A4["4. Verification Agent, port 9034"]
    A4 --> A5["5. Reporting Agent, port 9035"]
    A5 -->|"Final QA report"| UI
    A3 -.->|"Live steps (SSE)"| UI
```

### 🤖 Agents

| Agent | Model | What it does |
|---|---|---|
| **QA Coordinator** | Gemini 2.5 Flash | Answers QA questions and starts the test workflow |
| **RE Analysis** | Gemini 2.5 Flash | Turns the request into structured JSON: objective, preconditions, checkpoints, success criteria |
| **Test Planning** | Gemini 2.5 Flash | Turns the analysis into browser-ready steps |
| **Browser Execution** | Gemini 2.0 Flash | Runs the steps in a real browser with Playwright MCP |
| **Verification** | Gemini 2.5 Flash | Compares the analysis, plan and execution report |
| **Reporting** | Gemini 2.5 Flash | Writes the final QA report and recommended next action |

Each agent runs as its own FastAPI service with an A2A agent card. The orchestrator calls them in order over HTTP.

### 🔌 Orchestrator API

| Method | Endpoint | Purpose |
|---|---|---|
| `POST` | `/api/chat` | Chat, or run a test and return the final report |
| `POST` | `/api/run-qa-workflow` | Run all five agents and return the report |
| `POST` | `/api/run-qa-workflow-stream` | Same workflow with live progress (SSE) |
| `GET` | `/health` | Health check |

---

## 🛠️ Tech Stack

| Layer | Technology |
|---|---|
| **Frontend** | Next.js 16, React 19, TypeScript, Tailwind CSS 4, Lucide |
| **Backend** | Python, FastAPI, Uvicorn, HTTPX |
| **AI agents** | Google ADK, Gemini 2.5 Flash and 2.0 Flash |
| **Protocols** | MCP (browser tools), A2A (agent services), AG-UI, SSE |
| **Browser automation** | Playwright MCP |

---

## 🚀 Getting Started

**You need:** Node.js 20+, Python 3.13, and a [Google AI Studio API key](https://aistudio.google.com/app/apikey). The npm scripts use Windows paths.

```bash
git clone https://github.com/FoxlyTenTen/TesyAI.git
cd TesyAI
npm install

# Python environment (Windows)
python -m venv agents\venv
agents\venv\Scripts\pip install -r agents\requirements.txt
```

Create a `.env` file in the project root:

```env
GOOGLE_API_KEY=your_google_api_key
```

Start the UI and all six Python services together:

```bash
npm run dev
```

Open http://localhost:3000 and try: `Test the login flow at https://example.com`

---

## 📁 Project Structure

```
TesyAI/
├── agents/
│   ├── orchestrator.py        # Coordinator, workflow and SSE stream
│   ├── re_analysis.py         # Agent 1
│   ├── test_planning.py       # Agent 2
│   ├── browser_execution.py   # Agent 3 (Playwright MCP)
│   ├── verification.py        # Agent 4
│   └── reporting.py           # Agent 5
└── app/
    ├── page.tsx               # Dashboard and QA chat
    └── api/                   # Proxy routes to the orchestrator
```

---

## 📌 Current Status

The **QA Agent Chat** runs the real agent workflow. The dashboard's statistics and its separate run button are still a UI preview and are not connected to the agents yet.

---

## 👤 Author

**Mohd Adli Syukri** · [GitHub](https://github.com/FoxlyTenTen) · [LinkedIn](https://www.linkedin.com/in/adli-syukri-8a782a28a)
