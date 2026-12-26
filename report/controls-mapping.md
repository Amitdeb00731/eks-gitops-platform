# Controls mapping

Each control the platform implements, traced to three frameworks and to the evidence
that proves it. The frameworks are:

- **NIST SSDF** (Secure Software Development Framework, SP 800-218): practices for a
  secure software supply chain.
- **SOX ITGC** (IT general controls): change management, segregation of duties, and
  the audit trail that a financial-reporting audit relies on.
- **PRA/FCA operational resilience** (SS1/21, SYSC 15A): the UK regulators'
  expectations that a firm can remain within its impact tolerance for important
  business services through disruption.

Every row cites where the control is evidenced in this repository.

## Change management and segregation of duties

| Control | NIST SSDF | SOX ITGC | PRA/FCA | Evidence |
| --- | --- | --- | --- | --- |
| Change reaches the cluster only through a pipeline and a Git pull, never by hand | PS.1, PW.6 | Change management; segregation of duties | Governance of change | `docs/03-gitops-delivery.md`, `evidence/phase3/`, `.gitlab-ci.yml` |
| Merge requests gated by branch protection and a green pipeline | PW.7 | Authorisation of changes | Change control | `.gitlab-ci.yml`, repository branch-protection settings |
| Delivery is pull-based; no pipeline holds cluster credentials | PO.5 | Segregation of duties; access restriction | Secure change delivery | `docs/adr/0003-gitlab-ci-and-argocd.md`, `kubernetes/argocd/` |
| Git is the audit record of every deployed state | PS.3 | Audit trail | Traceability | `kubernetes/argocd/` (app-of-apps), Git history |

## Software supply chain

| Control | NIST SSDF | SOX ITGC | PRA/FCA | Evidence |
| --- | --- | --- | --- | --- |
| Images scanned for vulnerabilities; build fails on fixable HIGH/CRITICAL | PW.8, RV.1 | Change quality control | Third-party and software risk | `.gitlab-ci.yml` (Trivy stage), `evidence/phase3/` |
| Images signed with keyless cosign using the pipeline's OIDC identity | PS.2 | Integrity of production artefacts | Supply-chain integrity | `.gitlab-ci.yml` (sign stage) |
| Base images pinned by digest for reproducible scans | PW.4 | Change reproducibility | Software risk | `docs/03-gitops-delivery.md`, Dockerfile digests |
| Secret scan runs on every change | PW.8 | Prevent credential leakage | Information security | `.gitlab-ci.yml` (secret scan) |

## Least privilege and identity

| Control | NIST SSDF | SOX ITGC | PRA/FCA | Evidence |
| --- | --- | --- | --- | --- |
| Workload identity via IRSA; a scoped service account assumes only its role | PO.5 | Logical access; least privilege | Access management | `docs/02-eks-cluster.md`, `evidence/phase2/`, `terraform/modules/irsa` |
| Pods without a service account receive no credentials (IMDS locked) | PO.5 | Access restriction | Access management | `evidence/phase2/` (no-SA pod proof) |
| Secrets held in AWS Secrets Manager, pulled by scoped role, never in Git | PO.5, PS.3 | Confidentiality of data | Information security | `docs/06-secrets.md`, `evidence/phase6/`, `terraform/envs/dev/secrets.tf` |
| Secrets encrypted with a dedicated customer-managed KMS key | PO.5 | Data protection | Information security | `docs/06-secrets.md`, `terraform/envs/dev/secrets.tf` |

## Infrastructure as code and policy

| Control | NIST SSDF | SOX ITGC | PRA/FCA | Evidence |
| --- | --- | --- | --- | --- |
| All infrastructure defined as code, reviewed before apply | PW.1, PW.2 | Change management | Governance | `terraform/`, `docs/01-foundation.md` |
| Pre-apply policy scan (Checkov) as a gate, proven failing then passing | PW.7, RV.1 | Preventive control | Risk management | `docs/01-foundation.md`, `evidence/phase1/` |
| Environment segregation (non-overlapping CIDRs per environment) | PO.5 | Segregation | Resilience by design | `terraform/envs/`, `docs/01-foundation.md` |
| Account guardrails respected, worked around within policy, never disabled | PO.3 | Control environment | Governance | `docs/02-eks-cluster.md` (VPC Block Public Access exclusion) |
| Remote state encrypted and locked (S3 native locking, KMS) | PO.3 | Data integrity | Resilience | `docs/adr/0004-s3-native-state-locking.md`, `terraform/` |

## Resilience, observability and recovery

| Control | NIST SSDF | SOX ITGC | PRA/FCA | Evidence |
| --- | --- | --- | --- | --- |
| Progressive delivery with automated rollback on bad metrics | RV.3 | Change quality; back-out | Impact-tolerance protection | `docs/04-progressive-delivery.md`, `evidence/phase4/` |
| Release gate on a real success-rate metric, three outcomes, no fail-open | RV.1 | Detective control | Early detection | `docs/05-observability.md`, `evidence/phase5/` |
| Service-level objective with multi-window burn-rate alerting to email | RV.1 | Monitoring | Impact tolerance; monitoring | `kubernetes/observability/slo-rules.yaml`, `evidence/phase5/` |
| Centralised logs scoped per workload | RV.1 | Audit trail; monitoring | Detection | `kubernetes/argocd/apps/logging.yaml`, `evidence/phase5/` |
| Proven detect-alert-recover incident loop | RV.2, RV.3 | Incident management | Response and recovery | `evidence/phase5/` (end-to-end incident) |
| Scheduled backups and a rehearsed, timed restore drill | RV.1 | Backup and recovery | Recovery; impact tolerance | `dr/runbook.md`, `evidence/phase8/` |
| Database recovery by snapshots and cross-region copy (production design) | RV.1 | Backup and recovery | Recovery across Regions | `dr/runbook.md` |

## Cost governance

| Control | NIST SSDF | SOX ITGC | PRA/FCA | Evidence |
| --- | --- | --- | --- | --- |
| Automated detection of idle or orphaned resources; tag for review, never auto-delete | n/a | Resource management | Operational efficiency | `cost/idle_resources.py`, `evidence/phase7/` |
| Cost detector runs read-only by default; write scoped to a review tag | PO.5 | Least privilege | Change safety | `cost/iam-policy.json`, `docs/07-cost-optimisation.md` |

## Honesty of scope

The platform is proven in three tiers (built live briefly, proven locally, or designed
and documented), and each phase guide states its tier. Where a control is proven by
design rather than run continuously, this mapping and the evidence say so. The cited
evidence is what a reviewer can open and check; nothing in this mapping claims more
than the evidence supports.
