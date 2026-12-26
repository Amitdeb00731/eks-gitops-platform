# Phase 8 lab notes: disaster recovery

Date: 2026-12-26. Cluster: kind (`kind-gitops`), single node, in WSL2. Backup tool:
Velero v1.15.2 with the AWS provider plugin v1.11.1. Backup store: in-cluster
LocalStack 3.8.1 serving S3 on `localstack.velero.svc:4566`.

## Backup store

LocalStack was deployed into the `velero` namespace from `dr/backup-store.yaml`,
pinned to `localstack/localstack:3.8.1` (the current LocalStack requires a paid
licence even for S3; 3.8.1 is the last community build that serves S3 free). The
bucket was created once:

```
awslocal s3 mb s3://velero
awslocal s3 ls          # -> velero
```

Velero credentials (`~/credentials-velero`, not committed) use `test`/`test`, which
LocalStack accepts. Velero was installed with:

```
velero install \
  --provider aws \
  --plugins velero/velero-plugin-for-aws:v1.11.1 \
  --bucket velero \
  --secret-file ~/credentials-velero \
  --use-volume-snapshots=false \
  --use-node-agent=false \
  --backup-location-config region=us-east-1,s3ForcePathStyle="true",s3Url=http://localstack.velero.svc:4566 \
  --namespace velero
```

`velero backup-location get` showed PHASE `Available`.

## Backup

```
velero backup create sample-app-backup --include-namespaces sample-app --wait
# Backup completed with status: Completed
```

## Restore drill

Baseline before the drill: namespace `sample-app` had the Phase 3 Deployment
(`sample-app`, 2/2), the Phase 4 Argo Rollout (4 pods) and four Services.

```
# pause ArgoCD so self-heal cannot mask the recovery
kubectl -n argocd patch application root --type merge -p '{"spec":{"syncPolicy":{"automated":null}}}'
kubectl -n argocd patch application sample-app --type merge -p '{"spec":{"syncPolicy":{"automated":null}}}'
kubectl -n argocd patch application sample-app-rollout --type merge -p '{"spec":{"syncPolicy":{"automated":null}}}'

# loss
kubectl delete namespace sample-app --wait=true   # -> namespace "sample-app" deleted
kubectl get ns sample-app                          # -> NotFound

# restore, timed
time velero restore create sample-app-restore --from-backup sample-app-backup --wait
# Restore completed with status: Completed
# real 0m3.864s
```

`velero restore describe sample-app-restore`: Phase Completed, 37 items to be
restored, 37 restored. `kubectl -n sample-app get deploy,svc,rollout,pods` showed the
Deployment, the Rollout (4 desired) and all four Services recreated; pods came up
within a few seconds. ArgoCD was still paused throughout, so the recovery was
Velero's alone.

Control was then handed back to GitOps:

```
kubectl -n argocd patch application root --type merge -p '{"spec":{"syncPolicy":{"automated":{"prune":true,"selfHeal":true}}}}'
kubectl -n argocd patch application sample-app --type merge -p '{"spec":{"syncPolicy":{"automated":{"prune":true,"selfHeal":true}}}}'
kubectl -n argocd patch application sample-app-rollout --type merge -p '{"spec":{"syncPolicy":{"automated":{"prune":true,"selfHeal":true}}}}'
```

## Problems met

- **MinIO was the first choice for the backup store and was abandoned.** The
  `minio/minio` image is no longer publicly pullable from Docker Hub (the registry
  returns "object not found" / UNAUTHORIZED); MinIO relocated its community images in
  2025. Pinned release tags still failed with ImagePullBackOff. Switched to
  LocalStack.
- **LocalStack `:latest` crash-looped (exit 55, licence error).** Current LocalStack
  requires `LOCALSTACK_AUTH_TOKEN` even for S3. Pinning to `3.8.1` (the last free
  community build serving S3) resolved it.
- **Velero CLI install needed no sudo.** Installed into `~/.local/bin` with
  `~/.local/bin` on PATH, avoiding a password prompt. The GitHub release asset was
  fetched by its direct download URL (the unauthenticated API call was rate-limited
  and returned empty).
- **Cosmetic "error getting warnings" on restore describe.** The Velero CLI runs in
  WSL2 and cannot resolve the in-cluster DNS name `localstack.velero.svc` to fetch
  the result log over a pre-signed URL. The restore itself completed; only the CLI's
  after-the-fact log fetch failed.

## App-of-apps pause

As in Phase 5 fault injection, pausing a child ArgoCD app alone is not enough: the
app-of-apps root owns the child's sync policy and re-enables self-heal within
seconds. The root is paused first, then the children. Re-enabling the root
reconciles the children back to their Git state.
