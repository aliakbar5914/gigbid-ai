import { useState } from "react";
import { api, ApiError, Pending } from "../lib/api/client";
import { EvidenceHover } from "./EvidenceHover";
import { Badge } from "./ui";

/** Split the letter into sentences and attach each claim's evidence by text match. */
function annotate(p: Pending) {
  const letter = p.draft?.cover_letter ?? "";
  const verdict = new Map((p.verification?.checks ?? []).map((c) => [c.claim, c.verdict]));
  const sentences = letter.split(/(?<=[.!?])\s+/);
  return sentences.map((s) => {
    const claim = p.draft?.claims.find((c) => s.includes(c.text) || c.text.includes(s.trim()));
    return { s, ids: claim?.evidence_ids ?? null, verdict: claim ? verdict.get(claim.text) : undefined };
  });
}

/** Approve / edit / reject a pending proposal or message. Resumes the LangGraph interrupt. */
export function ApprovalPanel({ threadId, pending, onDone }: { threadId: string; pending: Pending; onDone: (msg: string) => void }) {
  const isProposal = pending.kind === "proposal_approval";
  const original = isProposal ? pending.draft?.cover_letter ?? "" : pending.reply ?? "";
  const [editing, setEditing] = useState(false);
  const [text, setText] = useState(original);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");

  const act = async (body: Parameters<typeof api.decide>[1], label: string) => {
    setBusy(true);
    setErr("");
    try {
      const r = await api.decide(threadId, body);
      onDone(`${label}: status ${r.status}${r.awaiting_approval ? " (re-checked, waiting for your approval again)" : ""}`);
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  const regenerate = async (i: number) => {
    const r = await api.regenerate(threadId, i);
    setText(r.text);
    setEditing(true);
  };

  return (
    <section className="card" aria-label="Approval">
      <h2>{isProposal ? "Proposal draft" : `Suggested reply (${pending.intent})`}</h2>
      {!editing ? (
        <p data-testid="draft">
          {isProposal
            ? annotate(pending).map((x, i) =>
                x.ids ? (
                  <EvidenceHover key={i} ids={x.ids} evidence={pending.evidence ?? {}} verdict={x.verdict}>
                    {x.s}{" "}
                  </EvidenceHover>
                ) : (
                  <span key={i}>{x.s} </span>
                ),
              )
            : original}
        </p>
      ) : (
        <>
          <label htmlFor="edit">Edit draft (your edit is re-checked by Compliance and learned for style)</label>
          <textarea id="edit" rows={10} value={text} onChange={(e) => setText(e.target.value)} />
          <p className="mute">{text.length} characters (minimum 200 for proposals)</p>
        </>
      )}

      {pending.slots && pending.slots.length > 0 && (
        <ul aria-label="Interview slots">
          {pending.slots.map((s) => (
            <li key={s.start}>{s.start.replace("T", " ")}</li>
          ))}
        </ul>
      )}

      {isProposal && (
        <>
          <h3>Critic and compliance</h3>
          <ul>
            {(pending.critiques ?? []).map((c, i) => (
              <li key={i}>
                Critic round {i + 1}: {c.approve ? <Badge kind="ok">approved</Badge> : <Badge kind="warn">sent back</Badge>}{" "}
                {c.issues.join("; ")}
              </li>
            ))}
            <li>
              Compliance:{" "}
              {pending.compliance?.allowed ? <Badge kind="ok">allowed</Badge> : <Badge kind="bad">blocked</Badge>}{" "}
              {pending.compliance?.violations.join(", ")}
            </li>
          </ul>
          <h3>Dry-run preview (what will be sent)</h3>
          <p data-testid="dry-run">
            Bid {pending.price?.type} ${pending.price?.amount} · costs <b>{pending.dry_run_preview?.connects_cost} Connects</b> (balance{" "}
            {pending.dry_run_preview?.balance_before} → {pending.dry_run_preview?.balance_after})
          </p>
          <p className="mute">{pending.price?.rationale}</p>
          {!editing && (
            <p>
              Regenerate one paragraph:{" "}
              {[0, 1, 2].map((i) => (
                <button key={i} onClick={() => regenerate(i)} disabled={busy}>
                  ¶{i + 1}
                </button>
              ))}
            </p>
          )}
        </>
      )}

      <div className="sticky-actions">
        {!editing ? (
          <>
            <button className="pri" disabled={busy} onClick={() => act({ action: "approve" }, "Approved")}>
              {isProposal ? "Approve and send" : "Approve and send reply"}
            </button>
            <button disabled={busy} onClick={() => setEditing(true)}>
              Edit
            </button>
          </>
        ) : (
          <>
            <button className="pri" disabled={busy || (isProposal && text.length < 200)} onClick={() => act({ action: "edit", text }, "Edited")}>
              Save edit
            </button>
            <button disabled={busy} onClick={() => (setEditing(false), setText(original))}>
              Cancel
            </button>
          </>
        )}
        <label htmlFor="reason" className="sr">
          Reject reason
        </label>
        <input id="reason" aria-label="Reject reason" placeholder="Reason for rejecting" value={reason} onChange={(e) => setReason(e.target.value)} />
        <button disabled={busy || !reason.trim()} onClick={() => act({ action: "reject", reason }, "Rejected")}>
          Reject
        </button>
      </div>
      {err && (
        <p role="alert" className="err">
          {err}
        </p>
      )}
    </section>
  );
}
