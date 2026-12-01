import { api } from "../lib/api/client";
import { Empty, ErrorBox, Loading, useLoad } from "../components/ui";

/** Reply and hire rate by category, Connects vs outcomes, cost and latency, rejection reasons. */
export function AnalyticsPage() {
  const a = useLoad(() => api.analytics());
  if (a.loading) return <Loading />;
  if (a.error || !a.data) return <ErrorBox error={a.error} />;
  const d = a.data;
  if (d.jobs_analysed === 0) return <Empty>No data yet: analyse a few jobs from the inbox first.</Empty>;
  return (
    <>
      <h1>Analytics</h1>
      <div className="grid">
        <section className="card">
          <h2>Funnel</h2>
          <p>
            {d.jobs_analysed} jobs analysed · {d.connects.proposals} proposals · {d.connects.replies} replies · {d.connects.hires} hires
          </p>
          <p>Decisions: {Object.entries(d.decisions).map(([k, v]) => `${k} ${v}`).join(" · ")}</p>
        </section>
        <section className="card">
          <h2>Connects</h2>
          <p data-testid="connects-spent">
            {d.connects.spent} spent →{" "}
            {d.connects.replies ? `${(d.connects.spent / d.connects.replies).toFixed(1)} per reply` : "no replies yet"}
          </p>
        </section>
        <section className="card">
          <h2>Cost and speed</h2>
          <p>
            Latency per job p50 {d.latency_s.p50 ?? "–"} s · p95 {d.latency_s.p95 ?? "–"} s (n={d.latency_s.n})
          </p>
          <p>
            Cost per proposal ${d.cost_usd_per_proposal.mean ?? "–"} · {d.tokens_per_job ?? "–"} tokens per job
          </p>
        </section>
      </div>
      <h2>By category</h2>
      <table className="cards-m">
        <thead>
          <tr>
            <th>Category</th>
            <th>Sent</th>
            <th>Reply rate</th>
            <th>Hire rate</th>
          </tr>
        </thead>
        <tbody>
          {d.categories.map((c) => (
            <tr key={c.category}>
              <td data-label="Category">{c.category}</td>
              <td data-label="Sent">{c.sent}</td>
              <td data-label="Reply rate">{(c.reply_rate * 100).toFixed(0)}%</td>
              <td data-label="Hire rate">{(c.hire_rate * 100).toFixed(0)}%</td>
            </tr>
          ))}
        </tbody>
      </table>
      <h2>Top rejection reasons</h2>
      <ol>
        {d.top_rejection_reasons.map(([r, n]) => (
          <li key={r}>
            {r} ({n})
          </li>
        ))}
      </ol>
    </>
  );
}
