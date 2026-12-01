/** A claim in the draft; hover or keyboard-focus shows the portfolio evidence behind it. */
export function EvidenceHover({
  ids,
  evidence,
  verdict,
  children,
}: {
  ids: string[];
  evidence: Record<string, { title: string; snippet: string }>;
  verdict?: string;
  children: React.ReactNode;
}) {
  const tipId = `ev-${ids.join("-")}-${Math.random().toString(36).slice(2, 7)}`;
  return (
    <span className={`claim ${verdict === "unsupported" ? "bad" : ""}`} tabIndex={0} aria-describedby={tipId} data-testid="claim">
      {children}
      <span className="pop" role="tooltip" id={tipId}>
        {ids.length === 0 && <i>No evidence: this sentence was removed or must be rewritten.</i>}
        {ids.map((id) => (
          <span key={id} style={{ display: "block", marginBottom: 6 }}>
            <b>{id}</b>: {evidence[id]?.title ?? "(unknown id)"}
            <br />
            <i>{evidence[id]?.snippet?.slice(0, 220)}</i>
          </span>
        ))}
        {verdict && <span className="mute">verifier: {verdict}</span>}
      </span>
    </span>
  );
}
