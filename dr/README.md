# Disaster recovery

Backup and restore for the platform, with a rehearsed and timed restore drill.

- `runbook.md`: the objectives (RTO/RPO), the standing backup schedule, the restore
  procedure and the production database design. This is the operational document.
- `backup-store.yaml`: the in-cluster S3-compatible backup store used in the lab
  (LocalStack, pinned to the pre-licence community build so no cloud account or
  credential is needed). In production this is replaced by a durable, versioned,
  cross-region S3 bucket.

Velero is installed into the cluster pointing at the backup store; the install
command and the proven drill are recorded in `../evidence/phase8/`.

The application is stateless, so there is no in-cluster database to back up; the
database side of disaster recovery is documented in the runbook as the production
step.
