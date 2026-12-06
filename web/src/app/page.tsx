"use client";

import { useCallback, useEffect, useState } from "react";

type ServiceState = "checking" | "online" | "degraded" | "offline";

type HealthPayload = {
  status: "ok";
  service: string;
  version: string;
  trace_id: string;
};

type ReadinessPayload = {
  status: "ready" | "degraded";
  database: boolean;
  trace_id: string;
};

const apiBase = (process.env.NEXT_PUBLIC_PROPAGENT_API_URL || "http://localhost:8000").replace(
  /\/$/,
  "",
);

function Icon({ name }: { name: "home" | "search" | "saved" | "chart" | "settings" | "api" | "database" }) {
  const common = {
    fill: "none",
    stroke: "currentColor",
    strokeLinecap: "round" as const,
    strokeLinejoin: "round" as const,
    strokeWidth: 1.7,
    viewBox: "0 0 24 24",
    "aria-hidden": true as const,
  };
  const paths: Record<typeof name, React.ReactNode> = {
    home: <><path d="m3 10 9-7 9 7" /><path d="M5 9v12h14V9M9 21v-7h6v7" /></>,
    search: <><circle cx="10.8" cy="10.8" r="6.8" /><path d="m16 16 5 5" /></>,
    saved: <><path d="M6 3.8h12v17l-6-3.7-6 3.7z" /></>,
    chart: <><path d="M4 19V5M4 19h17" /><path d="m7 15 4-4 3 2 6-7" /></>,
    settings: <><path d="M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8Z" /><path d="m19.4 15 .1.1 1.1 1.9-2 3.4-2.2-.1-.2.1-1.1 1.1h-4l-1.1-1.1-.2-.1-2.2.1-2-3.4 1.1-1.9.1-.2v-2.1l-.1-.2-1.1-1.9 2-3.4 2.2.1.2-.1 1.1-1.1h4l1.1 1.1.2.1 2.2-.1 2 3.4-1.1 1.9-.1.2z" transform="translate(0 -2) scale(.92) translate(1 1)" /></>,
    api: <><path d="M4 5.5h16v13H4z" /><path d="m8 10 2 2-2 2m4 0h4" /></>,
    database: <><ellipse cx="12" cy="5" rx="8" ry="3" /><path d="M4 5v14c0 1.7 3.6 3 8 3s8-1.3 8-3V5M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3" /></>,
  };
  return <svg {...common}>{paths[name]}</svg>;
}

function Led({ state }: { state: ServiceState }) {
  return <span className={`status-led ${state === "online" ? "good" : state === "offline" ? "bad" : "wait"}`} />;
}

