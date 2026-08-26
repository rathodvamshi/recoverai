# RecoverAI — AI Revenue Recovery Orchestrator
Razorpay AI Buildathon 2026 · Track 03

This is a working implementation of the **core decision layer** described in
the PRD — the part the brief calls the actual differentiator (Recovery
Strategy Optimizer + Control Brain) and the part "the bar" is graded on
(measured money recovered across a batch, compliant escalation, stopping
rules, audit trail). It runs standalone, no Razorpay keys required, and
produces a reproducible Recovery Lab report.

## What's implemented

| PRD layer | Status | File |
|---|---|---|
| 9.5 Recovery Probability Model | ✅ | `services/recovery/probability_model.py` |
| 9.6 Candidate Action Generator | ✅ | `services/recovery/optimizer.py` |
| 9.7 Recovery Strategy Optimizer (expected net recovery) | ✅ | `services/recovery/optimizer.py` |
| 9.9 Control Brain / Policy Engine | ✅ | `services/policy/policy_engine.py` |
| 9.12 Recovery Loop / State Machine | ✅ (inline per-case loop) | `evaluation/run_experiment.py` |
| 9.13 Audit Trail | ✅ | `services/agent/audit.py` |
| Section 13 Synthetic Dataset | ✅ (10k cases, difficult-case injection) | `services/simulation/dataset_generator.py` |
| Section 23 Simulation Architecture (world simulator) | ✅ | `services/simulation/world.py` |
| Section 24 Recovery Lab (batch eval vs. baselines) | ✅ | `evaluation/run_experiment.py` |
| Section 14 Baselines A/B/C | ✅ | `evaluation/baselines.py` |
| Failure injection: duplicate webhook, API timeout, already-paid race, payment-link error | ✅ | `services/simulation/world.py` |
| Section 9.1 Webhook ingestion, Section 10 real Razorpay Test Mode adapter, Section 26 dashboard UI, Section 11 LLM tool-calling orchestration | ❌ Not built yet | — |

**What's deliberately not built yet:** the actual Razorpay webhook receiver,
the FastAPI/React app, and the LLM orchestration layer. Those are thin
wrappers around what's here — the webhook endpoint validates a signature and
calls `generate_candidates` → `check_policy` → executes, exactly as the
per-case loop in `run_experiment.py` already does. Building the UI/API shell
next is straightforward; the decision logic they'd call is the part that
needed to be right first.

## Why a "world simulator" and not just labeled historical data

There's no real historical recovery data for a hackathon dataset, so
`dataset_generator.py` gives every synthetic customer a **hidden**
`true_affinity` value that the model and policy engine never see —
`world.py` is the only module allowed to read it, and it's what actually
decides whether a simulated action recovers the payment. This is what makes
the evaluation honest rather than circular: the model is trained on one data
split, and the AI strategy vs. baselines are all scored on a **held-out**
split neither has seen, exactly per PRD 14.4 (freeze dataset/seed, train on
train, evaluate on held-out, run all baselines on the same held-out set).

## How to run

Python 3.10+, then install in editable mode (pulls numpy/pandas/scikit-learn/joblib/sqlalchemy):

```bash
cd recoverai
pip install -e ".[dev]"
python -m recoverai.evaluation.run_experiment
```

Outputs `recoverai/results/recovery_lab_report.json` (batch metrics) and
`recoverai/results/example_audit_trails.json` (one full case-level decision trail per
strategy, for the judge demo — "open any case and inspect its full timeline").

Tip: run with `python -u` for unbuffered output — the lab is silent until it finishes.

## Latest results (post-fix baseline: 10,000 cases, 2,000 held out, seed=42)

| Strategy | Net recovered | Recovery rate | Avg contacts/case | Cost per recovered ₹ |
|---|---|---|---|---|
| Baseline A: always retry | ₹1,048,216 | 18.9% | 0.00 | ₹0.011 |
| Baseline B: always payment link | ₹1,650,302 | 30.8% | 1.43 | ₹0.032 |
| Baseline C: static rules by reason | ₹1,651,056 | 35.2% | 0.78 | ₹0.056 |
| **AI optimizer** | **₹2,061,957** | **37.4%** | **1.11** | **₹0.035** |

**AI optimizer beats the best baseline (static rules) by ₹410,901 net
recovered (+24.89%)** on the same held-out batch, while using fewer average
contacts per case than the payment-link baseline (1.11 vs 1.43) — i.e. more
money recovered with less customer friction, which is the thing a fixed
if/else rule table structurally can't optimize for.

> **Comparability warning:** do NOT compare these numbers to the pre-fix
> baseline archived in `tests/golden/phase2_pre_fix/`. Making case IDs
> deterministic (seeded instead of `uuid4`) necessarily shifts the shared
> random stream, so this evaluates a *different random realization* of the
> same generator; the fatigue off-by-one fix also changes outcomes for all
> four strategies alike. The +24.89% vs +4.96% delta is therefore mostly
> sample composition, not "the AI got 5× better." Single-seed variance is
> not yet quantified — multi-seed runs are on the roadmap before quoting
> any uplift externally.

