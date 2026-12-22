import { useEffect, useRef, useState } from "react";
import { emit } from "@tauri-apps/api/event";
import { TOKEN, WS_URL } from "../config";
import { showWindow } from "../windows";
import { useHideOnClose } from "../useHideOnClose";

type Msg = { role: "user" | "assistant" | "system"; text: string; meta?: string };

export default function ChatView() {
  useHideOnClose();
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState("Connecting...");
  const convId = useRef<number | null>(null);
  const ws = useRef<WebSocket | null>(null);
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let closed = false;
    let timer: number | undefined;

    const finish = () => {
      setBusy(false);
      emit("cheri-busy", false);
    };

    const handle = (e: any) => {
      switch (e.type) {
        case "status":
          setStatus(e.text);
          break;
        case "route":
          setStatus(`${e.intent} (risk ${e.risk}, via ${e.source})`);
          setMsgs((m) => {
            const c = m.slice();
            const last = c[c.length - 1];
            if (last && last.role === "assistant") c[c.length - 1] = { ...last, meta: e.intent };
            return c;
          });
          break;
        case "token":
          setMsgs((m) => {
            const c = m.slice();
            const last = c[c.length - 1];
            if (last && last.role === "assistant")
              c[c.length - 1] = { ...last, text: last.text + e.text };
            return c;
          });
          break;
        case "done":
          convId.current = e.conversation_id;
          setStatus("Ready");
          setMsgs((m) => {
            const c = m.slice();
            const last = c[c.length - 1];
            if (last && last.role === "assistant")
              c[c.length - 1] = { ...last, meta: `${last.meta ?? ""} · ${e.seconds} s` };
            return c;
          });
          finish();
          break;
        case "error":
          setStatus("Error");
          setMsgs((m) => {
            const c = m.filter(
              (x, i) => !(i === m.length - 1 && x.role === "assistant" && x.text === "")
            );
            return [...c, { role: "system", text: e.text }];
          });
          finish();
          break;
      }
    };

    const connect = () => {
      const s = new WebSocket(`${WS_URL}?token=${TOKEN}`);
      ws.current = s;
      s.onopen = () => setStatus("Ready");
      s.onmessage = (ev) => handle(JSON.parse(ev.data));
      s.onclose = () => {
        setStatus("Backend offline. Reconnecting...");
        finish();
        if (!closed) timer = window.setTimeout(connect, 2000);
      };
    };
    connect();

    return () => {
      closed = true;
      clearTimeout(timer);
      ws.current?.close();
    };
  }, []);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [msgs]);

  const send = () => {
    const text = input.trim();
    if (!text || busy || ws.current?.readyState !== WebSocket.OPEN) return;
    setMsgs((m) => [...m, { role: "user", text }, { role: "assistant", text: "", meta: "" }]);
    setInput("");
    setBusy(true);
    emit("cheri-busy", true);
    ws.current.send(
      JSON.stringify({ type: "chat", conversation_id: convId.current, text })
    );
  };

  const newChat = () => {
    convId.current = null;
    setMsgs([]);
  };

  return (
    <div className="panel">
      <div className="header">
        <span className="title">CHERI</span>
        <span className="status">{status}</span>
        <button className="small" onClick={newChat}>New</button>
        <button className="small" onClick={() => showWindow("dashboard")}>Dashboard</button>
      </div>
      <div className="messages">
        {msgs.length === 0 && <div className="hint">Ask me anything. Try "hi" or "write a python function".</div>}
        {msgs.map((m, i) => (
          <div key={i} className={`bubble ${m.role}`}>
            {m.text || (m.role === "assistant" ? "..." : "")}
            {m.role === "assistant" && m.meta ? <div className="meta">{m.meta}</div> : null}
          </div>
        ))}
        <div ref={endRef} />
      </div>
      <div className="inputbar">
        <textarea
          value={input}
          placeholder="Message CHERI..."
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              send();
            }
          }}
        />
        <button onClick={send} disabled={busy}>Send</button>
      </div>
    </div>
  );
}