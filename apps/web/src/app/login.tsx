import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, ApiError, User } from "../lib/api/client";
import { useLoad } from "../components/ui";

/** Sign-in and onboarding: account, persona or own profile, marketplace, rates and budget. */
export function Login({ onUser }: { onUser: (u: User) => void }) {
  const nav = useNavigate();
  const personas = useLoad(() => api.personas());
  const [mode, setMode] = useState<"login" | "signup">("login");
  const [step, setStep] = useState(1);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [persona, setPersona] = useState("fullstack_dev");
  const [own, setOwn] = useState(false);
  const [floor, setFloor] = useState(40);
  const [budget, setBudget] = useState(60);
  const [market, setMarket] = useState<"gigsim" | "upwork_live">("gigsim");
  const [err, setErr] = useState("");

  const submit = async () => {
    setErr("");
    try {
      if (mode === "login") {
        onUser(await api.login({ email, password }));
        nav("/inbox");
      } else setStep(2);
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : String(e));
    }
  };

  const finish = async () => {
    try {
      await api.signup({ email, password, persona, own_profile: own });
      const u = await api.saveSettings({ hourly_rate_floor: floor, weekly_connects_budget: budget, marketplace: market });
      onUser(u);
      nav(own ? "/settings" : "/inbox");
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : String(e));
      setStep(1);
    }
  };

  return (
    <main>
      <h1>{mode === "login" ? "Sign in" : "Create your GigBid account"}</h1>
      {step === 1 && (
        <form className="card" onSubmit={(e) => (e.preventDefault(), submit())}>
          <label htmlFor="em">Email</label>
          <input id="em" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
          <label htmlFor="pw">Password</label>
          <input id="pw" type="password" required minLength={8} value={password} onChange={(e) => setPassword(e.target.value)} />
          <button className="pri" type="submit">
            {mode === "login" ? "Sign in" : "Next"}
          </button>{" "}
          <button type="button" onClick={() => setMode(mode === "login" ? "signup" : "login")}>
            {mode === "login" ? "Create account" : "I have an account"}
          </button>
          {err && <p role="alert" className="err">{err}</p>}
        </form>
      )}
      {step === 2 && (
        <div className="card">
          <h2>Profile</h2>
          <label htmlFor="persona">Persona (synthetic demo portfolio)</label>
          <select id="persona" value={persona} onChange={(e) => setPersona(e.target.value)}>
            {(personas.data ?? []).map((p) => (
              <option key={p.id} value={p.id}>
                {p.name} — {p.title}
              </option>
            ))}
          </select>
          <label>
            <input type="checkbox" checked={own} onChange={(e) => setOwn(e.target.checked)} /> Use my own profile instead (upload
            your CV and case studies in Settings)
          </label>
          <button className="pri" onClick={() => setStep(3)}>
            Next
          </button>
        </div>
      )}
      {step === 3 && (
        <div className="card">
          <h2>Marketplace, rates and budget</h2>
          <label htmlFor="mk">Marketplace</label>
          <select id="mk" value={market} onChange={(e) => setMarket(e.target.value as "gigsim" | "upwork_live")}>
            <option value="gigsim">GigSim (simulator)</option>
            <option value="upwork_live">Upwork (connect with OAuth in Settings)</option>
          </select>
          <label htmlFor="fl">Hourly rate floor (USD)</label>
          <input id="fl" type="number" min={1} value={floor} onChange={(e) => setFloor(+e.target.value)} />
          <label htmlFor="bd">Weekly Connects budget</label>
          <input id="bd" type="number" min={0} value={budget} onChange={(e) => setBudget(+e.target.value)} />
          <button className="pri" onClick={finish}>
            Finish
          </button>
        </div>
      )}
    </main>
  );
}
