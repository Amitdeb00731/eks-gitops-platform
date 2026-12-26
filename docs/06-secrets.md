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

**Where to run it.** Everything below runs in one shell (Git Bash on Windows was
used here). `aws eks update-kubeconfig` writes the EKS context into that shell's
kube config, so `kubectl` and `helm` point at EKS. The local kind cluster lives
in a separate context, so keep the whole phase in the one shell.

## Steps

1. **Bring up the cluster and the store.**

   The `dev` environment is not auto-loaded, so every plan, apply and destroy
   takes `-var-file=dev.tfvars`. The community EKS module cannot resolve its
   node-group counts until the cluster exists, so apply in stages: the network
   first, then the exclusion that lets nodes reach the internet, then the cluster,
   then the rest. This also avoids the node group failing to join on first bring-up.

   ```
   source ../cloud-iam-lab-aws/scripts/assume-role.sh <MFA> AdminJITRole
   terraform -chdir=terraform/envs/dev init

   # a. network only
   terraform -chdir=terraform/envs/dev apply -var-file=dev.tfvars -target=module.network

   # b. the account has VPC Block Public Access set to block-bidirectional
   #    (Build 2 hardening), which stops node egress. Add the reversible exclusion
   #    now the VPC exists; it auto-deletes when the VPC is destroyed.
   aws ec2 create-vpc-block-public-access-exclusion --region eu-north-1 \
     --vpc-id $(terraform -chdir=terraform/envs/dev output -raw vpc_id) \
     --internet-gateway-exclusion-mode allow-bidirectional

   # c. cluster and node group
   terraform -chdir=terraform/envs/dev apply -var-file=dev.tfvars -target=module.eks

   # d. the rest: the scoped IRSA role, its customer-managed policy, the KMS key
   #    and the empty Secrets Manager secret
   terraform -chdir=terraform/envs/dev apply -var-file=dev.tfvars
   ```

   This creates the EKS cluster, a customer-managed KMS key, the empty Secrets
   Manager secret (`eks-gitops/dev/sample-app/db-url`) and the scoped IRSA role.
   Terraform never sets the secret value.

2. **Put the secret value in, out of band.** Nothing secret goes in Git:

   ```
   aws secretsmanager put-secret-value --region eu-north-1 \
     --secret-id eks-gitops/dev/sample-app/db-url \
     --secret-string 'postgresql://appuser:demo-not-a-real-password@db.dev.internal:5432/sampleapp'
   ```

   The string above is an obvious placeholder. Use any value for the lab; it is
   the thing we prove never appears in Git. The command returns a `VersionId` with
   stage `AWSCURRENT`.

3. **Point kubectl at the cluster and install the operator.**

   The manifests use the `external-secrets.io/v1` (GA) API, so install a recent
   chart; `v3.0.0` was used here. Version 3 installs its CRDs by default, so there
   is no `installCRDs` flag.

   ```
   aws eks update-kubeconfig --region eu-north-1 --name dev-platform
   helm repo add external-secrets https://charts.external-secrets.io
   helm repo update
   # Confirm the version to pin:
   helm search repo external-secrets/external-secrets --versions | head -5
   helm install external-secrets external-secrets/external-secrets \
     --namespace external-secrets --create-namespace \
     --version 3.0.0 --wait
   kubectl -n external-secrets get pods   # expect controller, webhook, cert-controller Running
   ```

4. **Wire the service account and sync.**

   The service account carries the IRSA role ARN in an annotation. Keep the
   placeholder in Git and substitute the real ARN at apply time:

   ```
   kubectl create namespace sample-app --dry-run=client -o yaml | kubectl apply -f -

   ROLE_ARN=$(terraform -chdir=terraform/envs/dev output -raw external_secrets_role_arn)
   sed "s|ROLE_ARN_FROM_TERRAFORM_OUTPUT|$ROLE_ARN|" \
     kubernetes/secrets/serviceaccount.yaml | kubectl apply -f -

   kubectl apply -f kubernetes/secrets/secretstore.yaml
   kubectl apply -f kubernetes/secrets/externalsecret.yaml
   kubectl -n sample-app get externalsecret sample-app-db   # expect SecretSynced / Ready True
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

  The `ExternalSecret` records an `Updated` event and the consumer's logged length
  changes. The pod reads its environment at start, so the restart is what moves the
  rotated value into the running container; the Secret itself updates on its own.

  Production note: this demo proves the operator's refresh-and-resync path, not
  AWS-native scheduled rotation. For a real database credential, enable Secrets
  Manager managed rotation (`aws_secretsmanager_secret_rotation` with the RDS
  rotation Lambda) so the value rotates on a schedule; the operator re-syncs it the
  same way.

## Evidence to capture (into `evidence/phase6/`)

- The secret scan and `git grep` returning nothing.
- The `ExternalSecret` reporting `SecretSynced` and the consumer reading the value.
- The value before and after rotation.

## Teardown

```
terraform -chdir=terraform/envs/dev destroy -var-file=dev.tfvars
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
