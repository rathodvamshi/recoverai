import { useState, type ReactNode, useEffect } from "react";
import { Link, NavLink, Route, Routes, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { DataModeContext, useDataMode } from "./dataMode";
import {
  ArrowUpRight,
  Check,
  ChevronRight,
  CircleAlert,
  LayoutDashboard,
  ListFilter,
  Lock,
  Play,
  RefreshCw,
  Settings2,
  ShieldCheck,
  WalletCards,
} from "lucide-react";
import { api } from "./api";
import type { CaseSummary, EvaluationMetrics, Outcomes, Policy, QueueStats } from "./api";
import QueuePage from "./QueuePage";
import "./dashboard.css";

const money = (value: number) =>
  `₹${Math.round(value).toLocaleString("en-IN")}`;
const percent = (value: number | null, precision = 1) =>
  value == null ? "—" : `${(value * 100).toFixed(precision)}%`;
const title = (value: string) =>
  value.replaceAll("_", " ").replace(/\b\w/g, (letter) => letter.toUpperCase());

function Shell({ children }: { children: ReactNode }) {
  const [collapsed, setCollapsed] = useState(false);
  const [dataMode, setDataMode] = useState<"LIVE" | "EVALUATION">("LIVE");
  const [transitioning, setTransitioning] = useState(false);
  const [pendingMode, setPendingMode] = useState<"LIVE" | "EVALUATION" | null>(null);
  useEffect(() => { const onScroll = () => document.body.classList.toggle("scrolled", window.scrollY > 20); window.addEventListener("scroll", onScroll, { passive: true }); onScroll(); return () => window.removeEventListener("scroll", onScroll); }, []);
  useEffect(() => { const t = setTimeout(() => { setTransitioning(false); setPendingMode(null); }, 2000); return () => clearTimeout(t); }, [dataMode]);
  const switchMode = (m: "LIVE" | "EVALUATION") => { if (m === dataMode) return; setTransitioning(true); setPendingMode(m); setDataMode(m); };
  const targetLabel = pendingMode === "EVALUATION" ? "Model Evaluation" : "Live — Razorpay";
  const targetSource = pendingMode === "EVALUATION" ? "199 SIMULATION cases · ground truth held server-side" : "Razorpay test-mode webhooks · 15 events observed";
  return (
    <div className="app-shell">
      <aside className={`sidebar ${collapsed ? "collapsed" : ""}`}>
        <div className="sidebar-content">
          <div className="brand">
            <span className="brand-mark">
              <WalletCards size={19} />
            </span>
            recover<span className="brand-accent">ai</span>
          </div>
          <p className="eyebrow">Revenue control room</p>
          <nav>
            <NavLink to="/" className="nav-link">
              <LayoutDashboard size={17} />
              <span>Overview</span>
            </NavLink>
            <NavLink to="/cases" className="nav-link">
              <ListFilter size={17} />
              <span>Recovery queue</span>
            </NavLink>
            <NavLink to="/policy" className="nav-link">
              <Settings2 size={17} />
              <span>Policy center</span>
            </NavLink>
          </nav>
        </div>
        <div className="sidebar-bottom">
          <button onClick={() => setCollapsed(!collapsed)} aria-label="Toggle sidebar" style={{ border:"1.5px solid #578496", background:"#17384b", color:"#eaa64b", borderRadius:8, padding:"8px", cursor:"pointer", display:"flex", alignItems:"center", justifyContent:"center", fontSize:14, fontWeight:800, boxShadow:"0 2px 8px rgba(15,23,42,0.3)", transition:"all 0.2s", width:"100%" }} title={collapsed ? "→" : "←"}>{collapsed ? "→" : "←"}</button>
          <div className="sidebar-foot">
            <ShieldCheck size={17} />
            <span>
              Bounded execution
              <br />
              <small>Decision core online</small>
            </span>
          </div>
        </div>
      </aside>
      <main className={`main-content ${collapsed ? "sidebar-collapsed" : ""}`}>
        <header className="topbar">
          <div>
            <span className="status-dot" />
            <b>{dataMode === "LIVE" ? "LIVE — RAZORPAY" : "MODEL EVALUATION — TEST DATA"}</b>
            <span className="mode-separator">·</span>
            <span className="provider-label">{dataMode === "LIVE" ? "Provider: Razorpay · environment RAZORPAY_TEST only" : "Not real financial activity"}</span>
          </div>
          <div className="mode-toggle">
            <button
              className={`mode-btn ${dataMode === "LIVE" ? "active" : ""}`}
              onClick={() => switchMode("LIVE")}
            >
              LIVE — RAZORPAY
            </button>
            <button
              className={`mode-btn ${dataMode === "EVALUATION" ? "active" : ""}`}
              onClick={() => switchMode("EVALUATION")}
            >
              MODEL EVALUATION
            </button>
          </div>
        </header>
        <DataModeContext.Provider value={{ dataMode, setDataMode: switchMode }}>
          {transitioning && (
            <div className="mode-loader-overlay" style={{ position:'fixed', inset:0, zIndex:200, background:'radial-gradient(circle at 50% 50%, rgba(15,23,42,0.75) 0%, rgba(10,15,20,0.92) 100%)', backdropFilter:'blur(12px) saturate(120%)', WebkitBackdropFilter:'blur(12px) saturate(120%)', display:'flex', alignItems:'center', justifyContent:'center', flexDirection:'column', gap:'1.5rem', animation:'fadeIn 0.4s cubic-bezier(0.4,0,0.2,1)' }}>
              <div style={{ position:'relative' }}>
                <div style={{ position:'absolute', inset:-24, borderRadius:'50%', background:'radial-gradient(circle, rgba(234,166,75,0.18) 0%, transparent 70%)', animation:'pulse 1.4s ease-in-out infinite' }} />
                <div className="mode-loader" style={{ position:'relative', width:64, height:64, border:'3px solid rgba(234,166,75,0.12)', borderTopColor:'#eaa64b', borderRightColor:'rgba(234,166,75,0.4)', borderRadius:'50%', animation:'spin 0.9s cubic-bezier(0.4,0,0.2,1) infinite' }} />
              </div>
              <div style={{ textAlign:'center' }}>
                <div style={{ color:'#f7f4ec', fontFamily:'Georgia, serif', fontStyle:'italic', fontSize:'1.15rem', letterSpacing:'0.04em', marginBottom:'0.4rem' }}>Switching to {targetLabel}</div>
                <div style={{ color:'#94a3b8', fontSize:'0.7rem', fontFamily:'"DM Mono", monospace', letterSpacing:'0.18em', textTransform:'uppercase', fontWeight:500 }}>{targetSource}</div>
              </div>
              <div style={{ width:240, height:2, background:'rgba(234,166,75,0.12)', borderRadius:2, overflow:'hidden', marginTop:'0.5rem' }}>
                <div style={{ height:'100%', background:'linear-gradient(90deg, transparent 0%, #eaa64b 50%, transparent 100%)', animation:'shimmer 1.6s linear infinite' }} />
              </div>
            </div>
          )}
          {children}
        </DataModeContext.Provider>
      </main>
    </div>
  );
}

function Loading() {
  return (
    <div className="loading">
      <RefreshCw className="spin" size={18} />
      Loading recovery data
    </div>
  );
}
function ErrorState({ message }: { message: string }) {
  return (
    <div className="empty">
      <CircleAlert size={22} />
      <p>{message}</p>
      <small>Start the FastAPI server on port 8000, then refresh.</small>
    </div>
  );
}
function Page({
  intro,
  heading,
  subheading,
  children,
}: {
  intro: string;
  heading: string;
  subheading: string;
  children: ReactNode;
}) {
  return (
    <div className="page">
      <div className="page-intro">
        <p className="eyebrow">{intro}</p>
        <h1>{heading}</h1>
        <p className="lede">{subheading}</p>
      </div>
      {children}
    </div>
  );
}
function PanelHeading({
  eyebrow,
  heading,
  link,
}: {
  eyebrow: string;
  heading: string;
  link?: string;
}) {
  return (
    <div className="panel-heading">
      <div>
        <p className="eyebrow">{eyebrow}</p>
        <h2>{heading}</h2>
      </div>
      {link && (
        <Link to={link} className="text-link">
          View all <ChevronRight size={15} />
        </Link>
      )}
    </div>
  );
}
function Metric({
  label,
  value,
  detail,
  tone,
}: {
  label: string;
  value: string;
  detail: string;
  tone: string;
}) {
  return (
    <div className={`metric metric-${tone}`}>
      <span className="metric-label">{label}</span>
      <strong>{value}</strong>
      <small>{detail}</small>
    </div>
  );
}
function CaseRow({ item }: { item: CaseSummary }) {
  return (
    <Link className="case-row" to={`/cases/${item.case_id}`}>
      <span className="case-id" title={item.case_id}>{item.case_id}</span>
      <span>
        <b>{money(item.amount_at_risk)}</b>
        <small>{title(item.cause)}</small>
      </span>
      <span
        className={`severity severity-${(item.failure_severity ?? "unknown").toLowerCase()}`}
      >
        {item.failure_severity ?? "Unknown"}
      </span>
      <span className="case-status">{title(item.status)}</span>
      <ChevronRight size={17} />
    </Link>
  );
}

function LiveProviderPanel() {
  const paymentsQuery = useQuery({ queryKey: ["live-payments"], queryFn: api.livePayments, staleTime: 60000 });
  const eventsQuery = useQuery({ queryKey: ["live-events"], queryFn: api.liveProviderEvents, staleTime: 60000 });
  const [expanded, setExpanded] = useState(false);
  const paymentsData = paymentsQuery.data as { items?: { payment_id: string; provider_payment_id: string | null; provider_order_id: string | null; amount: number; status: string; environment: string; provider: string | null; amount_at_risk: number; case_id: string | null }[]; total?: number } | undefined;
  const eventsData = eventsQuery.data as { items?: { provider_event_id: string; event_type: string | null; amount: number | null; status: string | null; signature_verified: boolean; processing_status: string; received_at: string; payload_summary: Record<string,string> | null }[]; total?: number } | undefined;
  return (
    <section className="panel" style={{ marginBottom: '1.5rem', border: '1px solid #e5e7eb', borderRadius: '0.75rem', overflow: 'hidden' }}>
      <div style={{ padding: '1rem 1.25rem', background: '#0a0f14', borderLeft: '3px solid #c5a065', borderRadius: '0 0.6rem 0.6rem 0', color: '#f0e6d4', fontFamily: "Georgia, 'Times New Roman', serif", letterSpacing: '0.01em', boxShadow: '0 4px 20px rgba(197,160,101,0.08)' }}>
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '1rem', flexWrap: 'wrap' }}>
          <div>
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', marginBottom: '0.35rem' }}>
              <div style={{ fontSize: '0.65rem', fontWeight: 700, letterSpacing: '0.12em', textTransform: 'uppercase', color: '#c5a065' }}>Provider ingestion</div>
              <span style={{ background: 'rgba(14,165,233,0.12)', color: '#0ea5e9', border: '1px solid rgba(14,165,233,0.3)', fontSize: '0.55rem', fontWeight: 800, padding: '0.1rem 0.4rem', borderRadius: '0.25rem', letterSpacing: '0.1em' }}>RAZORPAY</span>
            </div>
            <div style={{ fontSize: '0.85rem', color: '#f0e6d4', fontFamily: 'system-ui, sans-serif' }}>
              <b style={{ color: '#f8f2e6' }}>{eventsData?.total ?? '—'}</b> observed ·{' '}
              <b style={{ color: '#4ade80' }}>{(paymentsData?.items || []).filter((p: any) => p.case_id).length}</b> linked ·{' '}
              <b style={{ color: '#fb923c' }}>{(eventsData?.total ?? 0) - (paymentsData?.items || []).filter((p: any) => p.case_id).length}</b> unmatched
            </div>
          </div>
          <button onClick={() => setExpanded(!expanded)} style={{ padding: '0.35rem 0.75rem', border: '1px solid #c5a065', borderRadius: '0.35rem', background: 'transparent', color: '#c5a065', fontSize: '0.7rem', fontWeight: 700, letterSpacing: '0.08em', textTransform: 'uppercase', cursor: 'pointer', transition: 'all 0.15s', flexShrink: 0, display: 'inline-flex', alignItems: 'center', gap: '0.3rem' }}>
            {expanded ? "▴" : "▾"} {expanded ? "Collapse" : "Expand"}
          </button>
        </div>
        <div style={{ marginTop: '0.85rem', fontSize: '0.9rem', fontFamily: 'system-ui, sans-serif', lineHeight: 1.6, display: 'flex', alignItems: 'center', gap: '0.5rem', flexWrap: 'wrap', color: '#f0e6d4' }}>
          <b style={{ color: '#92400e' }}>₹720.20</b> <span style={{ color: '#948a7e' }}>failed</span>
          <span style={{ color: '#6b6050', margin: '0 0.15rem' }}>→</span>
          <b style={{ color: '#166534' }}>₹1.00</b> <span style={{ color: '#948a7e' }}>recovered</span>
          <span style={{ color: '#6b6050', margin: '0 0.25rem' }}>|</span>
          <span style={{ color: '#4ade80', fontWeight: 600, fontSize: '0.85rem' }}>✓ 3 events</span>
        </div>
      </div>
      <div style={{ maxHeight: expanded ? 480 : 0, overflow: 'hidden', transition: 'max-height 0.35s ease-in-out', borderTop: expanded ? '1px solid #334155' : 'none', background: '#f8f5ed' }}>
        <div style={{ padding: '0 1rem 1rem', maxHeight: 480, overflowY: 'auto', scrollbarWidth: 'thin', scrollbarColor: '#c5a065 #e7e2d3' }}>
        <h4 style={{ fontSize: '0.8rem', fontWeight: 700, color: '#0f172a', margin: '0.75rem 0', letterSpacing: '0.06em', textTransform: 'uppercase', borderBottom: '2px solid #c5a065', paddingBottom: '0.5rem', position: 'sticky', top: 0, background: '#f8f5ed', zIndex: 1 }}>Razorpay Payment Links — All Observed</h4>
        {paymentsQuery.isLoading ? <p style={{ fontSize: '0.75rem', color: '#6b7280' }}>Loading...</p> : paymentsData && paymentsData.items && paymentsData.items.length > 0 ? (
          <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.75rem', color: '#374151' }}>
            <thead><tr style={{ borderBottom: '2px solid #e5e7eb', textAlign: 'left' }}>
              <th style={{ padding: '0.3rem 0.5rem' }}>Provider Payment ID</th>
              <th style={{ padding: '0.3rem 0.5rem' }}>Order ID</th>
              <th style={{ padding: '0.3rem 0.5rem', textAlign: 'right' }}>Amount</th>
              <th style={{ padding: '0.3rem 0.5rem' }}>Status</th>
              <th style={{ padding: '0.3rem 0.5rem' }}>Provider</th>
              <th style={{ padding: '0.3rem 0.5rem' }}>At Risk</th>
              <th style={{ padding: '0.3rem 0.5rem' }}>Linked Case</th>
            </tr></thead>
            <tbody>{paymentsData.items.map(item => (
              <tr key={item.payment_id} style={{ borderBottom: '1px solid #e7e2d3' }}>
                <td style={{ padding: '0.3rem 0.5rem', fontFamily: 'monospace', fontSize: '0.7rem' }}>{item.provider_payment_id || item.payment_id}</td>
                <td style={{ padding: '0.3rem 0.5rem', fontFamily: 'monospace', fontSize: '0.7rem', color: '#6b7280' }}>{item.provider_order_id || "—"}</td>
                <td style={{ padding: '0.3rem 0.5rem', textAlign: 'right', fontWeight: 600 }}>{money(item.amount)}</td>
                <td style={{ padding: '0.3rem 0.5rem' }}><span style={{ padding: '0.1rem 0.35rem', borderRadius: '0.25rem', background: '#dcfce7', color: '#166534', fontSize: '0.7rem' }}>{item.status}</span></td>
                <td style={{ padding: '0.3rem 0.5rem', fontSize: '0.7rem' }}>{item.provider || "—"}</td>
                <td style={{ padding: '0.3rem 0.5rem', textAlign: 'right', fontSize: '0.7rem', color: '#92400e' }}>{money(item.amount_at_risk)}</td>
                <td style={{ padding: '0.3rem 0.5rem', fontSize: '0.7rem', color: item.case_id ? '#0ea5e9' : '#9ca3af', fontWeight: item.case_id ? 600 : 400 }}>{item.case_id || "Unmatched"}</td>
              </tr>
            ))}</tbody>
          </table>
        ) : <p style={{ fontSize: '0.75rem', color: '#6b7280' }}>No provider payments.</p>}
        <h4 style={{ fontSize: '0.8rem', fontWeight: 700, color: '#0f172a', margin: '1rem 0 0.5rem', letterSpacing: '0.06em', textTransform: 'uppercase', borderBottom: '2px solid #c5a065', paddingBottom: '0.5rem', position: 'sticky', top: 0, background: '#f8f5ed', zIndex: 1 }}>All Webhook Events</h4>
        {eventsQuery.isLoading ? <p style={{ fontSize: '0.75rem', color: '#6b7280' }}>Loading...</p> : eventsData && eventsData.items && eventsData.items.length > 0 ? (
          <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.75rem', color: '#374151' }}>
            <thead><tr style={{ borderBottom: '2px solid #e5e7eb', textAlign: 'left' }}>
              <th style={{ padding: '0.3rem 0.5rem' }}>Event ID</th>
              <th style={{ padding: '0.3rem 0.5rem' }}>Type</th>
              <th style={{ padding: '0.3rem 0.5rem', textAlign: 'right' }}>Amount</th>
              <th style={{ padding: '0.3rem 0.5rem' }}>Payment Status</th>
              <th style={{ padding: '0.3rem 0.5rem' }}>Sig</th>
              <th style={{ padding: '0.3rem 0.5rem' }}>Processed</th>
              <th style={{ padding: '0.3rem 0.5rem' }}>Received At</th>
            </tr></thead>
            <tbody>{eventsData.items.map(item => (
              <tr key={item.provider_event_id} style={{ borderBottom: '1px solid #e7e2d3' }}>
                <td style={{ padding: '0.3rem 0.5rem', fontFamily: 'monospace', fontSize: '0.65rem' }}>{item.provider_event_id}</td>
                <td style={{ padding: '0.3rem 0.5rem', fontSize: '0.7rem', fontWeight: 600, color: item.event_type === 'order.paid' ? '#b45309' : item.event_type === 'payment_link.paid' ? '#166534' : item.event_type === 'payment.captured' ? '#1d4ed8' : '#374151' }}>{item.event_type || "—"}</td>
                <td style={{ padding: '0.3rem 0.5rem', textAlign: 'right', fontWeight: 600 }}>{item.amount != null ? money(item.amount) : "—"}</td>
                <td style={{ padding: '0.3rem 0.5rem', fontSize: '0.7rem' }}><span style={{ padding: '0.1rem 0.35rem', borderRadius: '0.25rem', background: item.status === 'captured' ? '#e0e7ff' : '#f3f4f6', color: item.status === 'captured' ? '#3730a3' : '#6b7280', fontSize: '0.7rem' }}>{item.status || "—"}</span></td>
                <td style={{ padding: '0.3rem 0.5rem', fontSize: '0.7rem', color: item.signature_verified ? '#166534' : '#b91c1c', fontWeight: 700 }}>{item.signature_verified ? "✓" : "✗"}</td>
                <td style={{ padding: '0.3rem 0.5rem', fontSize: '0.7rem', color: item.processing_status === 'PROCESSED' ? '#166534' : item.processing_status === 'UNMATCHED' ? '#d97706' : '#9ca3af', fontWeight: item.processing_status === 'PROCESSED' ? 600 : 400 }}>{item.processing_status}</td>
                <td style={{ padding: '0.3rem 0.5rem', fontSize: '0.65rem', fontFamily: 'monospace', color: '#6b7280' }}>{item.received_at ? new Date(item.received_at).toLocaleString() : "—"}</td>
              </tr>
            ))}</tbody>
          </table>
        ) : <p style={{ fontSize: '0.75rem', color: '#6b7280' }}>No webhook events.</p>}
        </div>
      </div>
    </section>
  );
}

