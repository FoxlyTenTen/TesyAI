"use client";

import React, { useState, useEffect } from "react";
import {
  Bell,
  Play,
  CheckCircle2,
  RefreshCw,
  Hourglass,
  AlertTriangle,
  Workflow,
  ListTodo,
  Activity,
  ChevronDown,
  MessageCircle,
  Send,
} from "lucide-react";

export default function Dashboard() {
  const [requirements, setRequirements] = useState(
    "- User navigates to /login\n- User enters valid credentials (user@example.com / Password123)\n- Verify 'Dashboard' header is visible\n- Check profile dropdown contains 'Logout'\n- User clicks logout\n- Verify redirect back to /login"
  );
  const [targetUrl, setTargetUrl] = useState("https://app.example.com/login");
  const [testType, setTestType] = useState("Regression");
  const [environment, setEnvironment] = useState("Staging");

  const [isLoading, setIsLoading] = useState(false);

  // Status mapping: WAITING | RUNNING | COMPLETED
  const [agentStatuses, setAgentStatuses] = useState({
    qa: "WAITING",
    re_analysis: "WAITING",
    planning: "WAITING",
    browser: "WAITING",
    verification: "WAITING",
    reporting: "WAITING"
  });
  
  // Real-time parsed outputs
  const [stats, setStats] = useState({ passed: 0, failed: 0 });
  const [blockerContent, setBlockerContent] = useState("");
  const [recommendations, setRecommendations] = useState<string[]>([]);

  // Simple chat connected to FastAPI orchestrator
  const [chatMessages, setChatMessages] = useState<{ role: "user" | "assistant"; content: string }[]>([]);
  const [chatInput, setChatInput] = useState("");
  const [chatLoading, setChatLoading] = useState(false);

  // Real-time agent activity (streamed during test runs)
  const [liveSteps, setLiveSteps] = useState<string[]>([]);
  const [streamingStage, setStreamingStage] = useState<string | null>(null);

  const looksLikeTestRequest = (text: string) => {
    const t = text.toLowerCase().trim();
    const triggers = ["test ", "run test", "run a test", "execute test", "browser test", "test the ", "test this", "test login", "test flow", "validate ", "check the flow", "run automated", "qa test", "test run"];
    return triggers.some((trigger) => t.includes(trigger));
  };

  const handleSendChat = async () => {
    const msg = chatInput.trim();
    if (!msg || chatLoading) return;
    setChatInput("");
    setChatMessages((prev) => [...prev, { role: "user", content: msg }]);
    setChatLoading(true);
    setLiveSteps([]);
    setStreamingStage(null);

    if (looksLikeTestRequest(msg)) {
      try {
        const res = await fetch("/api/run-qa-workflow-stream", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ message: msg }),
        });
        if (!res.ok || !res.body) {
          setChatMessages((prev) => [...prev, { role: "assistant", content: `Stream failed: ${res.status}` }]);
          setChatLoading(false);
          return;
        }
        const reader = res.body.getReader();
        const decoder = new TextDecoder();
        let buffer = "";
        let finalResponse = "";
        while (true) {
          const { done, value } = await reader.read();
          if (done) break;
          buffer += decoder.decode(value, { stream: true });
          const lines = buffer.split("\n");
          buffer = lines.pop() || "";
          for (const line of lines) {
            if (!line.startsWith("data: ")) continue;
            try {
              const data = JSON.parse(line.slice(6).trim());
              if (data.type === "stage") {
                setStreamingStage(data.stage === data.status ? data.stage : data.status === "started" ? data.stage : null);
                if (data.status === "started") {
                  setLiveSteps((prev) => [...prev, `▶ ${data.stage} started`]);
                } else if (data.status === "done") {
                  setLiveSteps((prev) => [...prev, `✔ ${data.stage} done`]);
                }
              } else if (data.type === "step") {
                setLiveSteps((prev) => [...prev, data.text || ""]);
              } else if (data.type === "done" && data.response != null) {
                finalResponse = data.response;
              } else if (data.type === "error") {
                setLiveSteps((prev) => [...prev, `❌ ${data.error || "Error"}`]);
              }
            } catch {
              // skip malformed line
            }
          }
        }
        setChatMessages((prev) => [...prev, { role: "assistant", content: finalResponse || "(No response)" }]);
      } catch (err) {
        setChatMessages((prev) => [...prev, { role: "assistant", content: `Error: ${err instanceof Error ? err.message : "Request failed"}` }]);
      } finally {
        setChatLoading(false);
        setStreamingStage(null);
      }
      return;
    }

    try {
      const res = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: msg }),
      });
      const data = await res.json();
      const reply = typeof data.response === "string" ? data.response : JSON.stringify(data.response || data);
      setChatMessages((prev) => [...prev, { role: "assistant", content: reply }]);
    } catch (err) {
      setChatMessages((prev) => [...prev, { role: "assistant", content: `Error: ${err instanceof Error ? err.message : "Request failed"}` }]);
    } finally {
      setChatLoading(false);
    }
  };

  const handleRunDev = async () => {
    setIsLoading(true);
    // Reset state before run
    setAgentStatuses({
      qa: "WAITING",
      re_analysis: "WAITING",
      planning: "WAITING",
      browser: "WAITING",
      verification: "WAITING",
      reporting: "WAITING"
    });
    setStats({ passed: 0, failed: 0 });

    const update = (key: keyof typeof agentStatuses, status: string) => {
      setAgentStatuses(prev => ({ ...prev, [key]: status }));
    };

    update("qa", "RUNNING");
    await new Promise(r => setTimeout(r, 1500));
    update("qa", "COMPLETED");
    update("re_analysis", "RUNNING");
    
    await new Promise(r => setTimeout(r, 2000));
    update("re_analysis", "COMPLETED");
    update("planning", "RUNNING");

    await new Promise(r => setTimeout(r, 2500));
    update("planning", "COMPLETED");
    update("browser", "RUNNING");

    await new Promise(r => setTimeout(r, 3000));
    update("browser", "COMPLETED");
    update("verification", "RUNNING");

    await new Promise(r => setTimeout(r, 1500));
    update("verification", "COMPLETED");
    update("reporting", "RUNNING");
    
    await new Promise(r => setTimeout(r, 1500));
    update("reporting", "COMPLETED");

    setStats({ passed: 1, failed: 0 });
    setIsLoading(false);
  };

  const activeAgentsCount = Object.values(agentStatuses).filter(s => s === "RUNNING").length;

  return (
    <div className="min-h-screen bg-[#0f1115] text-white font-sans selection:bg-blue-500/30">
      {/* Header */}
      <header className="border-b border-[#1e232d] px-6 py-4 flex items-center justify-between sticky top-0 bg-[#0f1115]/80 backdrop-blur-md z-50">
        <div className="flex items-center gap-8">
          <div className="flex items-center gap-2">
            <Activity className="w-6 h-6 text-blue-500" />
            <span className="text-xl font-bold tracking-tight">TestOps AI</span>
          </div>
          <nav className="hidden md:flex items-center gap-6 text-sm font-medium text-gray-400">
            <a href="#" className="text-blue-500 transition-colors">Dashboard</a>
            <a href="#" className="hover:text-white transition-colors">Test Runs</a>
            <a href="#" className="hover:text-white transition-colors">Reports</a>
            <a href="#" className="hover:text-white transition-colors">Settings</a>
          </nav>
        </div>
        <div className="flex items-center gap-4">
          <button className="text-gray-400 hover:text-white transition-colors">
            <Bell className="w-5 h-5" />
          </button>
          <div className="w-8 h-8 rounded-full bg-[#1e232d] flex items-center justify-center text-sm font-semibold border border-[#2b303b] text-blue-400 cursor-pointer hover:border-blue-500 transition-colors">
            JD
          </div>
        </div>
      </header>

      <main className="max-w-[1400px] mx-auto px-6 py-8">
        <div className="mb-8">
          <h1 className="text-3xl font-bold mb-2 tracking-tight">Automated QA Orchestration</h1>
          <p className="text-gray-400 text-sm">Paste your requirements and let our AI agents do the rest.</p>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-4 gap-4 mb-8">
          <StatCard title="Total Runs" value="128" />
          <StatCard title="Active Agents" value={activeAgentsCount.toString()} active={activeAgentsCount > 0} />
          <StatCard title="Passed Tests" value={`${stats.passed > 0 ? '100%' : '94%'}`} valueClass="text-emerald-500" />
          <StatCard title="Failed Tests" value={`${stats.failed > 0 ? '1' : '6%'}`} valueClass="text-rose-500" />
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-4 gap-6">
          {/* QA Chat — connected to FastAPI orchestrator */}
          <section className="lg:col-span-1 flex flex-col gap-6 order-first lg:order-none">
            <div className="bg-[#15181e] border border-[#1e232d] rounded-xl overflow-hidden shadow-sm flex flex-col min-h-[420px]">
              <div className="flex items-center gap-2 p-4 border-b border-[#1e232d] shrink-0">
                <MessageCircle className="w-5 h-5 text-blue-500" />
                <h2 className="text-lg font-semibold">QA Agent Chat</h2>
              </div>
              <div className="flex-1 flex flex-col min-h-0 p-3">
                <div className="flex-1 overflow-y-auto space-y-3 mb-3 min-h-[200px]">
                  {chatMessages.length === 0 && (
                    <p className="text-sm text-gray-500 italic">Ask a QA question or request a test run (e.g. &quot;Test the login flow at https://example.com&quot;).</p>
                  )}
                  {chatMessages.map((m, i) => (
                    <div
                      key={i}
                      className={`rounded-lg p-3 text-sm ${m.role === "user" ? "bg-blue-500/20 text-blue-100 ml-4" : "bg-[#0b0d10] text-gray-300 mr-4"}`}
                    >
                      {m.content}
                    </div>
                  ))}
                  {chatLoading && (
                    <div className="rounded-lg p-3 text-sm bg-[#0b0d10] text-gray-500 flex items-center gap-2">
                      <RefreshCw className="w-4 h-4 animate-spin" /> Thinking...
                    </div>
                  )}
                </div>
                <div className="flex gap-2 shrink-0">
                  <input
                    type="text"
                    value={chatInput}
                    onChange={(e) => setChatInput(e.target.value)}
                    onKeyDown={(e) => e.key === "Enter" && !e.shiftKey && handleSendChat()}
                    placeholder="Type a message..."
                    className="flex-1 bg-[#0b0d10] border border-[#1e232d] rounded-lg px-3 py-2 text-sm text-gray-200 placeholder-gray-500 focus:outline-none focus:border-blue-500"
                    disabled={chatLoading}
                  />
                  <button
                    type="button"
                    onClick={handleSendChat}
                    disabled={chatLoading || !chatInput.trim()}
                    className="bg-blue-600 hover:bg-blue-500 disabled:opacity-50 disabled:cursor-not-allowed text-white p-2 rounded-lg transition-colors"
                  >
                    <Send className="w-5 h-5" />
                  </button>
                </div>
              </div>
            </div>
          </section>
          <section className="lg:col-span-1 flex flex-col gap-6">
            <div className="bg-[#15181e] border border-[#1e232d] rounded-xl p-5 shadow-sm overflow-hidden relative">
              <div className="flex items-center gap-2 mb-4">
                <ListTodo className="w-5 h-5 text-blue-500" />
                <h2 className="text-lg font-semibold">Main Workspace</h2>
              </div>
              
              <div className="mb-5">
                <label className="block text-sm font-medium text-gray-400 mb-2">Test Requirements / Checklist</label>
                <textarea 
                  className="w-full bg-[#0b0d10] border border-[#1e232d] rounded-lg p-4 font-mono text-sm text-gray-300 leading-relaxed min-h-[160px] focus:outline-none focus:border-blue-500 focus:ring-1 focus:ring-blue-500 resize-y"
                  value={requirements}
                  onChange={e => setRequirements(e.target.value)}
                />
              </div>

              <div className="mb-5">
                <label className="block text-sm font-medium text-gray-400 mb-2">Target URL</label>
                <input 
                  type="text" 
                  value={targetUrl}
                  onChange={e => setTargetUrl(e.target.value)}
                  className="w-full bg-[#0b0d10] border border-[#1e232d] rounded-lg px-4 py-2.5 text-sm text-gray-300 focus:outline-none focus:border-blue-500 focus:ring-1 focus:ring-blue-500 transition-all"
                />
              </div>

              <div className="grid grid-cols-2 gap-4 mb-6">
                <div>
                  <label className="block text-sm font-medium text-gray-400 mb-2">Test Type</label>
                  <div className="relative">
                    <select value={testType} onChange={e => setTestType(e.target.value)} className="appearance-none w-full bg-[#0b0d10] border border-[#1e232d] rounded-lg px-4 py-2.5 text-sm text-gray-300 focus:outline-none focus:border-blue-500 cursor-pointer">
                      <option>Regression</option>
                      <option>Smoke Test</option>
                      <option>E2E Test</option>
                    </select>
                    <ChevronDown className="absolute right-3 top-3 w-4 h-4 text-gray-500 pointer-events-none" />
                  </div>
                </div>
                <div>
                  <label className="block text-sm font-medium text-gray-400 mb-2">Environment</label>
                  <div className="relative">
                    <select value={environment} onChange={e => setEnvironment(e.target.value)} className="appearance-none w-full bg-[#0b0d10] border border-[#1e232d] rounded-lg px-4 py-2.5 text-sm text-gray-300 focus:outline-none focus:border-blue-500 cursor-pointer">
                      <option>Staging</option>
                      <option>Production</option>
                      <option>Development</option>
                    </select>
                    <ChevronDown className="absolute right-3 top-3 w-4 h-4 text-gray-500 pointer-events-none" />
                  </div>
                </div>
              </div>

              <button disabled={isLoading} onClick={handleRunDev} className="w-full bg-blue-600 hover:bg-blue-500 text-white font-medium py-3 px-4 rounded-lg flex items-center justify-center gap-2 transition-all active:scale-[0.98] shadow-[0_0_20px_rgba(37,99,235,0.2)] disabled:opacity-50 disabled:cursor-not-allowed">
                {isLoading ? <RefreshCw className="w-4 h-4 fill-current animate-spin" /> : <Play className="w-4 h-4 fill-current" />}
                {isLoading ? "Running Orchestration..." : "Run Automated Test"}
              </button>
            </div>

            <div className="bg-[#15181e] border border-[#1e232d] rounded-xl p-5 shadow-sm">
              <h2 className="text-lg font-semibold mb-5">Final QA Report (Last Run)</h2>
              
              <div className="grid grid-cols-2 gap-4 mb-6">
                <div className="bg-emerald-500/10 border border-emerald-500/20 rounded-lg p-3 text-center flex flex-col justify-center gap-1">
                  <span className="text-3xl font-bold text-emerald-500">{stats.passed}</span>
                  <span className="text-[10px] font-bold tracking-wider text-emerald-500/80">PASSED</span>
                </div>
                <div className="bg-rose-500/10 border border-rose-500/20 rounded-lg p-3 text-center flex flex-col justify-center gap-1">
                  <span className="text-3xl font-bold text-rose-500">{stats.failed}</span>
                  <span className="text-[10px] font-bold tracking-wider text-rose-500/80">FAILED</span>
                </div>
              </div>

              <div className="mb-6">
                <h3 className="text-xs font-bold text-gray-500 tracking-wider mb-3">BLOCKERS</h3>
                {blockerContent ? (
                  <div className="bg-rose-500/5 border border-rose-500/20 rounded-lg p-3 flex gap-3 text-sm text-rose-400">
                    <AlertTriangle className="w-4 h-4 mt-0.5 shrink-0" />
                    <p>{blockerContent}</p>
                  </div>
                ) : (
                  <div className="text-sm text-gray-600 italic">No blockers recorded...</div>
                )}
              </div>
            </div>
          </section>

          <section className="lg:col-span-2 flex flex-col gap-6">
            <div className="bg-[#15181e] border border-[#1e232d] rounded-xl p-5 shadow-sm">
              <div className="flex items-center justify-between mb-6">
                <div className="flex items-center gap-2">
                  <Workflow className="w-5 h-5 text-blue-500" />
                  <h2 className="text-lg font-semibold">Live Orchestration</h2>
                </div>
                <span className="bg-blue-500/10 text-blue-400 border border-blue-500/20 text-xs font-bold px-3 py-1.5 rounded-full tracking-wide">
                  {activeAgentsCount} AGENT(S) ACTIVE
                </span>
              </div>

              <div className="space-y-3">
                <AgentStatusRow title="QA Coordinator Agent" descRunning="Orchestrating test workload and monitoring resources..." descCompleted="Initialized test environment and allocated resources. Task distributed." status={agentStatuses.qa} />
                <AgentStatusRow title="RE Analysis Agent" descRunning="Parsing requirements and generating test criteria..." descCompleted="Requirements parsed. Checkpoints identified." status={agentStatuses.re_analysis} />
                <AgentStatusRow title="Test Planning Agent" descRunning="Drafting execution scripts for Chrome-Headless automation..." descCompleted="Actionable execution steps finalized." status={agentStatuses.planning} />
                <AgentStatusRow title="Browser Execution Agent" descRunning="Controlling Playwright automation to drive the UI flow..." descCompleted="Execution complete. DOM results captured." status={agentStatuses.browser} />
                <AgentStatusRow title="Verification Agent" descRunning="Evaluating evidence against requirements criteria..." descCompleted="Verification report compiled." status={agentStatuses.verification} />
                <AgentStatusRow title="Reporting Agent" descRunning="Finalizing insights and compiling the human-readable summary..." descCompleted="QA execution documented completely." status={agentStatuses.reporting} />
              </div>
            </div>

            <div className="bg-[#15181e] border border-[#1e232d] rounded-xl p-5 shadow-sm flex-1">
              <div className="flex items-center justify-between mb-6">
                <h2 className="text-lg font-semibold">Recent Test Runs</h2>
                <div className="flex gap-2">
                  <button className="bg-blue-600 text-white text-xs font-semibold px-3 py-1.5 rounded-full">All</button>
                  <button className="bg-[#1e232d] hover:bg-[#2b303b] text-gray-300 text-xs font-medium px-3 py-1.5 rounded-full transition-colors">Passed</button>
                  <button className="bg-[#1e232d] hover:bg-[#2b303b] text-gray-300 text-xs font-medium px-3 py-1.5 rounded-full transition-colors">Failed</button>
                </div>
              </div>

              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead>
                    <tr className="text-gray-500 text-xs tracking-wider border-b border-[#1e232d]">
                      <th className="pb-3 font-semibold">RUN ID</th>
                      <th className="pb-3 font-semibold">TEST SCENARIO</th>
                      <th className="pb-3 font-semibold">STATUS</th>
                      <th className="pb-3 font-semibold">DURATION</th>
                      <th className="pb-3 font-semibold">DATE</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#1e232d]/50">
                    <TableRow id="#RUN-90231" scenario="User Login Flow" status="PASSED" statusColor="emerald" duration="1m 24s" date="2 mins ago" />
                    <TableRow id="#RUN-90230" scenario="Subscription Payment" status="FAILED" statusColor="rose" duration="2m 45s" date="15 mins ago" />
                    <TableRow id="#RUN-90229" scenario="Password Reset" status="PASSED" statusColor="emerald" duration="58s" date="1 hour ago" />
                  </tbody>
                </table>
              </div>
            </div>
          </section>
        </div>
      </main>

      <footer className="border-t border-[#1e232d] mt-12 py-6 px-6 relative z-10 bg-[#0f1115]">
        <div className="max-w-[1400px] mx-auto flex flex-col md:flex-row items-center justify-between gap-4">
          <div className="flex items-center gap-2 opacity-50">
            <Activity className="w-5 h-5 text-current" />
            <span className="font-semibold tracking-tight">TestOps AI</span>
          </div>
          <p className="text-sm text-gray-500">© 2026 TestOps AI. All rights reserved.</p>
        </div>
      </footer>
    </div>
  );
}