export default function Home() {
  const [apiState, setApiState] = useState<ServiceState>("checking");
  const [databaseState, setDatabaseState] = useState<ServiceState>("checking");
  const [apiInfo, setApiInfo] = useState<HealthPayload | null>(null);

  const refreshStatus = useCallback(async (signal: AbortSignal) => {
    try {
      const [healthResponse, readinessResponse] = await Promise.all([
        fetch(`${apiBase}/health`, { signal, cache: "no-store" }),
        fetch(`${apiBase}/ready`, { signal, cache: "no-store" }),
      ]);
      if (!healthResponse.ok) throw new Error("API health check failed");
      const health = (await healthResponse.json()) as HealthPayload;
      const readiness = (await readinessResponse.json()) as ReadinessPayload;
      setApiInfo(health);
      setApiState(health.status === "ok" ? "online" : "offline");
      setDatabaseState(readiness.database ? "online" : "degraded");
    } catch {
      if (signal.aborted) return;
      setApiInfo(null);
      setApiState("offline");
      setDatabaseState("offline");
    }
  }, []);

  useEffect(() => {
    let activeController: AbortController | null = null;
    const checkServices = () => {
      activeController?.abort();
      activeController = new AbortController();
      void refreshStatus(activeController.signal);
      window.setTimeout(() => activeController?.abort(), 8000);
    };
    checkServices();
    const timer = window.setInterval(checkServices, 30_000);
    return () => {
      activeController?.abort();
      window.clearInterval(timer);
    };
  }, [refreshStatus]);

  const navItems = [
    ["home", "Overview", true],
    ["search", "Explore", false],
    ["saved", "Saved", false],
    ["chart", "Research", false],
    ["settings", "Settings", false],
  ] as const;

  return (
    <div className="shell">
      <aside className="sidebar" aria-label="Main navigation">
        <div className="brand">
          <span className="brand-mark"><Icon name="home" /></span>
          <span>PropAgent AI<small>Property intelligence</small></span>
        </div>
        <div>
          <div className="nav-label">Workspace</div>
          <nav className="nav-list">
            {navItems.map(([icon, label, active]) => (
              <a
                aria-current={active ? "page" : undefined}
                aria-disabled={!active}
                className={`nav-item${active ? " active" : ""}`}
                href={active ? "#overview" : "#preview"}
                key={label}
                onClick={active ? undefined : (event) => event.preventDefault()}
                title={active ? label : `${label} will be available in a later phase`}
              >
                <Icon name={icon} />{label}
              </a>
            ))}
          </nav>
        </div>
        <div className="sidebar-note">
          <strong>Foundation preview</strong>
          This preview shows service health only. Property and market metrics are not loaded.
        </div>
      </aside>

      <div className="workspace" id="overview">
        <header className="topbar">
          <div className="mobile-brand">
            <span className="brand-mark"><Icon name="home" /></span>
            PropAgent AI
          </div>
          <div className="crumb">Workspace <span aria-hidden="true">/</span> Overview</div>
          <div className="city-chip"><span className="city-dot" /> Lahore</div>
        </header>

        <main className="main">
          <section className="hero" aria-labelledby="page-title">
            <div>
              <div className="eyebrow">Better Investment Decisions</div>
              <h1 id="page-title">Your property workspace</h1>
              <p>Research tools are being prepared. This preview reports the live API and database connection without inventing property data.</p>
            </div>
            <a className="api-link" href={`${apiBase}/docs`} rel="noreferrer" target="_blank">
              <Icon name="api" /> API documentation
            </a>
          </section>

          <div className="preview-banner" role="note">
            <span className="preview-icon" aria-hidden="true">i</span>
            <div><strong>Illustrative — not real market data</strong>Property search, valuations, and investment metrics are not available in this foundation preview.</div>
          </div>

          <section aria-labelledby="status-title">
            <div className="section-head">
              <div><h2 id="status-title">System status</h2><p>Live checks refresh every 30 seconds.</p></div>
              <span className="eyebrow">Phase 0</span>
            </div>
            <div className="status-grid" aria-live="polite">
              <article className="status-card">
                <div className="status-icon"><Icon name="api" /></div>
                <div>
                  <h3>API service</h3>
                  <p>{apiInfo ? `${apiInfo.service} · ${apiInfo.version}` : "Waiting for the API health endpoint."}</p>
                  <div className="status-line"><Led state={apiState} />{apiState}</div>
                </div>
              </article>
              <article className="status-card">
                <div className="status-icon"><Icon name="database" /></div>
                <div>
                  <h3>Database connection</h3>
                  <p>Readiness check runs a lightweight database query.</p>
                  <div className="status-line"><Led state={databaseState} />{databaseState}</div>
                </div>
              </article>
            </div>
          </section>

          <section className="foundation-card" id="preview" aria-labelledby="foundation-title">
            <div>
              <div className="eyebrow">Build status</div>
              <h2 id="foundation-title">The foundation is taking shape</h2>
              <p>Database migrations are additive, and the API contracts are typed. Search, sales workflows, and AI insights will appear here after their phase gates pass.</p>
            </div>
            <div className="foundation-meta">
              <div className="meta-row"><span>Specification</span><strong>v2.4.3</strong></div>
              <div className="meta-row"><span>Market data</span><strong>Not loaded</strong></div>
              <div className="meta-row"><span>API trace</span><strong>{apiInfo?.trace_id ?? "Pending"}</strong></div>
            </div>
          </section>

          <footer className="footer">
            <span>PropAgent AI · Pakistan real-estate research</span>
            <span>Estimates are not guarantees. Asking prices are not valuations.</span>
          </footer>
        </main>
      </div>
    </div>
  );
}
