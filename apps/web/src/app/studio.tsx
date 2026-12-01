import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api } from "../lib/api/client";
import { ApprovalPanel } from "../components/ApprovalPanel";
import { Empty, ErrorBox, Loading, useLoad } from "../components/ui";

/** Proposal studio (also used for message approvals). The pending approval comes from the
 * LangGraph checkpointer, so a page refresh never loses it. */
export function Studio() {
  const tid = decodeURIComponent(useParams().id ?? "");
  const pending = useLoad(() => api.pending(tid), [tid]);
  const [result, setResult] = useState("");
  if (result)
    return (
      <>
        <h1>Proposal studio</h1>
        <p className="card" data-testid="result" role="status">
          {result}
        </p>
        <Link to={`/runs/${encodeURIComponent(tid)}`}>See the run</Link> · <Link to="/pipeline">Pipeline</Link>
      </>
    );
  if (pending.loading) return <Loading what="Loading draft" />;
  if (pending.error) {
    const notFound = String(pending.error).includes("404");
    return notFound ? <Empty>Nothing is waiting for approval on this thread.</Empty> : <ErrorBox error={pending.error} />;
  }
  return (
    <>
      <h1>Proposal studio</h1>
      {pending.data?.route_reason && <p className="mute">Why you are seeing this: {pending.data.route_reason}</p>}
      {pending.data?.client_brief && (
        <p className="card">
          <b>Client brief:</b> {pending.data.client_brief.summary}
        </p>
      )}
      <ApprovalPanel threadId={tid} pending={pending.data!} onDone={setResult} />
    </>
  );
}
