# --- Phase 6: secrets management (AWS Secrets Manager + External Secrets) ---
#
# The managed store and the pull-path identity. The secret's VALUE is never set
# here or anywhere in Git: Terraform creates the empty secret container, and the
# value is put in out of band with `aws secretsmanager put-secret-value` (see
# docs/06-secrets.md). A leaked manifest or state file therefore reveals no
# credential.
#
# A dedicated IRSA role lets only the External Secrets operator's service account
# read only this one secret, so the operator holds no standing AWS key and no
# access beyond what it needs.

# A customer-managed key for the secret, with rotation on, rather than the shared
# AWS-managed key. Doing secrets properly is the point of this phase.
resource "aws_kms_key" "secrets" {
  description             = "Encrypts the sample app secret in Secrets Manager."
  enable_key_rotation     = true
  deletion_window_in_days = 7

  tags = {
    tier = "secret"
  }
}

resource "aws_kms_alias" "secrets" {
  name          = "alias/${var.environment}-sample-app-secrets"
  target_key_id = aws_kms_key.secrets.key_id
}

resource "aws_secretsmanager_secret" "app_db" {
  name       = "eks-gitops/${var.environment}/sample-app/db-url"
  description = "Sample app database URL. Value set out of band, never in Git."
  kms_key_id = aws_kms_key.secrets.arn

  # A lab secret, so delete immediately on destroy rather than holding a recovery
  # window that would block the same name being recreated on the next run.
  recovery_window_in_days = 0

  tags = {
    tier = "secret"
  }
}

# Read only this secret, and decrypt only through Secrets Manager.
data "aws_iam_policy_document" "external_secrets" {
  statement {
    sid       = "ReadSampleAppSecret"
    effect    = "Allow"
    actions   = ["secretsmanager:GetSecretValue", "secretsmanager:DescribeSecret"]
    resources = [aws_secretsmanager_secret.app_db.arn]
  }

  statement {
    sid       = "DecryptViaSecretsManager"
    effect    = "Allow"
    actions   = ["kms:Decrypt"]
    resources = [aws_kms_key.secrets.arn]

    condition {
      test     = "StringEquals"
      variable = "kms:ViaService"
      values   = ["secretsmanager.${var.region}.amazonaws.com"]
    }
  }
}

# The role the External Secrets operator assumes for this store, pinned by the
# OIDC trust to exactly one service account: sample-app:secrets-sa.
module "irsa_external_secrets" {
  source = "../../modules/irsa"

  name                       = "${var.environment}-external-secrets-sample-app"
  oidc_provider_arn          = module.eks.oidc_provider_arn
  oidc_issuer_url            = module.eks.cluster_oidc_issuer_url
  namespace_service_accounts = ["sample-app:secrets-sa"]
  inline_policy_json         = data.aws_iam_policy_document.external_secrets.json
}
