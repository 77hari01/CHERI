import { Window } from "@tauri-apps/api/window";

export async function showWindow(label: string) {
  const w = await Window.getByLabel(label);
  if (w) {
    await w.show();
    await w.setFocus();
  }
}