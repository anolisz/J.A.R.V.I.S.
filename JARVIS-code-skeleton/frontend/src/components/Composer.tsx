import { Mic, Send, Square } from "lucide-react";
import { useState } from "react";

interface Props {
  pending: boolean;
  maxChars: number;
  onSend: (text: string) => void;
  onCancel: () => void;
}

export function Composer({ pending, maxChars, onSend, onCancel }: Props) {
  const [text, setText] = useState("");
  const length = text.length;
  const tooLong = length > maxChars;
  const canSend = !pending && text.trim().length > 0 && !tooLong;
  const rows = Math.min(6, Math.max(1, text.split("\n").length));

  function submit() {
    if (!canSend) return;
    onSend(text);
    setText("");
  }

  return (
    <div className="composer-wrap">
      <div className="composer">
        <button type="button" disabled title="A hangbemenet még nincs kész" aria-label="Mikrofon">
          <Mic />
        </button>
        <textarea
          value={text}
          rows={rows}
          placeholder="Írj Jarvisnak..."
          aria-label="Üzenet"
          onChange={(event) => setText(event.target.value)}
          onKeyDown={(event) => {
            // Enter sends, Shift+Enter makes a new line; ignore Enter that confirms IME text.
            if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
              event.preventDefault();
              submit();
            }
          }}
        />
        {pending ? (
          <button type="button" className="stop" onClick={onCancel} aria-label="Megszakítás">
            <Square />
          </button>
        ) : (
          <button type="button" onClick={submit} disabled={!canSend} aria-label="Küldés">
            <Send />
          </button>
        )}
      </div>
      {length > maxChars * 0.8 && (
        <small className={`counter ${tooLong ? "over" : ""}`}>
          {length} / {maxChars}
        </small>
      )}
    </div>
  );
}
