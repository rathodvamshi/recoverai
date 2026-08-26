import { useState, type ReactNode } from "react";
import { Link, NavLink, Route, Routes, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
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
import type { CaseSummary, Policy } from "./api";
import QueuePage from "./QueuePage";
import "./dashboard.css";

const money = (value: number) =>
  `₹${Math.round(value).toLocaleString("en-IN")}`;
const percent = (value: number | null) =>
  value == null ? "—" : `${Math.round(value * 100)}%`;
const title = (value: string) =>
  value.replaceAll("_", " ").replace(/\b\w/g, (letter) => letter.toUpperCase());

function Shell({ children }: { children: ReactNode }) {
  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <span className="brand-mark">
            <WalletCards size={19} />
          </span>
          recover<span className="brand-accent">ai</span>
        </div>
        <p className="eyebrow">Revenue control room</p>
        <nav>
          <NavLink to="/">
            <LayoutDashboard size={17} />
            Overview
          </NavLink>
          <NavLink to="/cases">
            <ListFilter size={17} />
            Recovery queue
          </NavLink>
          <NavLink to="/policy">
            <Settings2 size={17} />
            Policy center
          </NavLink>
        </nav>
        <div className="sidebar-foot">
          <ShieldCheck size={17} />
          <span>
            Bounded execution
            <br />
            <small>Decision core online</small>
          </span>
        </div>
      </aside>
      <main className="main-content">
        <header className="topbar">
          <div>
            <span className="status-dot" />
            SIMULATION MODE · Provider: RecoverAI Simulator
          </div>
          <Link className="seed-link" to="/cases">
            Open queue <ArrowUpRight size={15} />
          </Link>
        </header>
        {children}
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
      <span className="case-id">{item.case_id.slice(0, 10)}</span>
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

function DashboardHome() {
  const stats = useQuery({ queryKey: ["stats"], queryFn: api.stats });
  const outcomes = useQuery({ queryKey: ["outcomes"], queryFn: api.outcomes });
  const cases = useQuery({ queryKey: ["cases"], queryFn: api.cases });
  if (stats.isLoading || outcomes.isLoading || cases.isLoading)
    return <Loading />;
  if (stats.error || outcomes.error || cases.error)
    return <ErrorState message="Recovery data is unavailable." />;
  const data = stats.data!;
  const recoveredCases =
    data.by_status.RECOVERED ?? data.by_status.recovered ?? 0;
  const rate = data.amount_at_risk_total
    ? data.recovered_total / data.amount_at_risk_total
    : 0;
  return (
    <Page
      intro="Executive recovery dashboard"
      heading="Money detected → money recovered"
      subheading="A live view of where revenue is at risk, what the control brain chose, and what actually came back."
    >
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
          value={percent(rate)}
          tone="red"
          detail={`${money(data.recovered_total)} recovered / ${money(data.amount_at_risk_total)} at risk`}
        />
      </div>
      <div className="dashboard-grid">
        <section className="panel evidence">
          <PanelHeading
            eyebrow="Batch evidence"
            heading="The recovery ledger"
            link="/cases"
          />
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
          <p className="muted">
            Revenue recovery rate = recovered revenue ÷ revenue at risk. Net recovered is the persisted recovered amount after costs and discounts.
          </p>
        </section>
        <section className="panel">
          <PanelHeading eyebrow="Where to focus" heading="Top causes" />
          <div className="cause-list">
            {data.top_reasons.map((reason, index) => (
              <div className="cause-row" key={reason.reason}>
                <span className="rank">0{index + 1}</span>
                <span>{title(reason.reason)}</span>
                <strong>{reason.count}</strong>
              </div>
            ))}
          </div>
        </section>
      </div>
      <section className="panel outcomes">
        <PanelHeading
          eyebrow="Measured outcomes"
          heading="Recovery by intervention"
          link="/cases"
        />
        {outcomes.data!.by_action.length ? (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Intervention</th>
                  <th>Cases</th>
                  <th>Recovered</th>
                  <th>Rate</th>
                  <th>Net recovered</th>
                </tr>
              </thead>
              <tbody>
                {outcomes.data!.by_action.map((item) => (
                  <tr key={item.action}>
                    <td>
                      <span className="action-pill">{title(item.action)}</span>
                    </td>
                    <td>{item.total_cases}</td>
                    <td>{money(item.total_recovered)}</td>
                    <td>
                      <b>{percent(item.recovery_rate)}</b>
                    </td>
                    <td>{money(item.total_net_recovery)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="muted">
            Execute cases to populate measured intervention outcomes.
          </p>
        )}
      </section>
      <section className="panel recent">
        <PanelHeading
          eyebrow="Queue pulse"
          heading="Highest value cases"
          link="/cases"
        />
        {cases.data!.items.slice(0, 4).map((item) => (
          <CaseRow key={item.case_id} item={item} />
        ))}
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
            <Info label="Provider" value={String((item as any)?.provider ?? "—")} />
            <Info label="Payment ID" value={String((item as any)?.provider_payment_id ?? item.payment?.payment_id ?? "—")} />
            <Info label="Order ID" value={String((item as any)?.provider_order_id ?? "—")} />
            <Info label="Link ID" value={String((item as any)?.provider_payment_link_id ?? "—")} />
            <Info label="Amount" value={"—"} />
            <Info label="Currency" value={"INR"} />
          </div>
        </section>
        <section className="panel">
          <PanelHeading eyebrow="RecoverAI" heading="RecoverAI Outcome" />
          <div style={{ display: "grid", gap: "0.5rem", gridTemplateColumns: "1fr 1fr" }}>
            <Info label="Status" value={String(item.status ?? "—")} />
            <Info label="Recovered" value={item.recovered_amount ? String(item.recovered_amount) : "—"} />
            <Info label="Net recovery" value={item.net_recovery ? String(item.net_recovery) : "—"} />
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
