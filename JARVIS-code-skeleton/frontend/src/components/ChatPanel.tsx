import { useEffect, useRef } from "react";
import type { UiMessage } from "../types";

const LABELS: Record<UiMessage["role"], string> = {
  user: "TE",
  assistant: "JARVIS",
  system: "RENDSZER",
};

export function ChatPanel({ messages, pending }: { messages: UiMessage[]; pending: boolean }) {
  const bottom = useRef<HTMLDivElement>(null);
  const stick = useRef(true); // follow new text unless the user scrolled up to read

  useEffect(() => {
    if (stick.current) bottom.current?.scrollIntoView?.({ block: "end" });
  }, [messages, pending]);

  const waitingForFirstWord = pending && messages.at(-1)?.status !== "streaming";

  return (
    <div
      className="chat"
      role="log"
      aria-live="polite"
      onScroll={(event) => {
        const el = event.currentTarget;
        stick.current = el.scrollHeight - el.scrollTop - el.clientHeight < 48;
      }}
    >
      {messages.map((message) => (
        <article className={`msg ${message.role} ${message.status}`} key={message.id}>
          <small>{LABELS[message.role]}</small>
          <p>
            {message.content}
            {message.status === "streaming" && <span className="caret" aria-hidden="true" />}
            {message.status === "cancelled" && <em className="tag"> (megszakítva)</em>}
          </p>
        </article>
      ))}
      {waitingForFirstWord && (
        <article className="msg assistant thinking" aria-label="A válasz készül">
          <small>JARVIS</small>
          <p>
            <span className="dots" aria-hidden="true">
              <i />
              <i />
              <i />
            </span>
          </p>
        </article>
      )}
      <div ref={bottom} />
    </div>
  );
}
