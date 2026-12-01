import { Link, useParams } from "react-router-dom";
import { api } from "../lib/api/client";
import { Badge, ErrorBox, Loading, riskBadge, useLoad } from "../components/ui";

type Match = { requirement: string; evidence_ids: string[]; strength: string };

/** Job detail: JobSpec, risk report, requirement-to-evidence matrix, price and decision reasons. */
export function JobDetail() {
  const tid = decodeURIComponent(useParams().id ?? "");
  const run = useLoad(() => api.run(tid), [tid]);
  if (run.loading) return <Loading />;
  if (run.error || !run.data) return <ErrorBox error={run.error} />;
  const d = run.data;
  const spec = (d.job_spec ?? {}) as Record<string, string[] | string>;
  const risk = (d.risk ?? {}) as { score?: number; flags?: string[]; explanation?: string; injection_detected?: boolean };
  const fit = (d.fit ?? {}) as { score?: number; matches?: Match[]; missing?: string[] };
  const ev = d.evidence as Record<string, { title: string; snippet: string }>;
  const price = d.price as { type: string; amount: number; connects_cost: number; rationale: string } | null;
  const decision = d.decision as { action: string; reasons: string[] } | null;
  return (
    <>
      <h1>{(d.job as { title?: string } | null)?.title}</h1>
      <p>
        Status <b>{d.status}</b>{" "}
        {d.pending && (
          <Link className="btn pri" to={`/studio/${encodeURIComponent(tid)}`}>
            Open proposal studio
          </Link>
        )}{" "}
        <Link to={`/runs/${encodeURIComponent(tid)}`}>Run trace</Link>
      </p>
      <div className="grid">
        <section className="card" aria-label="Job spec">
          <h2>JobSpec</h2>
          <p>Deliverables: {(spec.deliverables as string[] | undefined)?.join("; ") || "–"}</p>
          <p>Skills: {(spec.required_skills as string[] | undefined)?.join(", ") || "–"}</p>
          <p>Screening questions: {(spec.screening_questions as string[] | undefined)?.join(" / ") || "none"}</p>
        </section>
        <section className="card" aria-label="Risk report">
          <h2>Risk report</h2>
          <p>{riskBadge(risk.score, risk.flags ?? [])}</p>
          {risk.injection_detected && <p><Badge kind="warn">instructions aimed at AI found in the post: ignored</Badge></p>}
          <p className="mute">{risk.explanation}</p>
        </section>
        <section className="card" aria-label="Decision">
          <h2>Bid or skip</h2>
          <p>{decision ? <Badge kind={decision.action === "bid" ? "ok" : "warn"}>{decision.action}</Badge> : "–"}</p>
          <ul>{decision?.reasons.map((r) => <li key={r}>{r}</li>)}</ul>
          {price && (
            <>
              <h3>Price</h3>
              <p>
                {price.type} ${price.amount} · {price.connects_cost} Connects
              </p>
              <p className="mute">{price.rationale}</p>
            </>
          )}
        </section>
      </div>
      <h2>Requirement → evidence (fit {fit.score?.toFixed(2)})</h2>
      <table className="cards-m" data-testid="evidence-matrix">
        <thead>
          <tr>
            <th>Requirement</th>
            <th>Strength</th>
            <th>Portfolio evidence</th>
          </tr>
        </thead>
        <tbody>
          {(fit.matches ?? []).map((m) => (
            <tr key={m.requirement}>
              <td data-label="Requirement">{m.requirement}</td>
              <td data-label="Strength">
                <Badge kind={m.strength === "strong" ? "ok" : m.strength === "partial" ? "warn" : "bad"}>{m.strength}</Badge>
              </td>
              <td data-label="Evidence">
                {m.evidence_ids.length ? m.evidence_ids.map((id) => <div key={id}><b>{id}</b> {ev[id]?.title}</div>) : <i>none: will not be claimed</i>}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}
