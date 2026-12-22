# Phase 5 lab notes: observability and a real canary gate

These notes record how the metrics stack, the Prometheus-driven canary gate, the
logging and alerting stack and the end-to-end incident were demonstrated on the same
local single-node cluster as Phases 3 and 4, and the real defects met along the way.

## Environment

- Windows laptop, WSL2 with an Ubuntu distribution, Docker Engine inside WSL2 (not Docker Desktop).
- The `kind` cluster from Phase 3, still running; `kubectl` and the `kubectl-argo-rollouts` plugin.
- The repository is worked on from Git Bash on the Windows side; the cluster is driven from the WSL2 side.

## Stage 1: the metrics stack

The kube-prometheus-stack chart (Prometheus, Grafana, Alertmanager, kube-state-metrics,
node-exporter) is delivered as an ArgoCD child Application in the `monitoring`
namespace, under the app-of-apps root. Retention is short and the control-plane
scrape jobs are turned off, since a `kind` control plane does not expose them. The
PodMonitor and ServiceMonitor selectors are left open so any namespace's monitor is
picked up.

One gotcha: a changed Grafana memory limit would not reach the live Deployment under
server-side apply, because ArgoCD will not overwrite a field it does not own, and it
still reported the app as Synced. The fix is to delete the Deployment so ArgoCD
recreates it from the desired state.

## Stage 2: the gate, and the demonstrations

The sample app exposes `/metrics` with `sample_app_requests_total{path,code}`. An
`ERROR_RATE` environment value makes it return 500 on its main path while `/healthz`
and `/metrics` stay healthy, so a failing canary still becomes Ready and is still
scraped. A PodMonitor scrapes the rollout's pods every ten seconds and keeps the
`rollouts-pod-template-hash` label, which the analysis query uses to measure the
canary revision alone.

The canary needs live traffic for the gate to have data, so a simple load generator
runs against the rollout's root Service throughout:

```
kubectl -n sample-app run loadgen --image=curlimages/curl:8.11.1 --restart=Never -- \
  sh -c 'while true; do curl -s -o /dev/null http://sample-app-rollout/; sleep 0.1; done'
```

### Demonstration A, a healthy canary

1. Bump the app version in `kubernetes/rollouts/rollout.yaml`, commit, and merge to `main`.
2. Refresh the Application and watch: `kubectl argo rollouts get rollout sample-app-rollout -n sample-app --watch`.
3. The canary reaches 25 per cent, the analysis reads a success rate at or above the threshold on every sample, and the rollout promotes through 50, 75 and 100 per cent. The old revision scales down.

### Demonstration B, a failing canary

1. Add `ERROR_RATE: "1"` to the rollout's app environment and bump the version, in one commit, and merge.
2. The canary pod becomes Ready, because its health and metrics endpoints are unaffected, and takes its share of traffic, all of which returns 500.
3. The analysis reads a success rate near zero, fails past its limit, and Argo Rollouts aborts the rollout: the canary scales to zero and the stable revision keeps serving.
4. Remove `ERROR_RATE` through Git; a clean revision promotes and the rollout returns to Healthy.

## Stage 3: logs

Loki and a Grafana Alloy agent are added as child Applications in a `logging`
namespace. Loki is deployed in its monolithic, filesystem-backed mode with a single
replica and no persistence, which suits a single-node cluster. Alloy runs as a
DaemonSet with access to the host log directory; its pipeline discovers the node's
pods, relabels each with its namespace, pod, container and app name, tails the pod
log files, stamps a cluster label, and writes to Loki's push endpoint. Loki is added
to Grafana as a second data source, so its logs are queryable beside the Prometheus
metrics.

Verification: `kubectl -n logging get pods,svc` shows Loki and the Alloy DaemonSet
Running and the Loki Service on its push and query port; a Grafana Explore query of
`{namespace="sample-app"}` returns the app's log lines with the expected labels
(`app`, `cluster`, `container`, `namespace`, `pod`).

## Stage 4: dashboard, objectives and email alerting

Three resources are added under `kubernetes/observability` and delivered by a single
child Application:

- A ConfigMap carrying the sample app dashboard JSON, labelled so Grafana's sidecar imports it. The dashboard has four panels: availability, request rate by code, error-budget burn rate, and the Loki log stream.
- A `PrometheusRule` that sets a 99 per cent availability objective, records the 5xx-to-all ratio on the main path over five-minute, thirty-minute, one-hour and six-hour windows, and raises a fast (critical) and a slow (warning) multi-window burn-rate alert. Both alerts carry a label naming the objective.
- A Mailpit deployment, an in-cluster SMTP sink with a web inbox, so alert delivery can be proven without an external mailbox.

Alertmanager is configured through the stack's values: a global SMTP smart host
pointing at the Mailpit service, and a route that matches the objective label and
sends to an email receiver with resolved notifications enabled. No secret is required,
because the sink accepts unauthenticated mail on the cluster network only.