// ----------------- Helper Components -----------------

function StatCard({ title, value, active, valueClass = "" }: any) {
  return (
    <div className="bg-[#15181e] border border-[#1e232d] rounded-xl p-5 flex flex-col gap-2">
      <span className="text-sm font-medium text-gray-400">{title}</span>
      <div className="flex items-center gap-2">
        <span className={`text-2xl font-bold ${valueClass}`}>{value}</span>
        {active && <span className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse mt-1 ml-1" />}
      </div>
    </div>
  );
}

function AgentStatusRow({ title, descRunning, descCompleted, status }: any) {
  if (status === "WAITING") {
    return (
      <div className="bg-[#0b0d10] border border-[#1e232d] rounded-lg p-4 flex items-start justify-between opacity-60">
        <div className="flex items-start gap-4">
          <Hourglass className="mt-1 w-5 h-5 text-gray-500" />
          <div>
            <h4 className="font-semibold mb-1 text-gray-400">{title}</h4>
            <p className="text-sm text-gray-500">Awaiting execution data...</p>
          </div>
        </div>
        <span className="text-[11px] font-bold tracking-wider mt-1 text-gray-500">WAITING</span>
      </div>
    );
  } else if (status === "RUNNING") {
    return (
      <div className="bg-[#0b0d10]/50 border border-blue-500/40 rounded-lg p-4 relative overflow-hidden">
        <div className="flex items-start justify-between">
          <div className="flex items-start gap-4">
            <RefreshCw className="mt-1 w-5 h-5 text-blue-500 animate-spin-slow" />
            <div>
              <h4 className="font-semibold text-blue-400 mb-1">{title}</h4>
              <p className="text-sm text-blue-500/70">{descRunning}</p>
            </div>
          </div>
          <span className="text-[11px] font-bold tracking-wider text-blue-500 mt-1">RUNNING...</span>
        </div>
        <div className="absolute bottom-0 left-0 right-0 h-1 bg-blue-500/10">
          <div className="h-full bg-blue-500 w-3/4 animate-pulse"></div>
        </div>
      </div>
    );
  } else {
    // COMPLETED
    return (
      <div className="bg-[#0b0d10] border border-[#1e232d] rounded-lg p-4 flex items-start justify-between">
        <div className="flex items-start gap-4">
          <CheckCircle2 className="mt-1 w-5 h-5 text-emerald-500" />
          <div>
            <h4 className="font-semibold mb-1 text-gray-200">{title}</h4>
            <p className="text-sm text-gray-400">{descCompleted}</p>
          </div>
        </div>
        <span className="text-[11px] font-bold tracking-wider mt-1 text-emerald-500">COMPLETED</span>
      </div>
    );
  }
}

function TableRow({ id, scenario, status, statusColor, duration, date }: any) {
  const badgeColors: any = {
    emerald: "bg-emerald-500/10 text-emerald-500 border-emerald-500/20",
    rose: "bg-rose-500/10 text-rose-500 border-rose-500/20",
    blue: "bg-blue-500/10 text-blue-500 border-blue-500/20"
  };

  return (
    <tr className="group hover:bg-[#1e232d]/30 transition-colors">
      <td className="py-4 font-mono text-xs text-gray-400">{id}</td>
      <td className="py-4 font-medium text-gray-200">{scenario}</td>
      <td className="py-4">
        <span className={`text-[10px] font-bold tracking-wider px-2 py-1 rounded border ${badgeColors[statusColor]}`}>{status}</span>
      </td>
      <td className="py-4 text-gray-400">{duration}</td>
      <td className="py-4 text-gray-400">{date}</td>
    </tr>
  );
}

