import { useEffect, useState } from "react";
import { invoke } from "@tauri-apps/api/core";
import { backendUp, getJson } from "../api";
import { useHideOnClose } from "../useHideOnClose";

type Models = { configured: Record<string, string>; loaded: string[] };
type Conv = { id: number; title: string; updated_at: string };

export default function DashboardView() {
  useHideOnClose();
  const [up, setUp] = useState(false);
  const [models, setModels] = useState<Models | null>(null);
  const [convs, setConvs] = useState<Conv[]>([]);

  useEffect(() => {
    let alive = true;
    const load = async () => {
      const ok = await backendUp();
      if (!alive) return;
      setUp(ok);
      if (!ok) return;
      try {
        const m = await getJson<Models>("/models");
        const c = await getJson<Conv[]>("/conversations");
        if (alive) {
          setModels(m);
          setConvs(c);
        }
      } catch {
        /* ignore */
      }
    };
    load();
    const t = setInterval(load, 5000);
    return () => {
      alive = false;
      clearInterval(t);
    };
  }, []);

  return (
    <div className="dash">
      <h1>CHERI Dashboard</h1>
      <p>
        Backend: <b className={up ? "ok" : "bad"}>{up ? "online" : "offline"}</b>
      </p>

      <h2>Models</h2>
      {models ? (
        <table>
          <tbody>
            {Object.entries(models.configured).map(([k, v]) => (
              <tr key={k}>
                <td>{k}</td>
                <td>{v}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : (
        <p className="hint">No data.</p>
      )}
      <p>Loaded in memory now: {models && models.loaded.length ? models.loaded.join(", ") : "none"}</p>

      <h2>Conversations</h2>
      {convs.length === 0 ? (
        <p className="hint">No conversations yet.</p>
      ) : (
        <table>
          <tbody>
            {convs.map((c) => (
              <tr key={c.id}>
                <td>#{c.id}</td>
                <td>{c.title}</td>
                <td>{c.updated_at}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      <p style={{ marginTop: 24 }}>
        <button className="small danger" onClick={() => invoke("quit")}>Quit CHERI</button>
      </p>
    </div>
  );
}