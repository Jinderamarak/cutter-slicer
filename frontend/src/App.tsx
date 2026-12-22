import { useSyncExternalStore } from "react";
import { DrawingsPage } from "./DrawingsPage";
import { EditorPage } from "./EditorPage";

const subscribe = (callback: () => void) => {
  window.addEventListener("hashchange", callback);
  return () => window.removeEventListener("hashchange", callback);
};

export const drawingHref = (id: string) => `#/drawings/${id}`;

export function App() {
  const hash = useSyncExternalStore(subscribe, () => window.location.hash);
  const id = /^#\/drawings\/([\w-]+)$/.exec(hash)?.[1];
  return id ? <EditorPage key={id} id={id} /> : <DrawingsPage />;
}
