import { beforeEach, describe, expect, it } from "vitest";
import type { SocketStatus } from "../types";
import { ReconnectingSocket, backoffDelay, type SocketLike } from "./reconnect";

class FakeSocket implements SocketLike {
  onopen: ((e: unknown) => void) | null = null;
  onmessage: ((e: { data: unknown }) => void) | null = null;
  onclose: ((e: unknown) => void) | null = null;
  onerror: ((e: unknown) => void) | null = null;
  closed = false;
  close() {
    this.closed = true;
  }
}

function event(type: string, payload: object = {}) {
  return JSON.stringify({ event_id: "e", type, timestamp: "t", payload });
}

describe("backoffDelay", () => {
  it("doubles from 0.5 s and is capped at 10 s", () => {
    const mid = () => 0.5; // jitter factor exactly 1.0
    expect([0, 1, 2, 3, 4, 5, 9].map((n) => backoffDelay(n, mid))).toEqual([
      500, 1000, 2000, 4000, 8000, 10000, 10000,
    ]);
  });

  it("stays within +-20% jitter and never above the cap", () => {
    expect(backoffDelay(1, () => 0)).toBe(800);
    expect(backoffDelay(1, () => 1)).toBe(1200);
    expect(backoffDelay(20, () => 1)).toBe(10000);
  });
});

describe("ReconnectingSocket", () => {
  let sockets: FakeSocket[];
  let statuses: SocketStatus[];
  let events: string[];
  let timers: { fn: () => void; ms: number; cancelled: boolean }[];
  let socket: ReconnectingSocket;

  beforeEach(() => {
    sockets = [];
    statuses = [];
    events = [];
    timers = [];
    socket = new ReconnectingSocket({
      url: "ws://test/ws",
      onEvent: (e) => events.push(e.type),
      onStatus: (s) => statuses.push(s),
      createSocket: () => {
        const created = new FakeSocket();
        sockets.push(created);
        return created;
      },
      setTimer: (fn, ms) => {
        const timer = { fn, ms, cancelled: false };
        timers.push(timer);
        return timer;
      },
      clearTimer: (handle) => {
        (handle as { cancelled: boolean }).cancelled = true;
      },
      random: () => 0.5,
    });
  });

  const fireTimer = () => {
    const timer = timers.at(-1)!;
    if (!timer.cancelled) timer.fn();
  };

  it("connects, reports open and delivers parsed events", () => {
    socket.start();
    expect(statuses).toEqual(["connecting"]);
    sockets[0].onopen?.({});
    sockets[0].onmessage?.({ data: event("state_changed", { state: "IDLE" }) });
    sockets[0].onmessage?.({ data: "garbage" }); // ignored, must not throw
    expect(statuses).toEqual(["connecting", "open"]);
    expect(events).toEqual(["state_changed"]);
  });

  it("reconnects with growing delays after the connection drops", () => {
    socket.start();
    sockets[0].onopen?.({});
    sockets[0].onclose?.({});
    expect(statuses.at(-1)).toBe("reconnecting");
    expect(timers.at(-1)!.ms).toBe(500);
    fireTimer();
    expect(sockets).toHaveLength(2);
    sockets[1].onclose?.({}); // server still down: never opened
    expect(timers.at(-1)!.ms).toBe(1000);
    fireTimer();
    sockets[2].onerror?.({});
    expect(timers.at(-1)!.ms).toBe(2000);
  });

  it("resets the backoff once a connection opens", () => {
    socket.start();
    sockets[0].onclose?.({});
    fireTimer();
    sockets[1].onclose?.({});
    fireTimer();
    sockets[2].onopen?.({});
    expect(statuses.at(-1)).toBe("open");
    sockets[2].onclose?.({});
    expect(timers.at(-1)!.ms).toBe(500);
  });

  it("schedules one retry even when both error and close fire", () => {
    socket.start();
    sockets[0].onerror?.({});
    sockets[0].onclose?.({});
    expect(timers).toHaveLength(1);
  });

  it("stop() cancels a pending retry and silences the old socket", () => {
    socket.start();
    sockets[0].onopen?.({});
    const old = sockets[0];
    const oldOnMessage = old.onmessage;
    old.onclose?.({});
    socket.stop();
    fireTimer();
    expect(sockets).toHaveLength(1); // no reconnect after stop
    oldOnMessage?.({ data: event("assistant_delta") });
    expect(events).toEqual([]);
  });

  it("stop() detaches and closes the live socket", () => {
    socket.start();
    const live = sockets[0];
    socket.stop();
    expect(live.closed).toBe(true);
    expect(live.onmessage).toBeNull();
  });

  it("can be restarted after stop (React StrictMode mounts effects twice)", () => {
    socket.start();
    socket.stop();
    socket.start();
    expect(sockets).toHaveLength(2);
    sockets[0].onmessage?.({ data: event("assistant_delta") }); // stale socket
    sockets[1].onmessage?.({ data: event("state_changed") });
    expect(events).toEqual(["state_changed"]);
  });

  it("ignores a second start() while running", () => {
    socket.start();
    socket.start();
    expect(sockets).toHaveLength(1);
  });

  it("treats a failing socket constructor like a lost connection", () => {
    const broken = new ReconnectingSocket({
      url: "bad",
      onEvent: () => {},
      onStatus: (s) => statuses.push(s),
      createSocket: () => {
        throw new Error("invalid url");
      },
      setTimer: (fn, ms) => timers.push({ fn, ms, cancelled: false }),
      clearTimer: () => {},
      random: () => 0.5,
    });
    broken.start();
    expect(statuses).toEqual(["connecting", "reconnecting"]);
    expect(timers).toHaveLength(1);
  });
});
