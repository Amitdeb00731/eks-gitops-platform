# Phase 6 lab notes: secrets management

Environment: AWS account 963910216975, region eu-north-1, EKS cluster
`dev-platform` (Kubernetes 1.33), two managed nodes. Brief bring-up, torn down the
same day. All commands run from one Git Bash shell holding the EKS kube context.

## Run

1. **Terraform bring-up, in stages.** The `dev` environment is not auto-loaded, so
   every apply took `-var-file=dev.tfvars`. Applied the network first, added the
   VPC Block Public Access exclusion once the VPC existed, then the cluster, then
   the rest:
   - network: 26 resources, `vpc-0c1af419aa9042424`.
   - exclusion added against that VPC (`allow-bidirectional`).
   - cluster and node group: 39 resources; both nodes reached `Ready` in about five
     minutes.
   - remainder: 11 resources, including the scoped IRSA role
     `dev-external-secrets-sample-app`, its customer-managed policy, the KMS key and
     the empty secret `eks-gitops/dev/sample-app/db-url`.

2. **Secret value, out of band.** `put-secret-value` set a throwaway connection
   string; returned a `VersionId` at stage `AWSCURRENT`. No value in Terraform or Git.

3. **Operator.** Installed External Secrets chart `3.0.0` (app `v3.0.0`) into
   namespace `external-secrets`. Version 3 installs its CRDs by default. The
   controller, webhook and cert-controller pods reached `Running`.

4. **Service account and sync.** Created namespace `sample-app`, substituted the
   IRSA role ARN into the service account annotation at apply time (the committed
   file keeps the placeholder), then applied the `SecretStore` and `ExternalSecret`.
   The `ExternalSecret` reported `SecretSynced` / `Ready: True` within seconds. The
   decoded Kubernetes Secret matched the value in Secrets Manager.

5. **Consumer.** The `secret-consumer` deployment read `DATABASE_URL` by reference
   and logged its length (76). `printenv` inside the pod showed the value; it is
   never written to Git or the image.

6. **Rotation.** Put a new value into Secrets Manager, waited one refresh interval,
   and the synced Kubernetes Secret changed on its own (decoded value updated, the
   `ExternalSecret` recorded an `Updated` event). Restarted the consumer so the pod
   picked up the new environment; logged length changed 76 to 73 and `printenv`
   showed the rotated value.

7. **Teardown.** `terraform destroy -var-file=dev.tfvars` removed the cluster, VPC,
   IRSA role, policy and secret. The KMS key scheduled for deletion and the VPC
   Block Public Access exclusion auto-deleted with the VPC, so the account guardrail
   returned to `block-bidirectional`.

## Problems and fixes

- **`terraform apply` failed with "No value for required variable".** The `dev`
  environment is not auto-loaded. Fix: pass `-var-file=dev.tfvars` on every plan,
  apply and destroy.
- **"Invalid count argument" on first apply.** Two causes, both resolved:
  - The External Secrets IRSA role attached its policy as an inline document whose
    content referenced the not-yet-created secret and KMS ARNs, so the module's
    `count` was unknown at plan time. Fix: attach a customer-managed
    `aws_iam_policy` and pass its ARN through the module's `policy_arns` (a
    length-based count, known at plan), mirroring the load balancer controller
    pattern. No shared-module change.
  - The community EKS module's node-group `count` depends on apply-time values and
    cannot resolve before the cluster exists. Fix: the staged apply above, building
    the network and cluster with `-target` before the full apply.
- **Rotated value read 76 on first check.** `kubectl logs deploy/...` caught the old
  pod while it was still terminating. Re-reading once the rollout settled to one pod
  showed the correct length (73).
