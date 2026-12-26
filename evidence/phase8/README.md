# Phase 8 evidence: disaster recovery

This phase backs up the platform and proves it can be restored, measured against a
recovery-time and recovery-point objective.

## What was proven

- **Backup.** Velero was installed into the kind cluster with an S3-compatible
  backup store (in-cluster LocalStack, pinned to the pre-licence community build so
  the lab needs no cloud account or credential). A backup of the `sample-app`
  namespace completed: `velero backup create sample-app-backup --include-namespaces
  sample-app --wait` returned `Phase: Completed`, and the backup location reported
  `Available`.

- **Restore drill.** ArgoCD auto-sync was paused (root and the two child apps) so
  the recovery could not be masked by GitOps self-heal. The `sample-app` namespace
  was then deleted to simulate total loss, confirmed gone, and restored from the
  backup:

  ```
  velero restore create sample-app-restore --from-backup sample-app-backup --wait
  ```

  The restore completed with 37 of 37 items restored. The Velero server timestamps
  (Started 13:06:07, Completed 13:06:11) show the objects were rebuilt in about four
  seconds; the pods became Ready within a few further seconds. The Deployment, the
  Argo Rollout and all four Services came back. ArgoCD was then re-enabled and
  reconciled the cluster back to Git.

## Objectives and result

| Objective | Target | Result |
| --- | --- | --- |
| RTO (namespace restore) | within 15 minutes | about 4 seconds for the objects, Ready within a further few seconds |
| RPO (cluster state) | 1 hour | set by the backup schedule interval |

## Scope and honesty

- The application is stateless, so there is no in-cluster database to back up. The
  database side of disaster recovery (automated snapshots, point-in-time recovery and
  cross-region snapshot copy) is documented in the runbook as the production step,
  not built in the lab.
- The lab backup store is in-cluster LocalStack with ephemeral storage, which is
  enough to prove the backup and restore path end to end. Production uses a durable,
  versioned S3 bucket with cross-region replication.
- No credentials are committed. The Velero backup-store secret and any database
  credentials are supplied out of band.

See `dr/runbook.md` for the standing backup schedule, the restore procedure and the
database design, and `lab-notes.md` for the commands run and the problems met.
