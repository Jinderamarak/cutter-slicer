import { useEffect, useRef } from "react";

type Kind = "drawing" | "cutter" | "profile" | "slice" | "print" | "scan";
type Listener = (kind: Kind, id: string | null) => void;

const listeners = new Set<Listener>();
let source: EventSource | null = null;

function connect() {
  source = new EventSource("/api/events");
  const kinds: Kind[] = ["drawing", "cutter", "profile", "slice", "print", "scan"];
  // Changes may have been missed while disconnected, so everyone reloads
  source.onopen = () =>
    listeners.forEach((listener) => kinds.forEach((kind) => listener(kind, null)));
  for (const kind of kinds) {
    source.addEventListener(kind, (event: MessageEvent<string>) => {
      const { id } = JSON.parse(event.data) as { id: string };
      listeners.forEach((listener) => listener(kind, id));
    });
  }
}

/** Calls back when one changed on the server; with null when any may have changed. */
export function useServerEvents(kind: Kind, callback: (id: string | null) => void) {
  const latest = useRef(callback);
  useEffect(() => {
    latest.current = callback;
  });
  useEffect(() => {
    const listener: Listener = (changed, id) => {
      if (changed === kind) latest.current(id);
    };
    listeners.add(listener);
    if (!source) connect();
    return () => {
      listeners.delete(listener);
      if (listeners.size === 0) {
        source?.close();
        source = null;
      }
    };
  }, [kind]);
}
