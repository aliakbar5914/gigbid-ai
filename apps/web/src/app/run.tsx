import { Link, useParams } from "react-router-dom";
import { api } from "../lib/api/client";
import { RunTimeline, useRunEvents } from "../components/RunTimeline";
import { ErrorBox, useLoad } from "../components/ui";

/** Agent run viewer: live node-by-node progress (SSE), stored trace, checkpoint history + replay. */
export function RunViewer() {
  const tid = decodeURIComponent(useParams().id ?? "");
  const { events, done } = useRunEvents(tid);
  const detail = useLoad(() => api.run(tid), [tid, done]);
  const hist = useLoad(() => api.history(tid), [tid, done]);
  const d = detail.data;
  return (
    <>
      <h1>Run {tid.split(":").slice(1).join(":")}</h1>
      <p>
        Status <b data-testid="run-status">{d?.status ?? "running"}</b>
        {d?.pending && (
          <>
            {" · "}
            <Link className="btn pri" to={`/studio/${encodeURIComponent(tid)}`}>
              Review and approve
            </Link>
          </>
        )}
        {d?.trace_url && (
          <>
            {" · "}
            <a href={d.trace_url} target="_blank" rel="noreferrer">
              Full trace (LangSmith)
            </a>
          </>
        )}
        {" · "}
        <Link to={`/jobs/${encodeURIComponent(tid)}`}>Job detail</Link>
      </p>
      <h2>Live</h2>
      {events.length > 0 || !done ? <RunTimeline events={events} done={done} /> : <p className="mute">No live run right now.</p>}
      {detail.error != null && <ErrorBox error={detail.error} />}
      <h2>Stored execution trace</h2>
      <ol className="tl">
        {(d?.trace ?? []).map((t, i) => {
          const { node, ts: _ts, ...rest } = t as { node: string; ts: number };
          return (
            <li key={i}>
              <b>{node}</b> <span className="mute">{JSON.stringify(rest).slice(0, 180)}</span>
            </li>
          );
        })}
      </ol>
      {(d?.errors ?? []).length > 0 && <pre className="err">{d?.errors.join("\n")}</pre>}
      <h2>Checkpoint history (replay from any node)</h2>
      <table className="cards-m">
        <tbody>
          {(hist.data ?? []).map((h) => (
            <tr key={h.checkpoint_id ?? ""}>
              <td data-label="Step">{h.step}</td>
              <td data-label="Next">{h.next.join(", ") || "end"}</td>
              <td data-label="Status">{h.status}</td>
              <td>
                {h.checkpoint_id && h.next.length > 0 && (
                  <button onClick={() => api.replay(tid, h.checkpoint_id!).then(() => location.reload())}>Replay from here</button>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}
