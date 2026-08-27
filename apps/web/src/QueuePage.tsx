import { useState } from 'react'
import { Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { ArrowUpRight, ChevronRight, CircleAlert, RefreshCw } from 'lucide-react'
import { api } from './api'
import type { CaseSummary, RecommendationItem } from './api'
import { useDataMode } from './dataMode'

const money = (value: number) => `₹${Math.round(value).toLocaleString('en-IN')}`
const title = (value: string) => value.replaceAll('_', ' ').replace(/\b\w/g, letter => letter.toUpperCase())

function QueueRow({ item, recommendation }: { item: CaseSummary; recommendation?: RecommendationItem }) {
  const selected = recommendation?.candidates.find(candidate => candidate.action === recommendation.chosen_action)
  const verdict = recommendation?.policy_decisions.find(decision => decision.action === recommendation.chosen_action)
  return (
    <Link className="case-row queue-case-row" to={`/cases/${item.case_id}`}>
      <span className="case-id">{item.case_id.slice(0, 10)}</span>
      <span>
        <b>{money(item.amount_at_risk)}</b>
        <small>{title(item.cause)}</small>
      </span>
      <span className={`severity severity-${(item.failure_severity ?? 'unknown').toLowerCase()}`}>{item.failure_severity ?? 'Unknown'}</span>
      <span>
        <b className="queue-action">{selected ? title(selected.action) : 'Loading…'}</b>
        <small>{selected ? `${money(selected.expected_net_recovery)} expected net` : 'Recommendation pending'}</small>
      </span>
      <span className={`decision decision-${verdict?.decision?.toLowerCase() ?? 'pending'}`}>{verdict?.decision ?? '—'}</span>
      <ChevronRight size={17} />
    </Link>
  )
}

export default function QueuePage() {
  const { dataMode } = useDataMode()
  const cases = useQuery({ queryKey: ['cases', dataMode], queryFn: () => api.cases(dataMode) })
  const [filter, setFilter] = useState('all')
  const items = cases.data?.items ?? []
  const recommendations = useQuery({
    queryKey: ['recommendations', dataMode, items.map(item => item.case_id)],
    queryFn: () => api.recommendations(items.map(item => item.case_id)),
    enabled: items.length > 0,
  })
  if (cases.isLoading) return <div className="loading"><RefreshCw className="spin" size={18} />Loading recovery queue</div>
  if (cases.error) return <div className="empty"><CircleAlert size={22} /><p>Could not load the recovery queue.</p></div>
  const statuses = [...new Set(items.map(item => item.status))]
  const rows = items.filter(item => filter === 'all' || item.status.toLowerCase() === filter)
  const recommendationMap = new Map((recommendations.data?.items ?? []).map(item => [item.case_id, item]))
  return (
    <div className="page">
      <div className="simulation-banner">
        <span>{dataMode === 'LIVE' ? 'LIVE — RAZORPAY' : 'MODEL EVALUATION — TEST DATA'}</span>
        <b>{dataMode === 'LIVE' ? 'Provider: Razorpay' : 'Test data — not real transactions'}</b>
        <small>
          {dataMode === 'LIVE'
            ? 'Queue lists RAZORPAY_TEST cases only.'
            : 'Queue lists SIMULATION fixture cases only. Not Razorpay activity.'}
        </small>
      </div>
      <div className="page-intro">
        <p className="eyebrow">Operations</p>
        <h1>Recovery queue</h1>
        <p className="lede">Prioritize cases by at-risk value and the intervention economics calculated by the decision core.</p>
      </div>
      <div className="queue-toolbar">
        <div>
          <b>{rows.length}</b> cases shown <span className="muted">· prioritized by amount at risk</span>
        </div>
        <select value={filter} onChange={event => setFilter(event.target.value)}>
          <option value="all">All statuses</option>
          {statuses.map(status => <option key={status} value={status.toLowerCase()}>{title(status)}</option>)}
        </select>
      </div>
      <section className="panel queue-panel">
        <div className="queue-head queue-head-recommendations">
          <span>Case</span><span>At risk</span><span>Risk</span><span>AI recommendation</span><span>Policy</span><span />
        </div>
        {rows.length ? rows.map(item => <QueueRow key={item.case_id} item={item} recommendation={recommendationMap.get(item.case_id)} />) : (
          <p className="muted">{dataMode === 'LIVE' ? 'No Razorpay-backed cases in this mode.' : 'No evaluation cases in this mode.'}</p>
        )}
      </section>
      {recommendations.isError && <p className="queue-note"><ArrowUpRight size={15} /> Recommendations unavailable; open a case to preview its decision.</p>}
    </div>
  )
}
