# Phase 8: disaster recovery

## Goal

Prove the platform can survive the loss of its workload and be recovered within a
defined time and to a defined point. Back up the cluster state, rehearse a restore,
measure it against an RTO and RPO, and write the runbook that an on-call engineer
would follow.

## Objectives

| Objective | Target |
| --- | --- |
| RTO (namespace restore) | within 15 minutes |
| RPO (cluster state) | 1 hour (the backup schedule interval) |

The application is stateless, so the data RPO that matters in production is the
database's, covered by database snapshots below.

## Design

**Cluster state** is backed up with Velero to an S3-compatible object store. In
production this is a real S3 bucket with versioning and cross-region replication, so
the backups survive a Region loss. In the lab the store is in-cluster LocalStack
pinned to a pre-licence community build, which serves S3 for free and needs no cloud
account or credential; the backup and restore path it exercises is identical.

**Database** (production) relies on the managed database's automated snapshots with
point-in-time recovery, plus cross-region snapshot copy. The lab application has no
database, so this is documented as the production step rather than built.

Backups run on a schedule so the recovery point is bounded:

```
velero schedule create sample-app-hourly \
  --schedule="0 * * * *" \
  --include-namespaces sample-app \
  --ttl 168h0m0s
```

## As built (lab)

Velero v1.15.2 with the AWS provider plugin was installed into the kind cluster
pointing at the LocalStack endpoint. A backup of the `sample-app` namespace completed
and the backup location reported `Available`.

The restore drill paused ArgoCD first (root and both child apps), so GitOps
self-heal could not mask the recovery, then deleted the `sample-app` namespace to
simulate total loss and restored it from the backup. The restore completed with 37
of 37 objects restored in about four seconds; the Deployment, the Argo Rollout and
all four Services came back, with ArgoCD paused throughout. Control was then handed
back to GitOps, which reconciled the cluster to Git.

The full procedure, the standing backup schedule and the database restore design are
in `dr/runbook.md`.

## Evidence

See `evidence/phase8/` for the result and the commands run:

- `README.md`: what was proven, the objectives and the honest scope.
- `lab-notes.md`: the backup-store setup, the backup, the timed restore drill and the
  problems met (the MinIO image withdrawal, the LocalStack licensing change, the
  cosmetic CLI DNS warning).

## Finding

A backup is only as good as a rehearsed restore. Pausing GitOps before the drill was
essential: without it, ArgoCD would have recreated the namespace on its own and the
test would have proved nothing about the backup. The measured RTO (seconds for a
namespace of this size) is well inside the 15-minute objective; the RPO is set by the
backup schedule.

## Control

Scheduled, retained backups of the application namespace to a durable, versioned,
cross-region object store; a rehearsed and timed restore procedure in the runbook;
database point-in-time recovery and cross-region snapshot copy as the production data
control. Backup and database credentials are supplied out of band, never committed.
