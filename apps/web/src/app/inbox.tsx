import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "../lib/api/client";
import { Badge, Empty, ErrorBox, Loading, riskBadge, useLoad } from "../components/ui";

/** Job inbox: ranked by fit, risk badges, recommended action, price and Connects cost. */
export function Inbox() {
  const [q, setQ] = useState("");
  const [query, setQuery] = useState("");
  const [onlyBid, setOnlyBid] = useState(false);
  const jobs = useLoad(() => api.inbox(query), [query]);
  const nav = useNavigate();

  const analyse = async (jobId: string) => {
    const r = await api.runJob(jobId);
    nav(`/runs/${encodeURIComponent(r.thread_id)}`);
  };

  const rows = (jobs.data ?? []).filter((j) => !onlyBid || j.run?.action === "bid");
  return (
    <>
      <h1>Job inbox</h1>
      <form className="card" onSubmit={(e) => (e.preventDefault(), setQuery(q))} aria-label="Filter jobs">
        <label htmlFor="q">Search</label>
        <input id="q" value={q} onChange={(e) => setQ(e.target.value)} placeholder="e.g. stripe, rag, dbt" />
        <label>
          <input type="checkbox" checked={onlyBid} onChange={(e) => setOnlyBid(e.target.checked)} /> Recommended bids only
        </label>
      </form>
      {jobs.loading && <Loading what="Loading jobs" />}
      {jobs.error != null && <ErrorBox error={jobs.error} />}
      {!jobs.loading && rows.length === 0 && <Empty>No jobs match. Try another search.</Empty>}
      <table className="cards-m">
        <thead>
          <tr>
            <th>Job</th>
            <th>Fit</th>
            <th>Risk</th>
            <th>Recommended</th>
            <th>Price</th>
            <th>Connects</th>
            <th />
          </tr>
        </thead>
        <tbody>
          {rows.map((j) => (
            <tr key={j.job_id} data-testid={`job-${j.job_id}`}>
              <td data-label="Job">
                {j.run ? <Link to={`/jobs/${encodeURIComponent(j.run.thread_id)}`}>{j.title}</Link> : j.title}
                <div className="mute">{j.category}</div>
              </td>
              <td data-label="Fit">{j.run?.fit != null ? j.run.fit.toFixed(2) : "–"}</td>
              <td data-label="Risk">{riskBadge(j.run?.risk, j.run?.flags ?? [])}</td>
              <td data-label="Recommended">
                {j.run?.action ? <Badge kind={j.run.action === "bid" ? "ok" : j.run.action === "skip" ? "bad" : "warn"}>{j.run.action}</Badge> : "–"}
                {j.run?.status && <div className="mute">{j.run.status}</div>}
              </td>
              <td data-label="Price">{j.run?.price ?? "–"}</td>
              <td data-label="Connects">{j.run?.connects ?? j.connects_cost ?? "–"}</td>
              <td>
                {!j.run && <button onClick={() => analyse(j.job_id)}>Analyse</button>}
                {j.run?.status === "awaiting_approval" && (
                  <Link className="btn pri" to={`/studio/${encodeURIComponent(j.run.thread_id)}`}>
                    Review draft
                  </Link>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}
