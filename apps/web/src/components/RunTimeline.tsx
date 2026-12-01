import { useEffect, useState } from "react";
import { api } from "../lib/api/client";

export interface RunEvent {
  node: string;
  info?: Record<string, unknown>;
  status?: string | null;
  ts?: number;
}

/** Live node-by-node progress over Server-Sent Events (EventSource sends the session cookie). */
export function useRunEvents(threadId: string | null) {
  const [events, setEvents] = useState<RunEvent[]>([]);
  const [done, setDone] = useState(false);
  useEffect(() => {
    if (!threadId) return;
    setEvents([]);
    setDone(false);
    const es = new EventSource(api.eventsUrl(threadId));
    es.onmessage = (m) => {
      const ev = JSON.parse(m.data) as RunEvent;
      if (ev.node === "__done__" || ev.node === "__error__") {
        setDone(true);
        if (ev.node === "__error__") setEvents((e) => [...e, ev]);
        es.close();
      } else setEvents((e) => [...e, ev]);
    };
    es.onerror = () => {
      setDone(true);
      es.close();
    };
    return () => es.close();
  }, [threadId]);
  return { events, done };
}

export function RunTimeline({ events, done }: { events: RunEvent[]; done: boolean }) {
  return (
    <div>
      <ol className="tl" aria-live="polite" data-testid="timeline">
        {events.map((e, i) => (
          <li key={i} className={e.node === "supervisor" ? "sup" : ""}>
            <b>{e.node}</b> <span className="mute">{summarise(e)}</span>
          </li>
        ))}
      </ol>
      {!done && <p className="mute" role="status">Running… each step appears as soon as it finishes.</p>}
    </div>
  );
}

function summarise(e: RunEvent) {
  const i = e.info ?? {};
  if (e.node === "supervisor") return `→ ${i.next}: ${i.reason}`;
  return Object.entries(i)
    .filter(([k]) => !["tools"].includes(k))
    .map(([k, v]) => `${k}=${Array.isArray(v) ? v.join("/") : String(v)}`)
    .join(", ")
    .slice(0, 160);
}