Verification: `kubectl -n monitoring get prometheusrule sample-app-slo` shows the rule
present; the dashboard appears in Grafana under its title; `kubectl -n monitoring get
pods -l app.kubernetes.io/name=mailpit` shows the sink Running, and its inbox is
reached with a port-forward to its web port.

## Stage 5: an incident end to end

This exercises every observability surface with one fault.

1. Pause automated sync on the app-of-apps root, then on the child, so the injected fault is not immediately reconciled away (see the problems section). Keep the load generator running.
2. Inject the fault: set `ERROR_RATE` on the running rollout so its main path returns 500.
3. Watch it surface: the dashboard availability panel falls, the request-rate panel shows 200 giving way to 500, the burn-rate panel climbs, and the log panel streams 500 lines from Loki.
4. The fast burn-rate alert fires as critical and the email arrives in the Mailpit inbox; as the error period lengthens, the slow burn-rate alert also fires as a warning.
5. Recover by handing control back to GitOps: delete the load generator, re-enable automated sync on the root, and trigger a reconcile. The root heals the child's sync policy, the child heals the injected setting away, and the rollout brings in the clean revision through its canary and analysis gate.
6. Availability climbs back, the fast alert clears, and a resolved email arrives.

## Problems and resolutions

- **The first run of Demonstration B paused as Inconclusive instead of aborting.** Cause: Prometheus refreshes its PodMonitor targets roughly every thirty seconds, so the brand-new canary pod was not scraped for the first half minute. With a one-minute rate window and the original 15 second initial delay and single-sample inconclusive tolerance, the gate sampled twice during that warm-up, got an empty query both times, and terminated as Inconclusive before any data existed. It was not a real no-data condition; the data arrived moments later. A direct check of the canary confirmed it was serving 500s and that the errors were being counted and scraped:

  ```
  sample_app_requests_total{code="500",path="/"} 536
  sample_app_requests_total{code="200",path="/healthz"} 111
  ```

  Resolution: harden the analysis warm-up. The `AnalysisTemplate` now uses `initialDelay: 45s`, `count: 5` and `inconclusiveLimit: 2`, and the Rollout's `progressDeadlineSeconds` is widened to 180 so the success-rate gate, not the progress deadline, is what aborts. The never-fail-open behaviour is unchanged; a genuinely failing canary is now given long enough to be measured.

- **The Loki Application would not render until the scaled-out components were zeroed.** In its monolithic mode the chart still defaults its simple-scalable components to a non-zero replica count, and its own template validation then refuses to render, reporting more than zero replicas for both the monolithic and the scalable targets. Resolution: set the backend, read and write replica counts explicitly to zero in the Application's values, leaving only the single monolithic replica.

- **An out-of-band fault was reconciled away within minutes.** The fault is injected with an imperative change for the demonstration, not committed to Git, but the app-of-apps root owns the child Application's sync policy and re-enables self-heal on it within seconds, after which the child reverts the imperative change. Resolution: pause automated sync on the root first, then on the child, before injecting; recovery is simply re-enabling automated sync on the root, which cascades back to a healthy state. The source of truth in Git is never touched.

- **The availability panel appeared stuck after recovery.** After the service had recovered, the dashboard's availability stat continued to read its incident-time value of about 83 per cent. The cause was the dashboard's time range being set to a fixed clock window from the incident; a stat panel shows the last value within its range, so it stayed pinned to that moment. Resolution: set the time range to a relative window, which re-queries to the present. The resolved email, which Alertmanager only sends once the error ratio is back under the threshold, had already confirmed the true recovery independently of the dashboard.

## Verification

- Demonstration A and the recovery: `kubectl argo rollouts get rollout sample-app-rollout -n sample-app` shows the new revision stable, its AnalysisRun Successful across all five samples, and the rollout at step 7/7, 100 per cent.
- Demonstration B: the same command shows `Degraded` with `RolloutAborted ... Metric "success-rate" assessed Failed due to failed (2) > failureLimit (1)`, the canary revision scaled to zero, and the stable revision at 4/4 throughout.
- The rollout history shows all three gate outcomes together: an Inconclusive revision that paused, a Failed revision that aborted, and a Successful revision that promoted.
- Logs: a Grafana Explore query of `{namespace="sample-app"}` returns the app's log lines with their Kubernetes labels.
- Alerting: during the end-to-end incident the firing, slow-burn and resolved emails arrive in the Mailpit inbox, each carrying the objective label; the screenshots are under `images/`.

## Teardown

The cluster is local and disposable (`kind delete cluster --name gitops`). The
metrics stack, the logging and alerting stack, the Argo Rollouts controller and their
custom resources are removed with the cluster. The GitLab deploy tokens should be
revoked when the demonstration is no longer needed.
