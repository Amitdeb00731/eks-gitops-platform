# Evidence: Phase 4, progressive delivery and automated rollback (Argo Rollouts)

Guide: [docs/04-progressive-delivery.md](../../docs/04-progressive-delivery.md).

Phase 4 adds progressive delivery to the platform. The sample app is released as an
Argo Rollouts canary rather than a plain Deployment: a new revision is shifted to a
fraction of the pods first, checked, and only then promoted to the rest, and a
revision that cannot become healthy is withdrawn automatically with no human
action. It is delivered the same way as everything else, as a child Application
under the ArgoCD app-of-apps root, so a canary is started by a commit and the whole
rollout is reconciled from Git.

This was proven on the same local single-node cluster as Phase 3 on 2026-11-19.
The key terminal outputs are reproduced below and the dashboard screenshots are
under `images/`.

## What is delivered

| Element | What it does |
| --- | --- |
| Rollout, canary strategy | Replaces the Deployment. The steps are 25, 50 and 75 per cent with a 20 second pause at each, then full promotion. |
| Analysis gate | After the first step, an `AnalysisTemplate` runs before the rollout may pass 25 per cent. The new revision is promoted only if the analysis succeeds. |
| canary and stable Services | Argo Rollouts manages the two Services' selectors, so the analysis queries only the new revision. |
| Health-based analysis | The gate runs a short Job that calls the canary's health endpoint three times. It is a self-contained stand-in; Phase 5 replaces it with a Prometheus query on the canary's real success rate and latency. The Rollout does not change, only the analysis provider does. |
| Progress-deadline guard | `progressDeadlineSeconds` with `progressDeadlineAbort`, so a revision that cannot become healthy within the window is aborted automatically and all traffic returns to the last good revision. |
| Pinned image | The Rollout runs a known-good tag, so the demonstration is independent of the CI promote loop that drives the Phase 3 Deployment. A canary is triggered by changing the rollout's version in Git. |

## Demonstration 1: a healthy canary promotes

The app version was bumped in Git (`APP_VERSION` from v1 to v2) and merged. ArgoCD
synced the new revision and Argo Rollouts released it as a canary. The analysis ran
three health checks against the canary Service, all succeeded, and the rollout
promoted through every step to 100 per cent, scaling the old revision down.

```
Status:          ✔ Healthy
Strategy:        Canary
  Step:          7/7
  SetWeight:     100
  ActualWeight:  100

├──# revision:2
│  ├──⧉ sample-app-rollout-56d7776446     ReplicaSet    ✔ Healthy     stable
│  └──α sample-app-rollout-56d7776446-2-2  AnalysisRun   ✔ Successful  ✔ 3
│     ├──⊞ ...canary-healthz.1             Job           ✔ Successful
│     ├──⊞ ...canary-healthz.2             Job           ✔ Successful
│     └──⊞ ...canary-healthz.3             Job           ✔ Successful
└──# revision:1
   └──⧉ sample-app-rollout-66cfcc678f      ReplicaSet    • ScaledDown
```

The healthy canary is shown in `images/canary-healthy.png`.

## Demonstration 2: a bad version is rolled back automatically

The rollout was then pointed at a non-existent image tag in Git and merged. The
canary pod for the new revision could never pull its image, so the revision could
not become healthy. Argo Rollouts held it at the first step and, when it failed to
progress within the deadline, aborted it on its own: the canary scaled back to
zero and the stable revision kept serving throughout. No human action was taken.

```
Status:          ✖ Degraded
Message:         RolloutAborted: Rollout aborted update to revision 3: ReplicaSet
                 "sample-app-rollout-655cf94674" has timed out progressing.
Strategy:        Canary
  Step:          0/7
  SetWeight:     0
  ActualWeight:  0
Images:          ...sample-app:d991fbb0 (stable)
Replicas:
  Desired: 4   Current: 4   Ready: 4   Available: 4

├──# revision:3
│  └──⧉ sample-app-rollout-655cf94674   ReplicaSet   • ScaledDown  canary
├──# revision:2
│  ├──⧉ sample-app-rollout-56d7776446   ReplicaSet   ✔ Healthy     stable  (4/4 Running)
```

The known-good image was then restored through Git and the rollout returned to
Healthy, 100 per cent on the pinned image. The aborted rollout is shown in
`images/rollback-aborted.png`.

Note on the trigger. This app's health endpoint is static and is also its readiness
probe, so a canary that becomes ready cannot be made to fail the health analysis
without a purpose-built broken image. The realistic failure shown here is a
revision that cannot become healthy at all, which the progress-deadline guard
withdraws automatically. The analysis gate's own failure path, a canary that serves
but breaches a metric, is demonstrated in Phase 5, once Prometheus is in the cluster
and the gate queries a real success-rate metric.

## Security properties

Carried over from Phase 3 unchanged, since only the delivery mechanism differs:

- The pod runs as a numeric non-root user with a read-only root filesystem, no privilege escalation and all Linux capabilities dropped.
- The image is pulled from the private registry through the least-privilege `read_registry` pull secret; no credential is committed to Git.
- The rollout is delivered by ArgoCD from Git; no step holds cluster credentials.

## Scope

Proven: a canary promoting through its steps behind a passing analysis gate, and a
bad revision rolled back automatically with no human action.

Deferred to Phase 5: the analysis queries Prometheus for the canary's real success
rate and latency, in place of the health stand-in. The blue-green variant in the
guide was not demonstrated; the canary strategy is the one the platform uses.

## Reproducing

The cluster, the install steps and both demonstrations are recorded in
[`lab-notes.md`](lab-notes.md).
