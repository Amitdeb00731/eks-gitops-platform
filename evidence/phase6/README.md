# Phase 6 evidence: secrets management

Phase 6 proves a bank-grade secret pull path: no secret in Git, none baked into
an image, and none held as a standing AWS key. The secret lives in AWS Secrets
Manager, encrypted with a dedicated customer-managed KMS key. The External
Secrets operator reads it at run time by assuming a scoped IRSA role through the
EKS cluster OIDC provider, writes it into a Kubernetes Secret, and re-syncs it on
a one minute interval. A consumer workload reads the value only by reference.

The GitOps lab runs on a local kind cluster, which has no AWS OIDC provider, so
this phase was built on a brief EKS bring-up (the Phase 2 pattern) and torn down
the same day. The runbook is `docs/06-secrets.md`.

## What was proven, live

- **Scoped, keyless access.** The operator holds no AWS credential. It assumes
  `dev-external-secrets-sample-app`, an IRSA role whose trust is pinned to the
  `sample-app:secrets-sa` service account and whose policy allows
  `GetSecretValue` and `DescribeSecret` on one secret ARN and `kms:Decrypt` on one
  key, via the Secrets Manager service only.
- **Pull path end to end.** The `ExternalSecret` reported `SecretSynced` with
  `Ready: True`, and the synced Kubernetes Secret held the value put into Secrets
  Manager out of band. The secret is encrypted at rest with the dedicated KMS CMK
  (`arn:aws:kms:eu-north-1:...:key/917c02c6-...`).
- **Read by reference.** The consumer deployment sources `DATABASE_URL` from the
  synced Secret with `secretKeyRef`. It logs only the length, never the value, and
  the value is present only in the running container's environment.
- **Rotation.** A new value put into Secrets Manager was re-synced by the operator
  within the refresh interval; the `ExternalSecret` recorded an `Updated` event and
  the consumer picked up the new value after a restart. Nothing in Git changed and
  no image was rebuilt.

## Honest scope

- Rotation here is the operator's refresh-and-resync path driven by a manual value
  change, not AWS-native scheduled rotation. For a production database credential
  the next step is Secrets Manager managed rotation (an `aws_secretsmanager_secret_rotation`
  resource with the RDS rotation Lambda); the operator re-syncs the rotated value
  the same way. `RotationEnabled` is therefore `null` on the secret, as expected.
- The value used is an obvious throwaway string. There is no real database; the
  point proven is that no credential appears in Git, state or image.

## Controls demonstrated

| Control | How |
| --- | --- |
| No secret in source | Secret value set out of band with `put-secret-value`; `git grep` and the Phase 3 secret-scan gate stay clean |
| Least privilege | Customer-managed IAM policy scoped to one secret ARN and one KMS key; IRSA trust pinned to one service account |
| Encryption at rest | Dedicated customer-managed KMS key with rotation enabled, used for the secret |
| Short-lived credentials | IRSA federates a web identity token; the operator holds no static AWS key |
| Rotation | Value changed at source and re-synced to the cluster with no redeploy |

## Files

- `lab-notes.md` for the chronological run, including the two Terraform fixes made
  on first bring-up.
- Terraform: `terraform/envs/dev/secrets.tf`, `terraform/envs/dev/outputs.tf`.
- Manifests: `kubernetes/secrets/`.
