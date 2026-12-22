import { useEffect, useRef, useState } from "react";
import { getCurrentWindow, Window, currentMonitor } from "@tauri-apps/api/window";
import { PhysicalPosition } from "@tauri-apps/api/dpi";
import { listen } from "@tauri-apps/api/event";
import { backendUp } from "../api";
import { showWindow } from "../windows";

async function toggleChat() {
  const chat = await Window.getByLabel("chat");
  if (!chat) return;
  if (await chat.isVisible()) {
    await chat.hide();
    return;
  }
  const icon = getCurrentWindow();
  const pos = await icon.outerPosition();
  const iconSize = await icon.outerSize();
  const size = await chat.outerSize();
  const gap = 8;
  let x = pos.x + iconSize.width - size.width;
  let y = pos.y - size.height - gap;
  if (y < 0) y = pos.y + iconSize.height + gap;
  if (x < 0) x = 0;
  await chat.setPosition(new PhysicalPosition(x, y));
  await chat.show();
  await chat.setFocus();
}

export default function IconView() {
  const [up, setUp] = useState(false);
  const [busy, setBusy] = useState(false);
  const downAt = useRef<{ x: number; y: number } | null>(null);

  // backend health every 5 seconds
  useEffect(() => {
    let alive = true;
    const check = async () => {
      const ok = await backendUp();
      if (alive) setUp(ok);
    };
    check();
    const t = setInterval(check, 5000);
    return () => {
      alive = false;
      clearInterval(t);
    };
  }, []);

  // the chat window tells us when CHERI is answering
  useEffect(() => {
    const un = listen<boolean>("cheri-busy", (e) => setBusy(e.payload));
    return () => {
      un.then((f) => f());
    };
  }, []);

  // restore or choose the icon position, and remember it when moved
  useEffect(() => {
    const win = getCurrentWindow();
    (async () => {
      const saved = localStorage.getItem("cheri.iconPos");
      if (saved) {
        const p = JSON.parse(saved);
        await win.setPosition(new PhysicalPosition(p.x, p.y));
      } else {
        const mon = await currentMonitor();
        if (mon) {
          const size = await win.outerSize();
          await win.setPosition(
            new PhysicalPosition(
              mon.position.x + mon.size.width - size.width - 40,
              mon.position.y + mon.size.height - size.height - 120
            )
          );
        }
      }
    })();
    const un = win.onMoved(({ payload }) =>
      localStorage.setItem("cheri.iconPos", JSON.stringify({ x: payload.x, y: payload.y }))
    );
    return () => {
      un.then((f) => f());
    };
  }, []);

  const onMouseDown = (e: React.MouseEvent) => {
    if (e.button === 0) downAt.current = { x: e.screenX, y: e.screenY };
  };
  const onMouseMove = (e: React.MouseEvent) => {
    const d = downAt.current;
    if (d && (Math.abs(e.screenX - d.x) > 4 || Math.abs(e.screenY - d.y) > 4)) {
      downAt.current = null;
      getCurrentWindow().startDragging();
    }
  };
  const onMouseUp = () => {
    if (downAt.current) {
      downAt.current = null;
      toggleChat();
    }
  };

  const state = !up ? "down" : busy ? "busy" : "up";

  return (
    <div
      className="icon-wrap"
      onMouseDown={onMouseDown}
      onMouseMove={onMouseMove}
      onMouseUp={onMouseUp}
      onContextMenu={(e) => {
        e.preventDefault();
        showWindow("dashboard");
      }}
    >
      <div className={`orb ${state}`} title="CHERI: click to chat, right-click for dashboard">
        C
      </div>
    </div>
  );
}