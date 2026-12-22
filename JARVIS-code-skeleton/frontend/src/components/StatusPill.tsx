import type { AssistantState, SocketStatus } from "../types";

export function StatusPill({ socket, state }: { socket: SocketStatus; state: AssistantState }) {
  const online = socket === "open";
  const label = online ? state : socket === "connecting" ? "CONNECTING" : "RECONNECTING";
  return (
    <div className={`status ${online ? "online" : "offline"}`} role="status">
      <i />
      {label}
    </div>
  );
}
