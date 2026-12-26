"use client";

import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import { ApiError, request } from "@/lib/api";

function post(path: string, body: object) {
  return request<void>("/api/beta/" + path, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  });
}

function Feedback() {
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  async function send(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    setBusy(true);
    try {
      await post("feedback", {
        usability: Number(data.get("usability")), accuracy: Number(data.get("accuracy")),
        bugs: data.get("bugs"), wishes: data.get("wishes"),
      });
      form.reset();
      setMessage("Thank you. Your feedback was saved.");
    } catch (e) {
      setMessage(e instanceof Error ? e.message : "Feedback could not be saved.");
    } finally {
      setBusy(false);
    }
  }
  return <details className="card beta-feedback">
    <summary>Share feedback</summary>
    <form onSubmit={send} className="beta-form">
      <p>Feedback is kept for seven days without your invite ID. Leave out names, codes and transcript text.</p>
      {["usability", "accuracy"].map(key => <label key={key}>
        {key === "usability" ? "Ease of use" : "Caption accuracy"}
        <select name={key} required defaultValue="">
          <option value="" disabled>Rate from 1 (poor) to 5 (excellent)</option>
          {[1,2,3,4,5].map(n => <option key={n}>{n}</option>)}
        </select>
      </label>)}
      <label>Bugs encountered<textarea name="bugs" maxLength={500} /></label>
      <label>Feature requests<textarea name="wishes" maxLength={500} /></label>
      <button className="primary" disabled={busy}>Send feedback</button>
      <span role="status">{message}</span>
    </form>
  </details>;
}

export default function BetaGate({ children }: { children: ReactNode }) {
  const [limit, setLimit] = useState<number | null>(null);
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let live = true;
    const ended = () => {
      if (!live) return;
      setLimit(null);
      setError("Please sign in to continue.");
    };
    const check = async () => {
      try {
        const data = await request<{daily_jobs: number}>("/api/beta/session");
        if (live) setLimit(data.daily_jobs);
      } catch (e) {
        if (live && !(e instanceof ApiError && e.status === 401)) setError("Session check failed. Please retry.");
      } finally {
        if (live) setBusy(false);
      }
    };
    if (limit === null) void check();
    else window.addEventListener("session-ended", ended);
    return () => {
      live = false;
      window.removeEventListener("session-ended", ended);
    };
  }, [limit]);

  async function login(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const code = String(new FormData(form).get("code")).trim();
    form.reset();
    setBusy(true);
    setError("");
    try {
      await post("login", { code });
      const data = await request<{daily_jobs: number}>("/api/beta/session");
      setLimit(data.daily_jobs);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Sign-in failed.");
    } finally {
      setBusy(false);
    }
  }

  async function logout() {
    try {
      await post("logout", {});
      window.location.replace("/");
    } catch {
      setError("Sign-out could not be confirmed. Retry or clear site data.");
    }
  }

  if (!limit) return <main className="container beta-entry">
    <p className="beta-label">CaptionForge · Private beta</p>
    <h1>Turn speech into subtitles</h1>
    <p>Upload a recording, review the timing and wording, then export SRT or WebVTT.</p>
    <form className="card beta-form" onSubmit={login}>
      <label>Invite code<input name="code" type="password" autoComplete="off" maxLength={128} required /></label>
      <button className="primary" disabled={busy}>{busy ? "Checking access…" : "Enter beta"}</button>
      {error && <span className="error" role="alert">{error}</span>}
    </form>
    <h2>Before you upload</h2>
    <p>This hosted beta sends your file to our server for transcription. Only upload non-sensitive media you have permission to share.</p>
    <p>We remove the recording and extracted audio after processing. We delete captions, transcripts and filenames within 24 hours, or sooner if you delete the job or the service restarts.</p>
    <p className="muted">We count accepted jobs and daily usage per invitation. There are no third-party analytics. Keep your invitation private.</p>
  </main>;

  return <>
    <aside className="container beta-bar">
      <div className="row"><strong>Hosted beta</strong>
        <span>{limit} jobs per UTC day · Results kept up to 24 hours</span>
        <button className="secondary" onClick={logout}>Sign out</button>
      </div>
      {error && <p role="alert">{error}</p>}
      <Feedback />
    </aside>
    {children}
  </>;
}
