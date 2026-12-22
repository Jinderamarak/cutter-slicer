import { useSyncExternalStore } from "react";
import { CutterPage } from "./CutterPage";
import { CuttersPage } from "./CuttersPage";
import { DrawingsPage } from "./DrawingsPage";
import { EditorPage } from "./EditorPage";
import { NewCuttersPage } from "./NewCuttersPage";
import { PrintsPage } from "./PrintsPage";
import { ProfilesPage } from "./ProfilesPage";

const subscribe = (callback: () => void) => {
  window.addEventListener("hashchange", callback);
  return () => window.removeEventListener("hashchange", callback);
};

export function App() {
  const hash = useSyncExternalStore(subscribe, () => window.location.hash);
  const [path = "", query] = hash.replace(/^#\/?/, "").split("?");
  const [section, id, action] = path.split("/");

  if (section === "drawings" && id && action === "cutters") {
    const outlines = new URLSearchParams(query).get("outlines")?.split(",") ?? [];
    return <NewCuttersPage key={hash} drawingId={id} outlineIds={outlines} />;
  }
  if (section === "drawings" && id) return <EditorPage key={id} id={id} />;
  if (section === "cutters" && id) return <CutterPage key={id} id={id} />;
  if (section === "cutters") return <CuttersPage />;
  if (section === "prints") return <PrintsPage />;
  if (section === "profiles") return <ProfilesPage />;
  return <DrawingsPage />;
}
