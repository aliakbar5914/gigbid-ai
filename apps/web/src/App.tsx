import { useEffect, useState } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { api, User } from "./lib/api/client";
import { Shell } from "./components/Shell";
import { Loading } from "./components/ui";
import { Login } from "./app/login";
import { Inbox } from "./app/inbox";
import { JobDetail } from "./app/job";
import { Studio } from "./app/studio";
import { RunViewer } from "./app/run";
import { Pipeline } from "./app/pipeline";
import { Messages } from "./app/messages";
import { AnalyticsPage } from "./app/analytics";
import { SettingsPage } from "./app/settings";

export default function App() {
  const [user, setUser] = useState<User | null>(null);
  const [checked, setChecked] = useState(false);
  useEffect(() => {
    api.me().then(setUser).catch(() => setUser(null)).finally(() => setChecked(true));
  }, []);
  if (!checked) return <Loading />;

  const guard = (el: JSX.Element) => (user ? <Shell user={user}>{el}</Shell> : <Navigate to="/login" replace />);
  return (
    <Routes>
      <Route path="/login" element={<Login onUser={setUser} />} />
      <Route path="/inbox" element={guard(<Inbox />)} />
      <Route path="/jobs/:id" element={guard(<JobDetail />)} />
      <Route path="/studio/:id" element={guard(<Studio />)} />
      <Route path="/runs/:id" element={guard(<RunViewer />)} />
      <Route path="/pipeline" element={guard(<Pipeline />)} />
      <Route path="/messages" element={guard(<Messages />)} />
      <Route path="/analytics" element={guard(<AnalyticsPage />)} />
      <Route path="/settings" element={guard(<SettingsPage user={user!} onUser={setUser} />)} />
      <Route path="*" element={<Navigate to={user ? "/inbox" : "/login"} replace />} />
    </Routes>
  );
}
