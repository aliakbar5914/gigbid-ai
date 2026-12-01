import { Link } from "react-router-dom";
import { api } from "../lib/api/client";
import { ErrorBox, Loading, useLoad } from "../components/ui";

/** Kanban: drafted → submitted → viewed → replied → interview → hired / lost. */
export function Pipeline() {
  const p = useLoad(() => api.pipeline());
  if (p.loading) return <Loading />;
  if (p.error || !p.data) return <ErrorBox error={p.error} />;
  return (
    <>
      <h1>Pipeline</h1>
      <button onClick={() => api.syncPipeline().then(p.reload)}>Sync with marketplace</button>
      <div className="kanban" role="list">
        {p.data.lanes.map((lane) => (
          <section key={lane} className="lane" role="listitem" aria-label={lane} data-testid={`lane-${lane}`}>
            <h3>
              {lane} ({p.data!.board[lane].length})
            </h3>
            {p.data!.board[lane].map((c) => (
              <div key={c.thread_id} className="kc">
                <Link to={lane === "drafted" ? `/studio/${encodeURIComponent(c.thread_id)}` : `/jobs/${encodeURIComponent(c.thread_id)}`}>
                  {c.title}
                </Link>
                <div className="mute">
                  {c.price} · {c.connects} Connects
                </div>
              </div>
            ))}
          </section>
        ))}
      </div>
    </>
  );
}
