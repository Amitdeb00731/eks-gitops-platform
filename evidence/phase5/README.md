# Evidence: Phase 5, observability and a real canary gate (Prometheus)

Guide: [docs/05-observability.md](../../docs/05-observability.md).

Phase 5 puts observability into the platform and upgrades the canary gate from the
Phase 4 health stand-in to a real metric. A metrics stack is delivered as a child
Application under the ArgoCD app-of-apps root, the sample app exposes a Prometheus
counter, and the rollout's analysis now queries the canary's real HTTP success rate
before it may promote. A canary that serves errors, not merely one that fails to
start, is now caught and withdrawn automatically with no human action.

This was proven on the same local single-node cluster as Phases 3 and 4. The metrics
stack was brought up on 2026-11-19 and the full set of gate outcomes was proven on
2026-12-22. The key terminal outputs are reproduced below and the rollout
screenshots are under `images/`.

## What is delivered

| Element | What it does |
| --- | --- |
| kube-prometheus-stack | Prometheus, Grafana, Alertmanager, kube-state-metrics and node-exporter, delivered as an ArgoCD child Application in the `monitoring` namespace. |
| Application metrics | The sample app exposes `/metrics` with a counter `sample_app_requests_total{path,code}`. An `ERROR_RATE` setting makes it return 500 on its main path while `/healthz` and `/metrics` stay healthy, so a failing revision still becomes Ready and is still scraped. |
| PodMonitor | Prometheus scrapes the rollout's pods every ten seconds and carries each pod's `rollouts-pod-template-hash` label onto its metrics, so the gate can query the canary revision on its own. |
| Prometheus analysis gate | The `AnalysisTemplate` queries the canary's success rate (2xx over all requests on the main path, by pod hash) and promotes only at or above 95 per cent, aborts below it, and pauses on no data. It replaces the Phase 4 health-check stand-in; the Rollout shape is unchanged, only the analysis provider differs. |

## The gate

Three outcomes by design, and none of them fails open:

- **At or above the threshold** results in Successful, and the rollout promotes.
- **Below the threshold** results in Failed, and the rollout aborts and returns all traffic to stable.
- **No data at all** results in Inconclusive, and the rollout pauses for a human rather than promoting a revision it could not measure.

A canary that serves only errors is the subtle case: it has no 2xx series, which
would otherwise read as no data. The query's numerator falls back to a literal zero,
so an all-error canary yields a real success rate of zero and is correctly aborted,
while a canary with genuinely no traffic still yields an empty result and is paused.

## Demonstration A: a healthy canary promotes

The app version was bumped in Git and merged. ArgoCD synced the new revision and
Argo Rollouts released it as a canary. The analysis queried the canary's success
rate on the live metric, read it at or above the threshold on every sample, and the
rollout promoted through every step to 100 per cent, scaling the old revision down.

```
Status:          ✔ Healthy
Strategy:        Canary
  Step:          7/7
  SetWeight:     100

├──# revision:8
│  ├──⧉ sample-app-rollout-68556f49d4      ReplicaSet    ✔ Healthy     stable  (4/4 Running)
│  └──α sample-app-rollout-68556f49d4-8-2  AnalysisRun   ✔ Successful  ✔ 5
```

The healthy, promoted rollout is shown in `images/rollout-three-outcomes-healthy.png`.

## Demonstration B: a failing canary is aborted on its metric

This is the gate's own failure path, the one deferred from Phase 4. The sample app
was set to return 500 on its main path (`ERROR_RATE=1`) and merged. The canary pod
became Ready, because its health and metrics endpoints stayed healthy, and took its
share of traffic, but every business request returned an error. The analysis read a
success rate near zero, failed past its limit, and Argo Rollouts aborted the rollout
on its own: the canary scaled back to zero and the stable revision kept serving
throughout. No human action was taken.

```
Status:          ✖ Degraded
Message:         RolloutAborted: Rollout aborted update to revision 7: Step-based
                 analysis phase error/failed: Metric "success-rate" assessed Failed
                 due to failed (2) > failureLimit (1)
Strategy:        Canary
  Step:          0/7
  SetWeight:     0
Replicas:
  Desired: 4   Current: 4   Ready: 4   Available: 4

├──# revision:7
│  ├──⧉ sample-app-rollout-64fc65985c      ReplicaSet    • ScaledDown  canary
│  └──α sample-app-rollout-64fc65985c-7-2  AnalysisRun   ✖ Failed      ✖ 2
├──# revision:5
│  └──⧉ sample-app-rollout-56bbc94cf5      ReplicaSet    ✔ Healthy     stable  (4/4 Running)
```

The error injection was then removed through Git and a clean revision promoted
normally, returning the rollout to Healthy at 100 per cent. The aborted rollout is
shown in `images/rollout-demo-b-abort.png`.

## A real finding: the gate's warm-up

The first run of Demonstration B did not abort; it paused as Inconclusive. The cause
was a timing defect that only a genuine failure exposes, and it is worth recording.

Prometheus refreshes its PodMonitor targets roughly every thirty seconds, so a
brand-new canary pod is not scraped for the first half minute. With a one-minute
rate window and a tolerance of a single empty sample, the gate sampled twice during
that warm-up, got an empty query both times because no scrapes had landed yet, and
terminated as Inconclusive before any data existed. A healthy canary had slipped
past this because its 2xx metrics began to appear a little sooner; an all-error
canary is the case that revealed it.

The gate was hardened accordingly: the first sample now waits 45 seconds for
discovery and scraping, five samples are taken, and up to two warm-up blanks are
tolerated, with the rollout's progress deadline widened so the success-rate gate,
not the deadline, is what aborts. This keeps the never-fail-open behaviour intact
while ensuring a genuinely failing canary is measured and withdrawn.

## The three outcomes together

Because each demonstration leaves its revision in the rollout history, a single view
shows all three gate behaviours at once: a revision that could not be measured and
paused, a revision that was measured as failing and aborted, and a revision that was
measured as healthy and promoted.

```
├──# revision:8  AnalysisRun  ✔ Successful   ✔ 5   stable, Healthy
├──# revision:7  AnalysisRun  ✖ Failed       ✖ 2   aborted to stable
└──# revision:6  AnalysisRun  ? Inconclusive ? 2   paused, not promoted
```

## Security properties

Carried over from Phases 3 and 4 unchanged, since only the analysis provider differs:

- The pod runs as a numeric non-root user with a read-only root filesystem, no privilege escalation and all Linux capabilities dropped.
- The image is pulled from the private registry through the least-privilege pull secret; no credential is committed to Git.
- The rollout and the metrics stack are delivered by ArgoCD from Git; no step holds cluster credentials.

## Scope

Proven: a metrics stack delivered through GitOps, and a canary gate that queries a
real success-rate metric and produces all three of its outcomes, promote on healthy,
abort on failing, and pause on unmeasurable, with no human action.

Deferred to later stages in the guide: Loki log aggregation, dashboards as code, and
SLO burn-rate alerting to a chat channel.

## Reproducing

The cluster, the stack install, both demonstrations and the warm-up fix are recorded
in [`lab-notes.md`](lab-notes.md).
