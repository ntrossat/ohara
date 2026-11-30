import { useEffect, useState } from "react";
import { Navigate, Route, Routes } from "react-router";
import { get, type Status } from "./api";
import Consent from "./Consent";
import Docs from "./Docs";
import Gate, { Unreachable } from "./Gate";
import Setup, { Connected } from "./Setup";

export default function App() {
  const [status, setStatus] = useState<Status | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    get<Status>("/api/status").then(setStatus, () => setFailed(true));
  }, []);

  if (failed) return <Unreachable />;
  if (!status) return null;

  return (
    <Routes>
      <Route path="/setup" element={status.configured ? (location.search === "?connected" ? <Connected /> : <Navigate to="/" replace />) : <Setup url={status.url} installUrl={status.install_url} installed={status.installed} locked={status.locked} />} />
      <Route path="/oauth/consent" element={status.configured ? <Consent repo={status.repo} /> : <Navigate to="/setup" replace />} />
      <Route
        path="*"
        element={
          !status.configured ? (
            <Navigate to="/setup" replace />
          ) : status.allowed ? (
            <Docs status={status} />
          ) : (
            <Gate
              status={`${status.repo} is private`}
              title={status.user ? "You don't have access" : "Sign in to read the docs"}
              body={
                status.user
                  ? `Signed in as ${status.user.login}, who can't read ${status.repo} on GitHub: ask a repository admin for access, then reload.`
                  : "Use a GitHub account that can read the repository, since your access here follows your access on GitHub."
              }
              action={status.user ? "signOut" : "signIn"}
            />
          )
        }
      />
    </Routes>
  );
}
