import { useEffect, useRef } from "react";

type Listener = (id: string | null) => void;

const listeners = new Set<Listener>();
let source: EventSource | null = null;

function connect() {
  source = new EventSource("/api/events");
  // Changes may have been missed while disconnected, so everyone reloads
  source.onopen = () => listeners.forEach((listener) => listener(null));
  source.addEventListener("drawing", (event) => {
    const { id } = JSON.parse(event.data) as { id: string };
    listeners.forEach((listener) => listener(id));
  });
}

/** Calls back when a drawing changed on the server; with null when any may have changed. */
export function useDrawingEvents(callback: Listener) {
  const latest = useRef(callback);
  useEffect(() => {
    latest.current = callback;
  });
  useEffect(() => {
    const listener: Listener = (id) => latest.current(id);
    listeners.add(listener);
    if (!source) connect();
    return () => {
      listeners.delete(listener);
      if (listeners.size === 0) {
        source?.close();
        source = null;
      }
    };
  }, []);
}
