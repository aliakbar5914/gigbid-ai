import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../lib/api/client";
import { Empty, ErrorBox, Loading, useLoad } from "../components/ui";

/** Client threads; "Suggest reply" runs the conversation graph, approval happens in the studio. */
export function Messages() {
  const threads = useLoad(() => api.threads());
  const nav = useNavigate();
  const [busy, setBusy] = useState("");
  const suggest = async (id: string) => {
    setBusy(id);
    try {
      const r = await api.draftReply(id);
      nav(`/studio/${encodeURIComponent(r.thread_id)}`);
    } finally {
      setBusy("");
    }
  };
  if (threads.loading) return <Loading />;
  if (threads.error) return <ErrorBox error={threads.error} />;
  if (!threads.data?.length) return <Empty>No client conversations yet.</Empty>;
  return (
    <>
      <h1>Messages</h1>
      {threads.data.map((t) => (
        <section key={t.thread_id} className="card" data-testid={`thread-${t.thread_id}`}>
          <h2>
            {t.thread_id} <span className="mute">job {t.job_id}</span>
          </h2>
          {t.messages.map((m, i) => (
            <p key={i}>
              <b>{m.from}:</b> {m.text}
            </p>
          ))}
          <p className="mute">{t.status ? `last reply: ${t.status}` : ""}</p>
          <button className="pri" disabled={busy === t.thread_id} onClick={() => suggest(t.thread_id)}>
            {busy === t.thread_id ? "Drafting…" : "Suggest reply"}
          </button>
        </section>
      ))}
    </>
  );
}
