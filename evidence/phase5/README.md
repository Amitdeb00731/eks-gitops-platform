# Evidence: Phase 5, observability and a real canary gate (Prometheus)

Guide: [docs/05-observability.md](../../docs/05-observability.md).

Phase 5 puts observability into the platform and upgrades the canary gate from the
Phase 4 health stand-in to a real metric. A metrics stack is delivered as a child
Application under the ArgoCD app-of-apps root, the sample app exposes a Prometheus
counter, and the rollout's analysis now queries the canary's real HTTP success rate
before it may promote. The phase then completes the observability picture:
application logs are aggregated into Loki, a service dashboard and a set of service
level objective rules are delivered as code, and a burn-rate alert is routed to
email. Finally, a single end-to-end demonstration injects a fault and follows it
through every one of these surfaces and back to a clean recovery.

This was proven on the same local single-node cluster as Phases 3 and 4. The metrics
stack was brought up on 2026-11-19, and the full set of gate outcomes, the logging
and alerting stack, and the end-to-end incident were proven on 2026-12-22. The key
terminal outputs are reproduced below and the screenshots are under `images/`.

## What is delivered

| Element | What it does |
| --- | --- |
| kube-prometheus-stack | Prometheus, Grafana, Alertmanager, kube-state-metrics and node-exporter, delivered as an ArgoCD child Application in the `monitoring` namespace. |
| Application metrics | The sample app exposes `/metrics` with a counter `sample_app_requests_total{path,code}`. An `ERROR_RATE` setting makes it return 500 on its main path while `/healthz` and `/metrics` stay healthy, so a failing revision still becomes Ready and is still scraped. |
| PodMonitor | Prometheus scrapes the rollout's pods every ten seconds and carries each pod's `rollouts-pod-template-hash` label onto its metrics, so the gate can query the canary revision on its own. |
| Prometheus analysis gate | The `AnalysisTemplate` queries the canary's success rate (2xx over all requests on the main path, by pod hash) and promotes only at or above 95 per cent, aborts below it, and pauses on no data. It replaces the Phase 4 health-check stand-in; the Rollout shape is unchanged, only the analysis provider differs. |
| Log aggregation | Loki stores logs, and a Grafana Alloy agent running as a DaemonSet tails every pod's log file and ships it to Loki with its Kubernetes labels attached. Both are delivered as child Applications in a `logging` namespace. |
| Dashboard as code | A Grafana dashboard for the sample app is delivered as a ConfigMap and imported automatically by Grafana's sidecar, so the dashboard lives in Git rather than in Grafana's database. |
| SLO and burn-rate rules | A `PrometheusRule` defines the service's availability objective, records the error ratio over four windows, and raises multi-window burn-rate alerts. |
| Email alerting | Alertmanager routes the burn-rate alert to an email receiver. An in-cluster SMTP sink receives it, so the full delivery path is proven without any third-party credential in Git. |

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

## Logs

Application logs are aggregated so that a failing request can be read as a log line,
not only counted as a metric. Loki stores the logs and a Grafana Alloy agent collects
them. Alloy runs as a DaemonSet, discovers the pods on its node, tails each one's log
file under `/var/log/pods`, and ships the lines to Loki with the namespace, pod,
container and app labels attached, so a query can be scoped to a single workload.

Both are delivered through GitOps as child Applications in a `logging` namespace, and
Loki is registered as a second Grafana data source alongside Prometheus. A query for
the sample app's logs is then simply:

```
{namespace="sample-app"}
```

Loki and Alloy run in a single-replica, filesystem-backed configuration suited to a
single-node cluster; the same manifests scale to a replicated, object-store-backed
deployment by changing values alone.

## Dashboards and service level objectives

A dashboard for the sample app is delivered as code. It is a ConfigMap carrying the
dashboard JSON and a label that Grafana's sidecar watches, so Grafana imports it on
sync; the dashboard is versioned in Git and survives a Grafana restart. It has four
panels: current availability, request rate by response code, error-budget burn rate,
and the live log stream from Loki, so the metrics and logs for the service sit on one
screen.

The service's objective is stated as code in the same way. A `PrometheusRule` sets an
availability objective of 99 per cent on the main request path, records the ratio of
5xx responses to all responses over four windows (five minutes, thirty minutes, one
hour and six hours), and raises two alerts on those recordings:

