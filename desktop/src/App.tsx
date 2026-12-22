import { useEffect, useState } from "react";
import "./App.css";
import IconView from "./views/IconView";
import ChatView from "./views/ChatView";
import DashboardView from "./views/DashboardView";

function currentRoute() {
  return window.location.hash.replace("#", "") || "/icon";
}

export default function App() {
  const [route, setRoute] = useState(currentRoute());
  useEffect(() => {
    const onHash = () => setRoute(currentRoute());
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  if (route.startsWith("/chat")) return <ChatView />;
  if (route.startsWith("/dashboard")) return <DashboardView />;
  return <IconView />;
}