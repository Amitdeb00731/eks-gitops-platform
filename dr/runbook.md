# Disaster recovery runbook

How the platform and its data are backed up and restored, with the objectives the
recovery is tested against. The cluster backup is rehearsed on the local kind
cluster with Velero; the database design is the production step.

## Objectives

| Objective | Target | Rehearsed result |
| --- | --- | --- |
| RTO (namespace restore) | within 15 minutes | about 4 seconds to recreate 37 objects, pods Ready within a further few seconds |
| RPO (cluster state) | 1 hour | set by the backup schedule interval (hourly below); the drill used an on-demand backup |

The application is stateless (no in-cluster database), so the RPO that matters for
data is the database's, covered under "Database" below.

## What is backed up

- **Cluster objects** with Velero: the `sample-app` namespace and everything in it
  (Deployment, Argo Rollout, Services, config). Backups are stored in an S3 bucket.
  On the local lab the bucket is served by in-cluster LocalStack; in production it
  is a real S3 bucket with versioning and cross-region replication.
- **Database** (production): the managed database's automated snapshots with
  point-in-time recovery, plus cross-region snapshot copy so a Region loss does not
  lose the data.

## Backup (standing control)

A scheduled Velero backup of the application namespace, hourly, retained 7 days:

```
velero schedule create sample-app-hourly \
  --schedule="0 * * * *" \
  --include-namespaces sample-app \
  --ttl 168h0m0s
```

On-demand backup (used in the drill):

```
velero backup create sample-app-backup --include-namespaces sample-app --wait
```

## Restore drill (rehearsed)

Recovery must be Velero's doing, so ArgoCD is paused first; otherwise its self-heal
would recreate the namespace and mask whether the backup actually works.

```
# 1. pause ArgoCD (root owns the children's sync policy, so pause it too)
kubectl -n argocd patch application root --type merge -p '{"spec":{"syncPolicy":{"automated":null}}}'
kubectl -n argocd patch application sample-app --type merge -p '{"spec":{"syncPolicy":{"automated":null}}}'
kubectl -n argocd patch application sample-app-rollout --type merge -p '{"spec":{"syncPolicy":{"automated":null}}}'

# 2. loss: delete the namespace
kubectl delete namespace sample-app --wait=true

# 3. restore from the latest backup, timed
time velero restore create sample-app-restore --from-backup sample-app-backup --wait

# 4. verify
kubectl -n sample-app get deploy,svc,rollout,pods

# 5. hand control back to GitOps
kubectl -n argocd patch application root --type merge -p '{"spec":{"syncPolicy":{"automated":{"prune":true,"selfHeal":true}}}}'
kubectl -n argocd patch application sample-app --type merge -p '{"spec":{"syncPolicy":{"automated":{"prune":true,"selfHeal":true}}}}'
kubectl -n argocd patch application sample-app-rollout --type merge -p '{"spec":{"syncPolicy":{"automated":{"prune":true,"selfHeal":true}}}}'
```

## Database restore (production design)

1. Restore the database from its most recent automated snapshot (or a point in time
   within the retention window) in the primary Region, or from the cross-region copy
   if the primary Region is lost.
2. Point the application at the restored endpoint (the endpoint is delivered through
   the Phase 6 secret path, so only the secret value changes, not the manifests).
3. Confirm the application is serving, then resume normal operations.

## Roles

- On-call engineer: declares the incident, runs the restore, confirms service.
- Platform owner: approves a Region failover and any data-loss trade-off against the
  RPO.
- GitOps stays the source of truth: once the namespace is restored, ArgoCD is
  re-enabled and reconciles the cluster back to Git.

## Notes

- The local lab's LocalStack store is ephemeral (emptyDir), sufficient to prove the
  restore. Production uses a durable, versioned, cross-region S3 bucket.
- Velero credentials and any database credentials are never committed; they are
  supplied out of band (the backup store secret, and the Phase 6 secret path for the
  database).
