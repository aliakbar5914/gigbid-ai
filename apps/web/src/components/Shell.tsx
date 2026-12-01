import { useEffect, useState } from "react";
import { NavLink, useNavigate } from "react-router-dom";
import { api, Health, User } from "../lib/api/client";

/** Polls /api/health; "unavailable" shows the degraded-mode banner. */
function useHealth() {
  const [health, setHealth] = useState<Health | null>(null);
  const [down, setDown] = useState(false);
  useEffect(() => {
    let live = true;
    const check = () =>
      api
        .health()
        .then((h) => live && (setHealth(h), setDown(h.marketplace !== "ok")))
        .catch(() => live && setDown(true));
    check();
    const t = setInterval(check, 15000);
    return () => {
      live = false;
      clearInterval(t);
    };
  }, []);
  return { health, down };
}

export function Shell({ user, children }: { user: User; children: React.ReactNode }) {
  const { health, down } = useHealth();
  const nav = useNavigate();
  const links = ["inbox", "pipeline", "messages", "analytics", "settings"];
  return (
    <>
      {down && (
        <div className="banner" role="alert" data-testid="degraded-banner">
          Marketplace unavailable. New jobs are queued and will be analysed automatically when it
          recovers{health?.queued_jobs ? ` (${health.queued_jobs} queued)` : ""}. Nothing is sent meanwhile.
        </div>
      )}
      <nav className="top" aria-label="Main">
        <b>GigBid</b>
        {links.map((l) => (
          <NavLink key={l} to={`/${l}`} className={({ isActive }) => (isActive ? "active" : "")}>
            {l[0].toUpperCase() + l.slice(1)}
          </NavLink>
        ))}
        <span style={{ flex: 1 }} />
        <span className="mute" title="persona">
          {user.persona} · {health?.profile ?? ""}/{health?.llm_backend ?? ""}
        </span>
        <button onClick={() => api.logout().then(() => nav("/login"))}>Sign out</button>
      </nav>
      <main>{children}</main>
    </>
  );
}
