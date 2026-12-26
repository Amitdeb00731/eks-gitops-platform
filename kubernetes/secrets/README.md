# Secrets (Phase 6)

AWS Secrets Manager pulled into the cluster by the External Secrets operator
through a scoped IRSA role. See `docs/06-secrets.md` for the full runbook.

These manifests are applied directly on the brief EKS cluster, not through the
kind ArgoCD, because IRSA needs the EKS OIDC provider. Apply order: install the
operator with Helm, then `serviceaccount.yaml` (with the role ARN from
`terraform -chdir=terraform/envs/dev output -raw external_secrets_role_arn`),
then `secretstore.yaml`, then `externalsecret.yaml`, then `consumer.yaml` once
the ExternalSecret reports `SecretSynced`.

If your External Secrets version predates the `external-secrets.io/v1` API,
change the `apiVersion` in `secretstore.yaml` and `externalsecret.yaml` to
`external-secrets.io/v1beta1`.
