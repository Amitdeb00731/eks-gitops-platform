# Production delivery and incident drill

A single end-to-end validation of the platform run as a live system on 29 December 2026.
It exercises the Phase 4 progressive-delivery gate and the Phase 5 observability and alerting
stack together, driving every change through Git so that the delivery path, the deploy-time
safety net and the run-time safety net are all demonstrated on real traffic rather than
asserted.

## Environment

- Kubernetes: local kind cluster (`gitops`), four application replicas.
- Delivery: GitLab as the source of truth, ArgoCD (app-of-apps) reconciling the cluster to Git,
  Argo Rollouts managing the canary.
- Observability: kube-prometheus-stack (Prometheus, Grafana, Alertmanager), Loki and Alloy for
  logs, an in-cluster Mailpit SMTP sink receiving Alertmanager email.
- Workload: the sample service, which reports its version on `/`, serves a readiness probe on
  `/healthz`, exposes Prometheus metrics on `/metrics`, and can inject a configurable error rate
  on `/` through the `ERROR_RATE` environment value.
- Load: a constant in-cluster client generating request traffic so the canary analysis and the
  SLO rules always have a live signal to measure.

Each change below was made by editing a manifest, committing with a signed commit, and pushing to
the GitLab default branch. No `kubectl apply` was used to deliver application changes; the only
imperative commands were the deliberate fault injection and its recovery in scenario 4, which are
out-of-band by design so that Git remains the source of truth.

## Scenario 1: a good change ships

Bumped the application version from `v5` to `v6` in `kubernetes/rollouts/rollout.yaml` and pushed.
ArgoCD synced the change and Argo Rollouts released it as a canary at 25 per cent. The
`canary-success-rate` analysis queried the new revision's real success rate in Prometheus and
passed all five measurements, after which the rollout promoted through 50, 75 and 100 per cent and
the previous revision scaled down.

Result: healthy change delivered automatically from a single push, revision promoted to stable.
Evidence: `images/01-good-change-promoted.png`.

## Scenario 2: a broken change is caught by the deploy gate

Shipped a change to `v7` that also set `ERROR_RATE` to `1`, so the new revision answered every `/`
request with a 500 while still passing its `/healthz` readiness probe. The canary became Ready and
reached the analysis gate, which measured its success rate at approximately zero. After the second
below-threshold sample the rollout aborted:

```
Status:  Degraded
Message: RolloutAborted: ... Metric "success-rate" assessed Failed due to failed (2) > failureLimit (1)
```

All four pods remained on the healthy `v6` stable revision throughout, availability stayed at four
of four, and no human action was taken. No meaningful share of traffic ever reached the broken
revision.

Result: bad change caught and rolled back automatically before promotion.
Evidence: `images/02-broken-change-aborted.png`.

## Scenario 3: the fix ships

Removed `ERROR_RATE`, keeping `v7`, and pushed. The clean `v7` canary served healthy, passed the
analysis five of five, and promoted to 100 per cent. The running service then reported `version v7`
on every request.

Result: the corrected change delivered through the same path, service on the new version.
Evidence: `images/03-fix-promoted.png`.

## Scenario 4: a fault reaches production and the run-time safety net catches it

To exercise the second safety net, a sustained fault was forced past the canary gate to simulate a
regression that reaches production by another route. ArgoCD auto-sync was paused, `ERROR_RATE` was
injected onto the live rollout, and the revision was promoted to 100 per cent with `--full`,
bypassing the analysis. The deploy layer reported the rollout `Healthy` because the pods still
passed their readiness probe; only the service metric knew the truth.

With every request now failing, the multi-window burn-rate rule tripped. `SampleAppErrorBudgetBurnFast`
fired at `critical` severity and Alertmanager delivered an email to Mailpit:

> Over both the last hour and the last five minutes, the 5xx ratio on the user path is above 14.4
> times the 1 per cent budget. At this rate the 30-day error budget is exhausted in about two days.

The Grafana "Sample App SLO" dashboard showed availability falling toward zero and the burn-rate
panels climbing.

Recovery was performed by handing control back to GitOps rather than by a manual fix: ArgoCD
auto-sync was re-enabled, it detected that the live rollout had drifted from the clean `v7` in Git,
reverted the injected value, and rolled the healthy version back to 100 per cent. Service returned
to `version v7`, availability recovered, and the fast-burn alert cleared with a `[RESOLVED]` email.

Result: a fault invisible to the deploy layer was caught on a service-level metric, paged by email,
and resolved by returning control to Git.
Evidence: `images/04-incident-alert-firing.png`, `images/05-incident-dashboard.png`,
`images/06-incident-recovered.png`, `images/07-incident-alert-resolved.png`.

## What this demonstrates

- Delivery, rollback and recovery are all driven from Git as the single control surface.
- A deploy-time gate (the Prometheus canary analysis) stops a bad change before it is promoted.
- A run-time gate (the multi-window SLO burn-rate alert) catches a fault that reaches production by
  another path, and routes it to a human by email.
- The two gates operate in the correct order: in scenario 2 the canary gate caught the fault
  quickly enough that no alert was needed, while scenario 4 confirmed the alert fires when a fault
  does reach production.

## Scope and honesty

This run was performed on a local kind cluster, which stands in for the Phase 1 to 2 AWS EKS
foundation that was brought up and torn down earlier in the build. The alert was delivered to an
in-cluster Mailpit sink rather than to a paging provider; the routing, payload and timing are those
a real receiver would see. The injected fault in scenario 4 is a controlled, out-of-band action
used only to exercise the run-time alert; it is never committed to Git, and recovery is the act of
returning control to Git.