Model diagnostics on the validation split: ROC-AUC 0.726, PR-AUC 0.343,
Brier score 0.140 (lower is better calibrated). `policy_violations: 0`
across all four
strategies — and unlike earlier versions of this writeup, that number is now
actually *measured*: an independent compliance auditor
(`services/policy/compliance.py`) replays every executed action in each audit
trail through the policy gate post-hoc, without reusing the engine's gating
state, and flags any execution it would have BLOCKED. The Control Brain gate
is also applied uniformly up front, so a "worse" strategy doesn't get to
skip the safety checks either.

**Experiment methodology notes (read before quoting the uplift):**
- All four strategies share one sequential random generator, so each faces
  different injected failures/outcomes on the same cases — valid on average,
  but the comparison is unpaired and per-seed variance is not quantified here.
- Training labels model first-contact outcomes (zero fatigue penalty);
  multi-action sequences at serve time are an extrapolation the optimizer
  only partially compensates for via rising friction costs.

**Honesty note per PRD principle "evidence over claims":** this uplift is
measured against a *strong* static-rules baseline that already
conditions on failure reason — it's not a strawman. The uplift comes from
(a) the model's calibrated per-case probability estimate rather than a fixed
per-reason guess, and (b) the optimizer's willingness to STOP or pick a
cheaper action when expected net recovery doesn't justify an expensive one
(567 stops vs. static rules' 1,104 — fewer wasted attempts, not more
aggressive chasing).

## Repository structure

Follows PRD section 29's suggested layout. The per-case decision loop lives in
`recoverai/services/orchestrator/` (engine + executor abstraction), shared by
the experiment harness and future API callers. `tests/` holds the unit suite
and a golden baseline of the lab's aggregates (`tests/golden/`); run `pytest -q`
for fast checks, or `RECOVERAI_SLOW=1 pytest -q` to also re-run the full
10k-case parity verification against that baseline.

### Persistence & artifacts

- `recoverai/db/` — SQLAlchemy 2.0 schema (`orm.py`), session factory honoring
  `DATABASE_URL` (`session.py`, default `sqlite:///./recoverai.db`), and a
  converter layer (`converter.py`) whose serialized case dicts contain exactly
  the observable pipeline keys — hidden `true_affinity` lives ONLY in the
  `simulation_secrets` table and is never serialized.
- `python -m scripts.seed_db --n 200` creates tables, seeds the singleton
  policies row from `Policy()` defaults, and loads synthetic cases.
- `python -m scripts.train_model` trains once on the same 60/20/20 protocol as
  the lab (`services/recovery/training.py`) and writes committed artifacts to
  `models/artifacts/` (`model.joblib` + provenance JSON). A missing artifact
  degrades gracefully via `services/recovery/model_store.load_model()`.

## API shell (FastAPI)

```bash
pip install -e ".[api,dev]"
uvicorn apps.api.main:app --reload      # from the project root; docs at /docs
```

Endpoints under `/api`: health, queue stats, case list/detail, live candidate
preview (no side effects), batch recommendations, recovery outcomes,
policy-bound execute with full audit persistence, GET/PUT Policy Center config,
committed lab report, admin seeding. The web dashboard labels this provider as
`RecoverAI Simulator`: recovered amounts are simulated outcomes, not live
Razorpay transactions.
Optional auth via `RECOVERAI_API_TOKEN` (+`X-API-Token` header); CORS open to
`localhost:5173` for the upcoming dashboard. The checked-in contract lives at
`apps/api/openapi.json` (refresh: `python -m scripts.export_openapi`; a test
fails if it drifts from code).

During local development, a browser preflight is expected to return `200` for
allowed `OPTIONS` requests. A `10054` connection reset from Uvicorn can occur
when Vite reloads or the browser cancels a request; it is a client disconnect,
not a recovery or CORS failure, provided the health and preflight checks pass.

## Next build steps (see PRD section 40, "Build Order")

1. ~~FastAPI shell~~ **done** (`apps/api`, Phase 5).
2. Real Razorpay Test Mode adapter (`services/provider/`) — webhook
   signature validation, payment-state fetch, Payment Link creation —
   for a **small number** of real end-to-end demo cases (test-mode Payment
   Links are capped at 30/business, so batch scale stays in simulation).
3. ~~Postgres persistence~~ **done at SQLite level** — full schema, converter,
   seeder; moving to Postgres is a `DATABASE_URL` change.
4. React dashboard (Recovery Queue, Case Detail, Recovery Lab, Policy
   Center) reading from the API above.
5. LLM tool-calling layer for explanation/orchestration on top of the
   deterministic decision layer — per PRD principle 8, the LLM explains and
   orchestrates, it does not decide financial facts.
