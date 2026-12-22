import type { BackendEvent, SocketStatus } from "../types";
import { parseBackendEvent } from "./events";

/** Delay before reconnect attempt number `attempt` (0, 1, 2, ...): 0.5 s doubling up to 10 s. */
export function backoffDelay(
  attempt: number,
  random: () => number = Math.random,
  baseMs = 500,
  maxMs = 10_000,
): number {
  const exponential = Math.min(maxMs, baseMs * 2 ** attempt);
  const jitter = 0.8 + random() * 0.4; // +-20% so many clients do not retry in lockstep
  return Math.min(maxMs, Math.round(exponential * jitter));
}

/** The part of the browser WebSocket API this module uses (also easy to fake in tests). */
export interface SocketLike {
  onopen: ((event: unknown) => void) | null;
  onmessage: ((event: { data: unknown }) => void) | null;
  onclose: ((event: unknown) => void) | null;
  onerror: ((event: unknown) => void) | null;
  close(): void;
}

export interface ReconnectOptions {
  url: string;
  onEvent: (event: BackendEvent) => void;
  onStatus: (status: SocketStatus) => void;
  createSocket?: (url: string) => SocketLike;
  setTimer?: (callback: () => void, ms: number) => unknown;
  clearTimer?: (handle: unknown) => void;
  random?: () => number;
}

/**
 * A WebSocket that reconnects by itself with exponential backoff.
 *
 * Safe to start/stop repeatedly (React StrictMode runs effects twice in development): `stop()`
 * detaches the old socket, so late events from it can never reach the application.
 */
export class ReconnectingSocket {
  private socket: SocketLike | null = null;
  private timer: unknown = null;
  private attempt = 0;
  private stopped = true;
  private readonly createSocket: (url: string) => SocketLike;
  private readonly setTimer: (callback: () => void, ms: number) => unknown;
  private readonly clearTimer: (handle: unknown) => void;
  private readonly random: () => number;

  constructor(private readonly options: ReconnectOptions) {
    this.createSocket =
      options.createSocket ?? ((url) => new WebSocket(url) as unknown as SocketLike);
    this.setTimer = options.setTimer ?? ((callback, ms) => setTimeout(callback, ms));
    this.clearTimer =
      options.clearTimer ?? ((handle) => clearTimeout(handle as ReturnType<typeof setTimeout>));
    this.random = options.random ?? Math.random;
  }

  start(): void {
    if (!this.stopped) return;
    this.stopped = false;
    this.attempt = 0;
    this.connect("connecting");
  }

  stop(): void {
    this.stopped = true;
    if (this.timer !== null) {
      this.clearTimer(this.timer);
      this.timer = null;
    }
    this.detach(this.socket);
    this.socket = null;
  }

  private connect(status: SocketStatus): void {
    this.options.onStatus(status);
    let socket: SocketLike;
    try {
      socket = this.createSocket(this.options.url);
    } catch {
      this.scheduleReconnect();
      return;
    }
    this.socket = socket;
    socket.onopen = () => {
      if (this.socket !== socket) return;
      this.attempt = 0;
      this.options.onStatus("open");
    };
    socket.onmessage = (message) => {
      if (this.socket !== socket) return;
      const event = parseBackendEvent(message.data);
      if (event) this.options.onEvent(event);
    };
    const lost = () => {
      if (this.socket !== socket || this.stopped) return;
      this.detach(socket);
      this.socket = null;
      this.scheduleReconnect();
    };
    socket.onclose = lost;
    socket.onerror = lost;
  }

  private scheduleReconnect(): void {
    this.options.onStatus("reconnecting");
    const delay = backoffDelay(this.attempt++, this.random);
    this.timer = this.setTimer(() => {
      this.timer = null;
      if (!this.stopped) this.connect("reconnecting");
    }, delay);
  }

  private detach(socket: SocketLike | null): void {
    if (!socket) return;
    socket.onopen = socket.onmessage = socket.onclose = socket.onerror = null;
    try {
      socket.close();
    } catch {
      // already closed
    }
  }
}
