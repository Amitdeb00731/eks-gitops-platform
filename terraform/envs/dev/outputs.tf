output "vpc_id" {
  value = module.network.vpc_id
}

output "private_subnet_ids" {
  value = module.network.private_subnet_ids
}

output "public_subnet_ids" {
  value = module.network.public_subnet_ids
}

output "cluster_name" {
  value = module.eks.cluster_name
}

output "cluster_endpoint" {
  value = module.eks.cluster_endpoint
}

output "lb_controller_role_arn" {
  value       = module.irsa_lb_controller.role_arn
  description = "Annotate the aws-load-balancer-controller service account with this."
}

output "irsa_demo_role_arn" {
  value       = module.irsa_demo.role_arn
  description = "Annotate the irsa-demo service account with this."
}

# --- Phase 6: secrets management ---

output "external_secrets_role_arn" {
  value       = module.irsa_external_secrets.role_arn
  description = "Annotate the sample-app:secrets-sa service account with this (eks.amazonaws.com/role-arn)."
}

output "app_db_secret_name" {
  value       = aws_secretsmanager_secret.app_db.name
  description = "The Secrets Manager secret the ExternalSecret pulls. Set its value with aws secretsmanager put-secret-value."
}
