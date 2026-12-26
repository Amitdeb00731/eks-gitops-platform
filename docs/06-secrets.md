# Phase 6: secrets management

**Tier:** built live, briefly, on EKS for the pull path; rotation shown.

**Goal:** no secret in Git and no secret baked into an image. The secret lives in
AWS Secrets Manager, is pulled into the cluster at run time by the External
Secrets operator through a scoped IRSA role, and is rotated.

**Risk and resilience framing:** credential hygiene. There are no embedded or
standing secrets, so a leaked manifest, image or Terraform state reveals nothing.
The operator holds no AWS key; it assumes a role that can read one secret and
nothing else. A rotated secret limits how long a compromised one is useful.

**Why on EKS.** IRSA federates a Kubernetes service account to an AWS IAM role
through the cluster OIDC provider, which only the EKS cluster has. The GitOps lab
runs on a local kind cluster, so this phase is proven on a brief EKS bring-up (the
Phase 2 pattern) and torn down after.

## Steps

1. **Bring up the cluster and the store.**

   ```
   source ../cloud-iam-lab-aws/scripts/assume-role.sh <MFA> AdminJITRole
   terraform -chdir=terraform/envs/dev init
   terraform -chdir=terraform/envs/dev apply
   ```

   This creates the EKS cluster, a customer-managed KMS key, the empty Secrets
   Manager secret (`eks-gitops/dev/sample-app/db-url`) and the scoped IRSA role.
   Terraform never sets the secret value.

   Node egress: the account has VPC Block Public Access set to block-bidirectional
   (Build 2 hardening), which stops node egress. Add the reversible exclusion so
   the nodes can join; it auto-deletes when the VPC is destroyed:

   ```
   aws ec2 create-vpc-block-public-access-exclusion --region eu-north-1 \
     --vpc-id $(terraform -chdir=terraform/envs/dev output -raw vpc_id) \
     --internet-gateway-exclusion-mode allow-bidirectional
   ```

2. **Put the secret value in, out of band.** Nothing secret goes in Git:

   ```
   aws secretsmanager put-secret-value --region eu-north-1 \
     --secret-id eks-gitops/dev/sample-app/db-url \
     --secret-string 'postgresql://app:REPLACE_WITH_ANY_LAB_VALUE@db.internal:5432/app'
   ```

   The string above is an obvious placeholder. Use any value for the lab; it is
   the thing we prove never appears in Git.

3. **Point kubectl at the cluster and install the operator.**

   ```
   aws eks update-kubeconfig --region eu-north-1 --name dev-platform
   helm repo add external-secrets https://charts.external-secrets.io
   helm repo update
   # Pin a version: helm search repo external-secrets/external-secrets --versions
   helm install external-secrets external-secrets/external-secrets \
     --namespace external-secrets --create-namespace \
     --version <pin the latest stable> --set installCRDs=true
   ```

4. **Wire the service account and sync.**

   ```
   kubectl create namespace sample-app
   # Put the IRSA role ARN into the service account annotation:
   terraform -chdir=terraform/envs/dev output -raw external_secrets_role_arn
   # edit kubernetes/secrets/serviceaccount.yaml, replace ROLE_ARN_FROM_TERRAFORM_OUTPUT
   kubectl apply -f kubernetes/secrets/serviceaccount.yaml
   kubectl apply -f kubernetes/secrets/secretstore.yaml
   kubectl apply -f kubernetes/secrets/externalsecret.yaml
   kubectl -n sample-app get externalsecret sample-app-db   # expect SecretSynced
   kubectl apply -f kubernetes/secrets/consumer.yaml
   ```

## Fail then prove

- **Nothing secret in the repo:**

  ```
  git grep -nE 'postgres(ql)?://|password=|secret-string' -- . ':!docs' ':!evidence'
  ```

  returns no real credential, and the Phase 3 secret-scan job stays clean.

- **The app reads its credential from the synced Secret:**

  ```
  kubectl -n sample-app get secret sample-app-db -o jsonpath='{.data.DATABASE_URL}' | base64 -d
  kubectl -n sample-app exec deploy/secret-consumer -- printenv DATABASE_URL
  ```

- **Rotation.** Put a new value, wait one refresh interval, and confirm the synced
  Secret changes without touching Git or redeploying:

  ```
  aws secretsmanager put-secret-value --region eu-north-1 \
    --secret-id eks-gitops/dev/sample-app/db-url --secret-string '<new value>'
  kubectl -n sample-app get secret sample-app-db -o jsonpath='{.data.DATABASE_URL}' | base64 -d
  kubectl -n sample-app rollout restart deploy/secret-consumer   # pick up the new env
  ```

  Production note: for a database credential, enable Secrets Manager managed
  rotation (`aws_secretsmanager_secret_rotation` with the RDS rotation Lambda) so
  the value rotates on a schedule; the operator re-syncs it the same way.

## Evidence to capture (into `evidence/phase6/`)

- The secret scan and `git grep` returning nothing.
- The `ExternalSecret` reporting `SecretSynced` and the consumer reading the value.
- The value before and after rotation.

## Teardown

```
terraform -chdir=terraform/envs/dev destroy
```

The secret (recovery window 0) and the IRSA role go with it, the KMS key is
scheduled for deletion, and the VPC Block Public Access exclusion auto-deletes
when the VPC is destroyed.

## Done checklist

- [ ] Secret created in Secrets Manager via Terraform, value set out of band
- [ ] External Secrets operator installed with a scoped IRSA role
- [ ] Consumer reading a synced secret, nothing secret in Git
- [ ] Rotation shown, value changed without a redeploy

**Next, Phase 7:** automate the detection of wasted cloud spend.