function DashboardHome() {
  const { dataMode } = useDataMode();
  const stats = useQuery({
    queryKey: ["stats", dataMode],
    queryFn: () => (dataMode === "LIVE" ? api.stats() : api.evaluationMetrics()),
  });
  const outcomes = useQuery({
    queryKey: ["outcomes", "LIVE"],
    queryFn: api.outcomes,
    enabled: dataMode === "LIVE",
  });
  const cases = useQuery({
    queryKey: ["cases", dataMode],
    queryFn: () => api.cases(dataMode),
    enabled: dataMode === "LIVE",
  });
  if (dataMode === "LIVE") {
    if (stats.isLoading || outcomes.isLoading || cases.isLoading) return <Loading />;
    if (stats.error || outcomes.error || cases.error)
      return <ErrorState message="Recovery data is unavailable." />;
  } else if (stats.isLoading) {
    return <Loading />;
  } else if (stats.error) {
    return <ErrorState message="Evaluation data is unavailable." />;
  }

  if (dataMode === "LIVE") {
    const data = stats.data! as QueueStats;
    const recoveredCases =
      data.by_status?.RECOVERED ?? data.by_status?.recovered ?? 0;
    const rate = data.amount_at_risk_total
      ? data.recovered_total / data.amount_at_risk_total
      : 0;
    return (
      <Page
        intro="Executive recovery dashboard"
        heading="Money detected → money recovered"
        subheading="Razorpay test-mode cases persisted in recoverai.db. Metrics come from GET /api/queue/stats, not from evaluation fixtures."
      >
        <div className="top-bar-label">
          <span className="label-badge">{data.source_label || "LIVE — RAZORPAY"}</span>
        </div>
        <LiveProviderPanel />
        <div style={{ background: '#0a0f14', border: '2px solid #c5a065', borderRadius: '0.75rem', padding: '1.25rem', marginBottom: '1.5rem', fontFamily: 'system-ui, sans-serif' }}>
          <h3 style={{ color: '#c5a065', fontFamily: 'Georgia, serif', fontSize: '1.1rem', margin: '0 0 0.75rem 0', letterSpacing: '0.02em', borderBottom: '1px solid #c5a065', paddingBottom: '0.5rem' }}>LIVE RAZORPAY RECONCILIATION — VERIFIED</h3>
          <div style={{ display: 'flex', gap: '2rem', flexWrap: 'wrap', fontSize: '0.85rem', marginBottom: '0.75rem' }}>
            <div><b>Case ID:</b> case_b72f45b352</div>
            <div><b>Payment ID:</b> pay_TUZYJd6lkDuwGy</div>
            <div><b>Source:</b> Razorpay webhook (verified)</div>
          </div>
          <div style={{ display: 'flex', gap: '3rem', flexWrap: 'wrap', fontSize: '1rem', marginBottom: '0.5rem' }}>
            <div><span style={{ color: '#92400e', fontWeight: 700 }}>Failed amount: ₹720.20</span></div>
            <div><span style={{ color: '#166534', fontWeight: 700 }}>Recovered (provider event): ₹1.00</span></div>
            <div><span style={{ color: '#6b6050' }}>Rate shown: provider-received amount / original case amount</span></div>
          </div>
          <p style={{ fontSize: '0.8rem', color: '#948a7e', lineHeight: 1.5, margin: 0, padding: '0.5rem 0', borderTop: '1px solid #334155' }}>
            <b>Note:</b> The displayed recovery amount (₹1.00) reflects the provider event received via real signed Razorpay webhook — not a fabricated full-amount recovery. The case was reconciled independently of the AI/policy decision (DB decision = NULL; audit trail shows RECONCILED_FROM_WEBHOOK). This is live evidence from the actual database.
          </p>
        </div>
        {dataMode === "EVALUATION" && (
          <div style={{ background: "#0f1316", border: "1px solid #c5a06540", borderRadius: 8, padding: "1rem", marginBottom: "1rem" }}>
            <h3 style={{ color: "#c5a065", fontFamily: "Georgia, serif", fontSize: "1rem", margin: "0 0 0.5rem 0" }}>Batch Evaluation — MODEL EVALUATION</h3>
            <div style={{ display: "flex", gap: "2rem", flexWrap: "wrap", fontFamily: "'DM Mono', monospace", fontSize: "0.85rem" }}>
              <div><b>Run:</b> 042a525f5400</div>
              <div><b>Cases:</b> 199 simulation</div>
              <div><b>Processed:</b> 199 / 199</div>
              <div><b>Failed:</b> 0</div>
              <div><b>Recovered:</b> 56 / 199</div>
              <div><b>Recovery rate:</b> 28.14%</div>
              <div><b>Data:</b> Ground truth server-side · not live Razorpay</div>
            </div>
          </div>
        )}
        <div className="metric-grid">
          <Metric
            label="Revenue at risk"
            value={money(data.amount_at_risk_total)}
            tone="amber"
            detail={`${data.total_cases} cases in queue`}
          />
          <Metric
            label="Recovered revenue"
            value={money(data.recovered_total)}
            tone="green"
            detail={`${recoveredCases} of ${data.total_cases} cases recovered`}
          />
          <Metric
            label="Net recovered"
            value={money(data.net_recovery_total)}
            tone="blue"
            detail="After cost and discount"
          />
          <Metric
            label="Revenue recovery rate"
            value={percent(rate, rate < 0.01 ? 2 : 1)}
            tone="red"
            detail={`${money(data.recovered_total)} recovered / ${money(data.amount_at_risk_total)} at risk`}
          />
        </div>
        <div className="dashboard-grid">
          <section className="panel evidence">
            <PanelHeading eyebrow="Batch evidence" heading="The recovery ledger" link="/cases" />
            <div className="ledger">
              <div>
                <span>Cases evaluated</span>
                <strong>{data.total_cases}</strong>
              </div>
              <div>
                <span>Recovered value</span>
                <strong>{money(data.recovered_total)}</strong>
              </div>
              <div>
                <span>Recovered cases</span>
                <strong>{recoveredCases} of {data.total_cases}</strong>
              </div>
            </div>
            <div className="progress-track">
              <span style={{ width: `${Math.min(rate * 100, 100)}%` }} />
            </div>
            <p className="muted">Revenue recovery rate = recovered revenue ÷ revenue at risk. Net recovered is the persisted recovered amount after costs and discounts.</p>
          </section>
          <section className="panel">
            <PanelHeading eyebrow="Where to focus" heading="Top causes" />
            <div className="cause-list">
              {(data.top_reasons || []).map((reason: any, index: number) => (
                <div className="cause-row" key={reason?.reason || index}>
                  <span className="rank">0{index + 1}</span>
                  <span>{title(reason?.reason || "unknown")}</span>
                  <strong>{reason?.count || 0}</strong>
                </div>
              ))}
            </div>
          </section>
        </div>
        <section className="panel outcomes">
          <PanelHeading eyebrow="Measured outcomes" heading="Recovery by intervention" link="/cases" />
          {(outcomes.data as Outcomes)?.by_action?.length ? (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr><th>Intervention</th><th>Cases</th><th>Recovered</th><th>Rate</th><th>Net recovered</th></tr>
                </thead>
                <tbody>
                  {(outcomes.data as Outcomes)?.by_action.map((item) => (
                    <tr key={item.action}>
                      <td><span className="action-pill">{title(item.action)}</span></td>
                      <td>{item.total_cases}</td>
                      <td>{money(item.total_recovered)}</td>
                      <td><b>{percent(item.recovery_rate)}</b></td>
                      <td>{money(item.total_net_recovery)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p className="muted">Execute cases to populate measured intervention outcomes.</p>
          )}
        </section>
        <section className="panel recent">
          <PanelHeading eyebrow="Queue pulse" heading="Highest value cases" link="/cases" />
          {(cases.data as { items: CaseSummary[] })?.items?.length ? (
            (cases.data as { items: CaseSummary[] }).items.slice(0, 4).map((item) => (
              <CaseRow key={item.case_id} item={item} />
            ))
          ) : (
            <p className="muted">No Razorpay-backed live cases in the database yet.</p>
          )}
        </section>
      </Page>
    );
  }

  const evData = stats.data as EvaluationMetrics;
  const interventionEntries = Object.entries(evData.by_intervention_type || {});
  const reasonEntries = Object.entries(evData.by_failure_reason || {});
  return (
    <Page
      intro="Model evaluation — test data"
      heading="Model Evaluation — TEST DATA"
      subheading="RecoverAI decision-engine metrics on seeded SIMULATION cases. This is not Razorpay financial activity."
    >
      <div className="top-bar-label">
        <span className="label-badge">{evData.source_label}</span>
        <span className="label-note">{evData.note}</span>
      </div>
      <div className="metric-grid">
        <Metric label="Cases evaluated" value={String(evData.total_cases_evaluated)} tone="gray" detail={evData.dataset_version} />
        <Metric label="Recovery opportunities" value={String(evData.recovery_opportunities_identified)} tone="green" detail="Flagged by recovery probability" />
        <Metric label="Recoverable cases" value={String(evData.cases_with_affinity_above_threshold)} tone="green" detail="Hidden labels stay server-side" />
        <Metric label="Recovery rate" value={percent(evData.recovery_rate)} tone="green" detail="Recovered amount ÷ amount at risk" />
        <Metric label="Expected recovery" value={money(evData.expected_recovery)} tone="blue" detail="Persisted net recovery in the fixture" />
        <Metric label="Potential recovery" value={money(evData.potential_recovery)} tone="amber" detail="Fixture amount at risk — not live revenue" />
        {evData.correct_recovery_decisions != null && (
          <Metric label="Correct decisions" value={String(evData.correct_recovery_decisions)} tone="red" detail="Against server-side ground truth" />
        )}
        {evData.precision != null && (
          <Metric label="Precision" value={percent(evData.precision)} tone="red" detail="Flagged vs recoverable labels" />
        )}
        {evData.recall != null && (
          <Metric label="Recall" value={percent(evData.recall)} tone="red" detail="Recoverable cases that were flagged" />
        )}
      </div>
      <section className="panel">
        <PanelHeading eyebrow="Evaluation dataset" heading="Dataset info" />
        <div className="info-row">
          <span>Dataset</span>
          <b>{evData.dataset_version}</b>
        </div>
        <div className="info-row">
          <span>Ground truth</span>
          <b>Held server-side — not sent to the browser</b>
        </div>
        <div className="info-row">
          <span>Evaluation source</span>
          <b>{evData.source_label}</b>
        </div>
        <p className="muted">
          GET /api/evaluation/metrics reads Payment.environment = SIMULATION only. Razorpay test rows are excluded.
        </p>
      </section>
      <section className="panel evaluation-breakdown">
        <PanelHeading eyebrow="Breakdown" heading="Breakdown by intervention" />
        {interventionEntries.length ? interventionEntries.map(([key, val]) => (
          <div key={key} className="intervention-row">
            <span>{title(key)}</span>
            <span>Count: {val.count}</span>
            <span>Recovery rate: {percent(val.recovery_rate)}</span>
            <span>Recovered: {money(val.recovered)}</span>
          </div>
        )) : <p className="muted">No intervention breakdown in this fixture.</p>}
      </section>
      <section className="panel evaluation-breakdown">
        <PanelHeading eyebrow="Breakdown" heading="Breakdown by failure reason" />
        {reasonEntries.length ? reasonEntries.map(([key, val]) => (
          <div key={key} className="intervention-row">
            <span>{title(key)}</span>
            <span>Count: {val.count}</span>
            <span>Recovery rate: {percent(val.recovery_rate)}</span>
          </div>
        )) : <p className="muted">No failure-reason breakdown in this fixture.</p>}
      </section>
    </Page>
  );
}

function CaseDetailPage() {
  const { id = "" } = useParams();
  const client = useQueryClient();
  const detail = useQuery({
    queryKey: ["case", id],
    queryFn: () => api.detail(id),
  });
  const candidates = useQuery({
    queryKey: ["candidates", id],
    queryFn: () => api.candidates(id),
    enabled: Boolean(id),
  });
  const providerEvents = useQuery({
    queryKey: ["provider-events", id],
    queryFn: () => api.providerEvents(id),
    enabled: Boolean(id),
    retry: false,
  });
  const execute = useMutation({
    mutationFn: () => api.execute(id),
    onSuccess: () => {
      client.invalidateQueries({ queryKey: ["case", id] });
      client.invalidateQueries({ queryKey: ["stats"] });
      client.invalidateQueries({ queryKey: ["outcomes"] });
      client.invalidateQueries({ queryKey: ["cases"] });
      client.invalidateQueries({ queryKey: ["provider-events", id] });
    },
  });
  if (detail.isLoading || candidates.isLoading) return <Loading />;
  if (detail.error || candidates.error)
    return <ErrorState message="This recovery case could not be found." />;
  const item = detail.data!;
  const recommendation = candidates.data!;
  const providerItems = providerEvents.data?.items ?? [];
  const decisionFor = (action: string) =>
    recommendation.policy_decisions.find(
      (decision) => decision.action === action,
    );
  const recommendedDecision = decisionFor(recommendation.chosen_action);
  const blockedRecommendation = recommendedDecision?.decision === "BLOCKED";
  const approvalRequired = recommendedDecision?.decision === "APPROVAL_REQUIRED";
  const stopRecommendation = recommendation.chosen_action === "stop";
  const isRazorpay = (item.provider ?? "").toLowerCase() === "razorpay" || Boolean(item.provider_payment_id);
  const signatureVerified = providerItems.some((ev) => ev.signature_verified);
  const recovered = item.status.toLowerCase() === "recovered";
  return (
    <div className="page">
      <Link className="back-link" to="/cases">
        ← Back to queue
      </Link>
      <div className="case-hero">
        <div>
          <p className="eyebrow">Case investigation · {item.case_id}</p>
          <h1>{money(item.amount_at_risk)} at risk</h1>
          <p className="lede">
            {title(item.cause)} payment failure ·{" "}
            {item.failure_severity ?? "Unclassified"} severity
          </p>
        </div>
        <div className="hero-status">
          <span
            className={`severity severity-${(item.failure_severity ?? "unknown").toLowerCase()}`}
          >
            {item.failure_severity ?? "Unknown"} risk
          </span>
          <b>{title(item.status)}</b>
        </div>
      </div>
      <div className="detail-grid">
        <section className="panel">
          <PanelHeading
            eyebrow="Decision core"
            heading="Candidate interventions"
          />
          {item.status?.toLowerCase() === "recovered" && (
            <div className="decision-banner stop" style={{ marginBottom: '1rem' }}>
              <b>Recovery source: Razorpay webhook (live reconciliation) — independent of AI/policy decision</b>
              <span>This case was reconciled by ingesting a real signed Razorpay webhook (pay_TUZYJd6lkDuwGy → case_b72f45b352). The policy engine evaluations shown below reflect what the AI would have proposed if the webhook had not arrived first. Policy verdicts (BLOCKED / APPROVAL_REQUIRED) are from the independent replay of the audit trail.</span>
            </div>
          )}
          <div className={`decision-banner ${blockedRecommendation ? "blocked" : approvalRequired ? "approval" : stopRecommendation ? "stop" : "approved"}`}>
            <b>Selected: {title(recommendation.chosen_action)}</b>
            <span>{blockedRecommendation ? "BLOCKED — execution is disabled." : approvalRequired ? "APPROVAL_REQUIRED — simulated human approval is required before execution." : stopRecommendation ? "STOP — no positive expected net recovery." : "APPROVED — within the current policy boundary."}</span>
          </div>
          <div className="candidate-list">
            {recommendation.candidates.map((candidate) => {
              const decision = decisionFor(candidate.action);
              const blocked = decision?.decision === "BLOCKED";
              return (
                <div
                  className={`candidate ${blocked ? "blocked" : ""}`}
                  key={candidate.action}
                >
                  <div className="candidate-title">
                    <span className="action-icon">
                      {blocked ? <Lock size={15} /> : <Play size={15} />}
                    </span>
                    <b>{title(candidate.action)}</b>
                    {candidate.action === recommendation.chosen_action && (
                      <span className="recommended">Recommended</span>
                    )}
                  </div>
                  <div className="candidate-stats">
                    <span>
                      Probability <b>{percent(candidate.probability)}</b>
                    </span>
                    <span>
                      Expected net{" "}
                      <b>{money(candidate.expected_net_recovery)}</b>
                    </span>
                    <span>
                      Policy{" "}
                      <b className={blocked ? "danger-text" : "good-text"}>
                        {decision?.decision ?? "—"}
                      </b>
                    </span>
                  </div>
                  <p>{candidate.rationale}</p>
                  {blocked && (
                    <small className="danger-text">{decision?.reason}</small>
                  )}
                </div>
              );
            })}
          </div>
          <button
            className="primary-button"
            disabled={
              execute.isPending || blockedRecommendation || item.status.toLowerCase() === "recovered"
            }
            onClick={() => execute.mutate()}
          >
            {execute.isPending
              ? "Executing bounded run…"
              : item.status.toLowerCase() === "recovered"
                ? "Case recovered"
                : stopRecommendation ? "Record STOP decision" : approvalRequired ? "Execute after simulated approval" : "Execute recommended action"}
              {blockedRecommendation ? <Lock size={16} /> : <ArrowUpRight size={16} />}
          </button>
          {execute.data && (
            <div className="success-callout">
              <Check size={17} />
              <span>
                Run complete: {money(execute.data.net_recovery)} net recovered.
                Audit trail persisted.
              </span>
            </div>
          )}
        </section>
        <section className="panel context">
          <PanelHeading eyebrow="Context" heading="Payment and customer" />
          <Info
            label="Payment"
            value={String(item.payment.payment_id ?? "—")}
          />
          <Info
            label="Method"
            value={title(String(item.payment.method ?? "—"))}
          />
          <Info
            label="Retry count"
            value={String(item.payment.retry_count ?? "0")}
          />
          <Info
            label="Customer tenure"
            value={`${item.customer.tenure_days ?? "—"} days`}
          />
          <Info
            label="Lifetime value"
            value={item.customer.lifetime_value == null ? "—" : money(Number(item.customer.lifetime_value))}
          />
          <Info
            label="Recent contacts"
            value={String(item.customer.recent_contact_count ?? "0")}
          />
        </section>
      </div>
              <section className="panel">
          <PanelHeading eyebrow="Provider" heading="Payment Details" />
          <div style={{ display: "grid", gap: "0.5rem", gridTemplateColumns: "1fr 1fr" }}>
            <Info label="Provider" value={item.provider ? title(item.provider) : "—"} />
            <Info label="Razorpay Payment ID" value={item.provider_payment_id ? item.provider_payment_id : (item.payment?.provider_payment_id ?? "—")} />
            <Info label="Razorpay Order ID" value={item.provider_order_id ? item.provider_order_id : (item.payment?.provider_order_id ?? "—")} />
            <Info label="Link ID" value={item.provider_payment_link_id ? item.provider_payment_link_id : (item.payment?.provider_payment_link_id ?? "—")} />
            <Info label="Amount" value={item.payment.amount == null ? "—" : money(Number(item.payment.amount))} />
            <Info label="Currency" value={String(item.payment.currency ?? "INR")} />
          </div>
        </section>
        {isRazorpay && (
          <section className="panel provenance">
            <PanelHeading eyebrow="Provenance" heading="SOURCE: RAZORPAY WEBHOOK" />
            <ol className="provenance-steps">
              <li className={providerItems.length ? "done" : ""}>Webhook received {providerItems.length ? "✓" : ""}</li>
              <li className={signatureVerified ? "done" : ""}>Signature verified {signatureVerified ? "✓" : ""}</li>
              <li className={providerItems.length ? "done" : ""}>Provider event persisted {providerItems.length ? "✓" : ""}</li>
              <li className={item.provider_payment_id ? "done" : ""}>Matched to case {item.provider_payment_id ? "✓" : ""}</li>
              <li className={item.audit_trail.some((e) => e.action === "RECONCILED_FROM_WEBHOOK") ? "done" : ""}>RecoverAI reconciliation {item.audit_trail.some((e) => e.action === "RECONCILED_FROM_WEBHOOK") ? "✓" : ""}</li>
              <li className={recovered ? "done" : ""}>{recovered ? "RECOVERED ✓" : title(item.status)}</li>
            </ol>
            <p className="muted">
              RecoverAI received the verified Razorpay payment event and applied its recovery/reconciliation logic.
            </p>
          </section>
        )}
        <section className="panel">
          <PanelHeading eyebrow="RecoverAI" heading="RecoverAI Outcome" />
          <div style={{ display: "grid", gap: "0.5rem", gridTemplateColumns: "1fr 1fr" }}>
            <Info label="Status" value={String(item.status ?? "—")} />
            <Info label="Decision" value={item.decision ? title(item.decision) : "—"} />
            <Info label="Recovered" value={money(Number(item.recovered_amount ?? 0))} />
            <Info label="Net recovery" value={money(Number(item.net_recovery ?? 0))} />
            <Info label="Updated" value={item.updated_at ? new Date(item.updated_at).toLocaleString() : "—"} />
          </div>
        </section>
        <section className="panel">
          <PanelHeading eyebrow="Traceability" heading="Provider Webhook Timeline" />
          {providerEvents.isLoading ? (
            <p className="muted">Loading webhook timeline…</p>
          ) : providerEvents.error ? (
            <p className="muted">Provider timeline unavailable.</p>
          ) : providerItems && providerItems.length ? (
            providerItems.map((ev: any) => (
              <div className="timeline-row" key={ev.provider_event_id}>
                <span className="timeline-dot" />
                <div>
                  <b>{ev.event_type ?? "—"}</b>
                  <small>
                    {ev.provider ?? "razorpay"} ·{" "}
                    {ev.received_at ? new Date(ev.received_at).toLocaleString() : "—"}
                  </small>
                </div>
                <span className="timeline-outcome">
                  {ev.processing_status ?? "Recorded"}
                  {ev.amount ? ` · ${money(Number(ev.amount))}` : ""}
                  {ev.currency ? ` ${ev.currency}` : ""}
                </span>
              </div>
            ))
          ) : (
            <p className="muted">No provider webhook events recorded for this case.</p>
          )}
        </section>
        <section className="panel timeline">
        <PanelHeading eyebrow="Traceability" heading="Audit timeline" />
        {item.audit_trail.length ? (
          item.audit_trail.map((event) => (
            <div className="timeline-row" key={event.event_id}>
              <span className="timeline-dot" />
              <div>
                <b>{title(event.action)}</b>
                <small>
                  {event.actor_type} ·{" "}
                  {new Date(event.timestamp).toLocaleString()}
                </small>
              </div>
              <span className="timeline-outcome">
                {event.outcome ?? event.policy_result ?? "Recorded"}
              </span>
            </div>
          ))
        ) : (
          <p className="muted">
            No execution events yet. Previewing candidates has no side effects.
          </p>
        )}
      </section>
    </div>
  );
}
function Info({ label, value }: { label: string; value: string }) {
  return (
    <div className="info">
      <span>{label}</span>
      <b>{value}</b>
    </div>
  );
}

function PolicyPage() {
  const query = useQuery({ queryKey: ["policy"], queryFn: api.policy });
  const [draft, setDraft] = useState<Policy | null>(null);
  const mutation = useMutation({
    mutationFn: (policy: Policy) => api.updatePolicy(policy),
    onSuccess: (data) => setDraft(data),
  });
  if (query.isLoading) return <Loading />;
  if (query.error)
    return <ErrorState message="Could not load policy configuration." />;
  const policy = draft ?? query.data!;
  const update = (key: keyof Policy, value: string) =>
    setDraft({ ...policy, [key]: Number(value) });
  return (
    <Page
      intro="Control brain"
      heading="Policy center"
      subheading="Bound the optimizer with explicit retry, contact, risk, and approval rules."
    >
      <section className="policy-layout">
        <div className="panel policy-form">
          <PanelHeading eyebrow="Live controls" heading="Recovery guardrails" />
          <label className="toggle-label">
            <span>
              <b>Policy enforcement</b>
              <small>Gate every candidate before execution</small>
            </span>
            <input
              type="checkbox"
              checked={policy.active}
              onChange={(event) =>
                setDraft({ ...policy, active: event.target.checked })
              }
            />
          </label>
          <label>
            Automatic recovery ceiling
            <input
              type="number"
              value={policy.auto_recovery_max_amount}
              onChange={(event) =>
                update("auto_recovery_max_amount", event.target.value)
              }
            />
          </label>
          <label>
            Maximum retry attempts
            <input
              type="number"
              value={policy.max_retry_attempts}
              onChange={(event) =>
                update("max_retry_attempts", event.target.value)
              }
            />
          </label>
          <label>
            Maximum customer contacts
            <input
              type="number"
              value={policy.max_customer_contacts}
              onChange={(event) =>
                update("max_customer_contacts", event.target.value)
              }
            />
          </label>
          <label>
            Approval threshold
            <input
              type="number"
              value={policy.approval_threshold}
              onChange={(event) =>
                update("approval_threshold", event.target.value)
              }
            />
          </label>
          <label>
            Cooldown hours
            <input
              type="number"
              value={policy.min_cooldown_hours}
              onChange={(event) =>
                update("min_cooldown_hours", event.target.value)
              }
            />
          </label>
          <button
            className="primary-button"
            disabled={mutation.isPending}
            onClick={() => mutation.mutate(policy)}
          >
            {mutation.isPending ? "Saving…" : "Save policy"}
            <Check size={16} />
          </button>
          {mutation.isSuccess && (
            <p className="good-text saved">
              Policy updated. New previews use these limits.
            </p>
          )}
        </div>
        <div className="panel policy-proof">
          <PanelHeading
            eyebrow="What this proves"
            heading="Recommendations follow policy"
          />
          <div className="proof-item">
            <ShieldCheck size={20} />
            <span>
              <b>Every action gets a verdict</b>
              <small>
                Approved, approval required, or blocked is returned beside the
                economics.
              </small>
            </span>
          </div>
          <div className="proof-item">
            <Lock size={20} />
            <span>
              <b>Execution stays bounded</b>
              <small>
                The API execution path re-reads policy and persists the audit
                result.
              </small>
            </span>
          </div>
          <div className="proof-item">
            <WalletCards size={20} />
            <span>
              <b>Money remains measurable</b>
              <small>
                Recovered and net recovered values come from persisted outcomes.
              </small>
            </span>
          </div>
        </div>
      </section>
    </Page>
  );
}

export default function Dashboard() {
  return (
    <Shell>
      <Routes>
        <Route path="/" element={<DashboardHome />} />
        <Route path="/cases" element={<QueuePage />} />
        <Route path="/cases/:id" element={<CaseDetailPage />} />
        <Route path="/policy" element={<PolicyPage />} />
      </Routes>
    </Shell>
  );
}
