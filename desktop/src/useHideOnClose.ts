import { useEffect } from "react";
import { getCurrentWindow } from "@tauri-apps/api/window";

export function useHideOnClose() {
  useEffect(() => {
    const win = getCurrentWindow();
    const un = win.onCloseRequested(async (e) => {
      e.preventDefault();
      await win.hide();
    });
    return () => {
      un.then((f) => f());
    };
  }, []);
}