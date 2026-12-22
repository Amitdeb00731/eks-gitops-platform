# Phase 5 lab notes: observability and a real canary gate

These notes record how the metrics stack and the Prometheus-driven canary gate were
demonstrated on the same local single-node cluster as Phases 3 and 4, and the one
real defect met along the way.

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

## Problems and resolutions

- **The first run of Demonstration B paused as Inconclusive instead of aborting.** Cause: Prometheus refreshes its PodMonitor targets roughly every thirty seconds, so the brand-new canary pod was not scraped for the first half minute. With a one-minute rate window and the original 15 second initial delay and single-sample inconclusive tolerance, the gate sampled twice during that warm-up, got an empty query both times, and terminated as Inconclusive before any data existed. It was not a real no-data condition; the data arrived moments later. A direct check of the canary confirmed it was serving 500s and that the errors were being counted and scraped:

  ```
  sample_app_requests_total{code="500",path="/"} 536
  sample_app_requests_total{code="200",path="/healthz"} 111
  ```

  Resolution: harden the analysis warm-up. The `AnalysisTemplate` now uses `initialDelay: 45s`, `count: 5` and `inconclusiveLimit: 2`, and the Rollout's `progressDeadlineSeconds` is widened to 180 so the success-rate gate, not the progress deadline, is what aborts. The never-fail-open behaviour is unchanged; a genuinely failing canary is now given long enough to be measured.

## Verification

- Demonstration A and the recovery: `kubectl argo rollouts get rollout sample-app-rollout -n sample-app` shows the new revision stable, its AnalysisRun Successful across all five samples, and the rollout at step 7/7, 100 per cent.
- Demonstration B: the same command shows `Degraded` with `RolloutAborted ... Metric "success-rate" assessed Failed due to failed (2) > failureLimit (1)`, the canary revision scaled to zero, and the stable revision at 4/4 throughout.
- The rollout history shows all three gate outcomes together: an Inconclusive revision that paused, a Failed revision that aborted, and a Successful revision that promoted.

## Teardown

The cluster is local and disposable (`kind delete cluster --name gitops`). The
metrics stack, the Argo Rollouts controller and their custom resources are removed
with the cluster. The GitLab deploy tokens should be revoked when the demonstration
is no longer needed.
