import { BrowserRouter, Navigate, Outlet, Route, Routes } from "react-router-dom";

import { Shell } from "./components/Shell";
import { SessionProvider, useSession } from "./lib/session";
import { ConnectionDetail } from "./pages/network/ConnectionDetail";
import { FollowUps } from "./pages/network/FollowUps";
import { ImportCsv } from "./pages/network/ImportCsv";
import { Network } from "./pages/network/Network";
import { Dashboard } from "./pages/Dashboard";
import { JobDetail } from "./pages/jobs/JobDetail";
import { Jobs } from "./pages/jobs/Jobs";
import { Landing } from "./pages/Landing";
import { Login } from "./pages/Login";
import { NotFound } from "./pages/NotFound";
import { Outreach } from "./pages/outreach/Outreach";
import { Privacy } from "./pages/Privacy";
import { Profile } from "./pages/Profile";
import { Settings } from "./pages/Settings";

function Protected({ children }: { children: React.ReactNode }) {
  const { status } = useSession();

  if (status === "loading") {
    return (
      <p role="status" className="text-slate-500 dark:text-slate-400">
        Checking your session…
      </p>
    );
  }
  if (status === "anonymous") {
    return <Navigate to="/login" replace />;
  }
  return <>{children}</>;
}

export function App() {
  return (
    <BrowserRouter>
      <SessionProvider>
        <Routes>
          <Route element={<Shell />}>
            <Route index element={<Landing />} />
            <Route path="login" element={<Login />} />
            <Route path="privacy" element={<Privacy />} />
            <Route
              path="app"
              element={
                <Protected>
                  <Outlet />
                </Protected>
              }
            >
              <Route index element={<Dashboard />} />
              <Route path="network" element={<Network />} />
              <Route path="network/:connectionId" element={<ConnectionDetail />} />
              <Route path="follow-ups" element={<FollowUps />} />
              <Route path="import" element={<ImportCsv />} />
              <Route path="jobs" element={<Jobs />} />
              <Route path="jobs/:jobId" element={<JobDetail />} />
              <Route path="outreach" element={<Outreach />} />
              <Route path="profile" element={<Profile />} />
              <Route path="settings" element={<Settings />} />
            </Route>
            <Route path="*" element={<NotFound />} />
          </Route>
        </Routes>
      </SessionProvider>
    </BrowserRouter>
  );
}
