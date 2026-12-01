import { useState } from "react";
import { api, User } from "../lib/api/client";
import { Badge, ErrorBox, useLoad } from "../components/ui";

/** Autonomy, budgets, saved searches, connected accounts, portfolio, memory viewer. */
export function SettingsPage({ user, onUser }: { user: User; onUser: (u: User) => void }) {
  const s = user.settings as Record<string, unknown>;
  const [autonomy, setAutonomy] = useState(String(s.autonomy ?? "suggest"));
  const [budget, setBudget] = useState(Number(s.weekly_connects_budget ?? 60));
  const [searches, setSearches] = useState(((s.saved_searches as string[]) ?? []).join(", "));
  const [saved, setSaved] = useState("");
  const memory = useLoad(() => api.memory());
  const portfolio = useLoad(() => api.portfolio());
  const upwork = useLoad(() => api.upworkStatus());
  const [cs, setCs] = useState({ title: "", text: "" });

  const save = async () => {
    const u = await api.saveSettings({
      autonomy: autonomy as "suggest" | "auto_skip_low_fit",
      weekly_connects_budget: budget,
      saved_searches: searches.split(",").map((x) => x.trim()).filter(Boolean),
    });
    onUser(u);
    setSaved("Saved");
  };

  const connectUpwork = async () => {
    try {
      const r = await api.upworkConnect();
      window.location.href = r.authorize_url;
    } catch (e) {
      alert(String(e));
    }
  };

  return (
    <>
      <h1>Settings</h1>
      <section className="card" aria-label="Autonomy and budgets">
        <h2>Autonomy and budgets</h2>
        <label htmlFor="aut">Autonomy</label>
        <select id="aut" value={autonomy} onChange={(e) => setAutonomy(e.target.value)}>
          <option value="suggest">Suggest only (I review every job)</option>
          <option value="auto_skip_low_fit">Auto-skip low-fit jobs (never auto-send)</option>
        </select>
        <label htmlFor="bud">Weekly Connects budget</label>
        <input id="bud" type="number" value={budget} onChange={(e) => setBudget(+e.target.value)} />
        <label htmlFor="ss">Saved searches (comma separated)</label>
        <input id="ss" value={searches} onChange={(e) => setSearches(e.target.value)} />
        <button className="pri" onClick={save}>
          Save
        </button>{" "}
        <span role="status">{saved}</span>
      </section>

      <section className="card" aria-label="Connected accounts">
        <h2>Connected accounts</h2>
        <p>
          GigSim: <Badge kind="ok">connected</Badge>
        </p>
        <p>
          Upwork (official MCP, OAuth 2.1):{" "}
          {upwork.data?.connected ? <Badge kind="ok">connected</Badge> : <Badge kind="mute">{upwork.data?.state ?? "not connected"}</Badge>}{" "}
          {!upwork.data?.connected && <button onClick={connectUpwork}>Connect Upwork</button>}
        </p>
        <p className="mute">Live mode only creates drafts; you confirm every proposal on Upwork yourself.</p>
      </section>

      <section className="card" aria-label="Portfolio">
        <h2>Portfolio ({portfolio.data?.length ?? 0} items, persona {user.persona})</h2>
        <ul>{(portfolio.data ?? []).slice(0, 30).map((p) => <li key={p.id}><b>{p.id}</b> {p.type}: {p.title}</li>)}</ul>
        <h3>Add a case study</h3>
        <label htmlFor="cst">Title</label>
        <input id="cst" value={cs.title} onChange={(e) => setCs({ ...cs, title: e.target.value })} />
        <label htmlFor="csx">What you built, for whom, with which tools, and the result</label>
        <textarea id="csx" rows={5} value={cs.text} onChange={(e) => setCs({ ...cs, text: e.target.value })} />
        <button onClick={() => api.addCaseStudy({ ...cs, skills: [] }).then(() => (setCs({ title: "", text: "" }), portfolio.reload()))}>
          Add and re-index
        </button>
        <h3>Upload CV (Markdown or text)</h3>
        <input type="file" aria-label="Upload CV" accept=".md,.txt,.pdf" onChange={(e) => e.target.files?.[0] && api.uploadCv(e.target.files[0]).then(portfolio.reload)} />
      </section>

      <section className="card" aria-label="Memory">
        <h2>What GigBid has learned</h2>
        {memory.error != null && <ErrorBox error={memory.error} />}
        <h3>Style rules (from your edits)</h3>
        {memory.data?.style.length === 0 && <p className="mute">Nothing yet: a rule is learned after you make the same edit twice.</p>}
        <ul>
          {memory.data?.style.map((m) => (
            <li key={m.key}>
              {m.rule} <span className="mute">(seen {m.support}×)</span>{" "}
              <button onClick={() => api.forget("style", m.key).then(memory.reload)}>Delete</button>
            </li>
          ))}
        </ul>
        <h3>Outcomes by category</h3>
        {memory.data?.outcome.length === 0 && <p className="mute">Nothing yet: needs at least 3 outcomes in a category.</p>}
        <ul>
          {memory.data?.outcome.map((m) => (
            <li key={m.key}>
              {m.key}: reply {Math.round(m.reply_rate * 100)}%, hire {Math.round(m.hire_rate * 100)}% (n={m.n}){" "}
              <button onClick={() => api.forget("outcome", m.key).then(memory.reload)}>Delete</button>
            </li>
          ))}
        </ul>
      </section>
    </>
  );
}
