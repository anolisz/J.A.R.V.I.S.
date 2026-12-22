import { describeHealth } from "../lib/errors";
import type { Health, SocketStatus } from "../types";

export function HealthBanner({ health, socket }: { health: Health | null; socket: SocketStatus }) {
  const notice = describeHealth(health, socket);
  if (!notice) return null;
  return (
    <div className={`banner ${notice.level}`} role="alert">
      {notice.text}
    </div>
  );
}
