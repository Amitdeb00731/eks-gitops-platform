# Phase 4 lab notes: progressive delivery with Argo Rollouts

These notes record how the canary and the automated rollback were demonstrated on
the same local single-node cluster as Phase 3, and the problems met along the way.

## Environment

- Windows laptop, WSL2 with an Ubuntu distribution, Docker Engine inside WSL2 (not Docker Desktop).
- The `kind` cluster from Phase 3, still running.
- `kubectl`, the `kubectl-argo-rollouts` plugin, and the Argo Rollouts controller.

## Installing the controller

The `kubectl-argo-rollouts` plugin is the client only. The controller and its
custom resources are a separate cluster add-on, installed much as ArgoCD itself was.
Create the namespace first, because the upstream manifest does not, then apply it
server-side (which avoids a CRD annotation size limit, see the problems below):

```
kubectl create namespace argo-rollouts
kubectl apply --server-side --force-conflicts -n argo-rollouts \
  -f https://github.com/argoproj/argo-rollouts/releases/download/v1.10.2/install.yaml
```

## Demonstration 1: a healthy canary

1. Bump `APP_VERSION` from v1 to v2 in `kubernetes/rollouts/rollout.yaml`, commit, and merge to `main`.
2. Refresh the Application and watch the rollout: `kubectl argo rollouts get rollout sample-app-rollout -n sample-app --watch`.
3. The canary reaches 25 per cent, the analysis runs three health checks, all succeed, and the rollout promotes through 50, 75 and 100 per cent. The old revision scales down.

## Demonstration 2: automated rollback

1. Add `progressDeadlineSeconds: 60` and `progressDeadlineAbort: true` to the Rollout, and point the image at a non-existent tag, in one commit, and merge.
2. The canary pod for the new revision cannot pull its image and never becomes ready, so the rollout cannot progress. After the deadline Argo Rollouts aborts it automatically: the canary scales to zero and the stable revision keeps serving.
3. Restore the pinned good tag through Git; the rollout returns to Healthy.

## Problems and resolutions

- **Plain `kubectl apply` of the Rollouts manifest failed on two CRDs** with `metadata.annotations: Too long: may not be more than 262144 bytes`. Cause: `kubectl apply` stores the whole manifest in a last-applied annotation, and the `rollouts` and `analysisruns` CRDs exceed the 256KB annotation limit. Resolution: apply server-side (`--server-side --force-conflicts`), which does not use that annotation.

- **ArgoCD could not create the Rollout after the CRDs were installed**, reporting `Rollout.argoproj.io "" not found` and parking auto-sync after five retries. Cause: the application controller had cached its list of cluster API types before the Rollout CRD existed. Resolution: restart the ArgoCD repo-server and application controller so they rediscover the API, then trigger one sync by hand:

  ```
  kubectl -n argocd rollout restart deploy/argocd-repo-server statefulset/argocd-application-controller
  kubectl -n argocd patch application sample-app-rollout --type merge \
    -p '{"operation":{"initiatedBy":{"username":"admin"},"sync":{}}}'
  ```

## Verification

- Demonstration 1: `kubectl argo rollouts get rollout sample-app-rollout -n sample-app` shows the new revision stable, the AnalysisRun Successful with three successful Jobs, and the rollout at step 7/7, 100 per cent.
- Demonstration 2: the same command shows `Degraded` with `RolloutAborted`, the canary revision scaled to zero, and the stable revision at 4/4 throughout.
- After restoring the good tag, the rollout returns to Healthy at 100 per cent on the pinned image.

## Teardown

The cluster is local and disposable (`kind delete cluster --name gitops`). The Argo
Rollouts controller and its CRDs are removed with the cluster. The GitLab deploy
tokens should be revoked when the demonstration is no longer needed.
