import { renderToString } from "react-dom/server";
import { describe, expect, it } from "vitest";
import type { Health, UiMessage } from "../types";
import { ChatPanel } from "./ChatPanel";
import { Composer } from "./Composer";
import { HealthBanner } from "./HealthBanner";
import { StatusPill } from "./StatusPill";

const msg = (over: Partial<UiMessage>): UiMessage => ({
  id: "m",
  role: "assistant",
  content: "szöveg",
  status: "done",
  ...over,
});

describe("ChatPanel", () => {
  it("renders roles, escapes html and keeps text", () => {
    const html = renderToString(
      <ChatPanel
        pending={false}
        messages={[
          msg({ id: "1", role: "user", content: "<b>Szia</b> árvíztűrő" }),
          msg({ id: "2", role: "system", status: "error", content: "Hiba" }),
        ]}
      />,
    );
    expect(html).toContain("TE");
    expect(html).toContain("RENDSZER");
    expect(html).toContain("&lt;b&gt;Szia&lt;/b&gt; árvíztűrő");
    expect(html).not.toContain("<b>Szia</b>");
  });

  it("shows a caret while streaming and a tag when cancelled", () => {
    const streaming = renderToString(
      <ChatPanel pending messages={[msg({ status: "streaming", content: "Sz" })]} />,
    );
    expect(streaming).toContain('class="caret"');
    expect(streaming).not.toContain("dots"); // text already flowing: no typing indicator
    const cancelled = renderToString(
      <ChatPanel pending={false} messages={[msg({ status: "cancelled" })]} />,
    );
    expect(cancelled).toContain("megszakítva");
  });

  it("shows a typing indicator while waiting for the first word", () => {
    const html = renderToString(
      <ChatPanel pending messages={[msg({ role: "user", content: "Hé" })]} />,
    );
    expect(html).toContain("dots");
  });
});

describe("Composer", () => {
  const props = { maxChars: 6000, onSend: () => {}, onCancel: () => {} };

  it("disables sending when empty and offers a stop button while pending", () => {
    const idle = renderToString(<Composer {...props} pending={false} />);
    expect(idle).toContain('aria-label="Küldés"');
    expect(idle).toMatch(/aria-label="Küldés"[^>]*disabled|disabled[^>]*aria-label="Küldés"/);
    const busy = renderToString(<Composer {...props} pending />);
    expect(busy).toContain('aria-label="Megszakítás"');
    expect(busy).not.toContain('aria-label="Küldés"');
  });

  it("keeps the voice button disabled", () => {
    expect(renderToString(<Composer {...props} pending={false} />)).toMatch(
      /disabled[^>]*aria-label="Mikrofon"|aria-label="Mikrofon"[^>]*disabled/,
    );
  });
});

describe("StatusPill and HealthBanner", () => {
  it("labels the connection state", () => {
    expect(renderToString(<StatusPill socket="open" state="THINKING" />)).toContain("THINKING");
    expect(renderToString(<StatusPill socket="reconnecting" state="IDLE" />)).toContain(
      "RECONNECTING",
    );
    expect(renderToString(<StatusPill socket="connecting" state="IDLE" />)).toContain("offline");
  });

  it("renders a banner only when something is wrong", () => {
    const good: Health = {
      status: "ok",
      llm: "available",
      model: { name: "m", installed: true },
      limits: { max_message_chars: 6000 },
    };
    expect(renderToString(<HealthBanner health={good} socket="open" />)).toBe("");
    expect(renderToString(<HealthBanner health={{ ...good, llm: "unavailable" }} socket="open" />)).toContain(
      "Ollama",
    );
  });
});