- A fast burn alert, severity critical, when the one-hour and five-minute error ratios are both above roughly fourteen times the budget, sustained for two minutes.
- A slow burn alert, severity warning, when the six-hour and thirty-minute ratios are both above six times the budget, sustained for fifteen minutes.

Pairing a long and a short window on each alert is the multi-window, multi-burn-rate
pattern from site reliability engineering practice: the long window establishes that
the budget is genuinely being spent, and the short window confirms the problem is
still live, so a transient blip does not raise an alert and a resolved one stops
alerting quickly.

Both alerts carry a label identifying the objective, and Alertmanager routes on that
label to an email receiver. Delivery is proven with an in-cluster SMTP sink
(Mailpit), which receives the mail on a cluster-internal address and shows it in a
web inbox. No mailbox credential is held, so nothing sensitive is committed to Git,
and the receiver can be pointed at a production SMTP relay by changing one address.

## Demonstration C: an incident from fault to recovery

The three gate demonstrations above each prove one control. This demonstration
exercises the whole observability chain at once. A fault was injected into the running
sample app, and it surfaced on every observability surface in turn before GitOps
restored the service.

The injection set the app to return 500 on its main path. Within a minute the metrics
showed it, and the chain followed:

- The dashboard's availability panel fell to zero, its request-rate panel showed the 200 series handing over to the 500 series, its burn-rate panel climbed, and its log panel streamed the 500 lines from Loki, all in one view. This is captured in `images/dashboard-incident.png`.
- The fast burn-rate alert crossed its threshold and fired as critical, and Alertmanager delivered the email to the inbox. Its body carried the plain-language annotation: the 5xx ratio on the user path is above fourteen times the one per cent budget, and at that rate the thirty-day error budget is exhausted in about two days. The email is in `images/alert-email-firing.png`.
- As the error period lengthened, the slow burn-rate alert also crossed its longer windows and fired as a warning, showing both tiers of the alerting design working together. It is in `images/alert-email-slow-firing.png`.

Recovery was carried out by handing control back to GitOps rather than by patching
the cluster. The injection had been made out of band so that Git, the source of
truth, stayed clean; re-enabling automated sync on the app-of-apps root let ArgoCD
reconcile the app back to its healthy definition. A detail worth recording is that
the recovery was itself progressive: healing the fault produced a new revision, which
Argo Rollouts brought in through the canary strategy and its analysis gate rather
than replacing every pod at once. Once the rollout promoted to the healthy revision,
availability climbed back and the fast alert cleared, and Alertmanager delivered a
resolved email, in `images/alert-email-resolved.png`, closing the incident.

Together these show a single incident seen through metrics, logs and alerts, and
resolved through GitOps with no change made to the source of truth.

## Security properties

Carried over from Phases 3 and 4 unchanged, since only the analysis provider differs:

- The pod runs as a numeric non-root user with a read-only root filesystem, no privilege escalation and all Linux capabilities dropped.
- The image is pulled from the private registry through the least-privilege pull secret; no credential is committed to Git.
- The rollout and the observability stack are delivered by ArgoCD from Git; no step holds cluster credentials.
- The alert delivery path holds no mailbox credential: the SMTP sink accepts unauthenticated mail on the cluster network only, so nothing sensitive is committed to Git.

## Scope

Proven: a metrics stack delivered through GitOps; a canary gate that queries a real
success-rate metric and produces all three of its outcomes, promote on healthy, abort
on failing, and pause on unmeasurable, with no human action; log aggregation into
Loki with per-workload labels; a service dashboard and a set of service level
objective and burn-rate rules delivered as code; and a burn-rate alert routed to
email and received end to end. A single incident was then followed from injection,
through metrics, logs and alerts, to a GitOps-driven recovery.

The alert is delivered to email rather than to a chat channel, and the email is
received by an in-cluster sink; pointing the receiver at a production SMTP relay or a
chat integration is a configuration change, not a design change. Loki and Alloy run
in a single-node configuration; a multi-node, object-store-backed deployment is a
values change.

## Reproducing

The cluster, the stack installs, all three demonstrations, the end-to-end incident
and the problems met along the way are recorded in [`lab-notes.md`](lab-notes.md).
