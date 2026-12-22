import { API, TOKEN } from "./config";

export async function getJson<T>(path: string): Promise<T> {
  const r = await fetch(API + path, { headers: { "X-CHERI-Token": TOKEN } });
  if (!r.ok) throw new Error(String(r.status));
  return r.json();
}

export async function backendUp(): Promise<boolean> {
  try {
    const r = await fetch(API + "/health");
    return r.ok;
  } catch {
    return false;
  }
}