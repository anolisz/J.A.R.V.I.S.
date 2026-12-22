import { Activity, AudioLines, Cpu, MessageSquarePlus, ShieldCheck } from "lucide-react";
import { AudioVisualizer } from "./components/AudioVisualizer";
import { ChatPanel } from "./components/ChatPanel";
import { Composer } from "./components/Composer";
import { HealthBanner } from "./components/HealthBanner";
import { StatusPill } from "./components/StatusPill";
import { useJarvis } from "./hooks/useJarvis";
import type { Health, SocketStatus } from "./types";

function backendLabel(socket: SocketStatus): string {
  return { open: "CONNECTED", connecting: "CONNECTING", reconnecting: "RECONNECTING" }[socket];
}

function modelLabel(health: Health | null): string {
  if (!health) return "UNKNOWN";
  return { available: "READY", model_missing: "NOT INSTALLED", unavailable: "OLLAMA OFFLINE" }[
    health.llm
  ];
}

export default function App() {
  const { chat, socketStatus, assistantState, health, maxChars, send, cancel, newConversation } =
    useJarvis();
  const visualActive =
    assistantState === "LISTENING" || assistantState === "SPEAKING" || assistantState === "THINKING";

  return (
    <main className="shell">
      <header>
        <div className="brand">
          <b>J</b>
          <span>
            J.A.R.V.I.S.<small>LOCAL INTELLIGENCE SYSTEM</small>
          </span>
        </div>
        <StatusPill socket={socketStatus} state={assistantState} />
      </header>

      <section className="layout">
        <aside>
          <h3>
            <Activity /> SYSTEM
          </h3>
          <p>
            <Cpu /> BACKEND
            <br />
            <b>{backendLabel(socketStatus)}</b>
          </p>
          <p>
            <Cpu /> MODEL
            <br />
            <b>{modelLabel(health)}</b>
            {health && <small className="model-name">{health.model.name}</small>}
          </p>
          <p>
            <ShieldCheck /> SECURITY
            <br />
            <b>POLICY CONTROLLED</b>
          </p>
        </aside>

        <section className="core">
          <small className="eyebrow">PERSONAL AI ASSISTANT</small>
          <AudioVisualizer active={visualActive} />
          <h1>J.A.R.V.I.S.</h1>
          <label>{assistantState}</label>
          <HealthBanner health={health} socket={socketStatus} />
          <ChatPanel messages={chat.messages} pending={chat.pending} />
          <Composer pending={chat.pending} maxChars={maxChars} onSend={(t) => void send(t)} onCancel={() => void cancel()} />
          <small className="note">Szöveges chat · A hangbemenet még nincs bekötve</small>
        </section>

        <aside>
          <h3>
            <AudioLines /> ACTIVITY
          </h3>
          <p>{chat.pending ? "Válasz készül…" : "No active tasks"}</p>
          <h3>
            <ShieldCheck /> PERMISSIONS
          </h3>
          <p>No pending approvals</p>
          <button type="button" className="ghost" onClick={newConversation} disabled={chat.pending}>
            <MessageSquarePlus /> Új beszélgetés
          </button>
        </aside>
      </section>

      <footer>DEVELOPMENT BUILD 0.2.0</footer>
    </main>
  );
}
