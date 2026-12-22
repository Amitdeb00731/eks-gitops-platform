# Build progress: Phases 1 to 5

This document is a single, honest account of what the platform delivers so far. It
narrates the first five phases of the nine-phase plan, what each one built, how it
was proven, the finding worth remembering from each, and the control it
demonstrates for a bank platform and technology-risk audience. Phases 6 to 9 are
summarised at the end.

For the per-phase guides and the raw evidence, see `docs/` and `evidence/`. For the
one-paragraph framing of the whole build, see the top-level `README.md`.

## Where the build stands

Phases 1 to 5 are complete. Together they prove the core promise of the platform:
a developer's change reaches a running service only through a controlled,
auditable path, is released gradually and withdrawn automatically if it misbehaves,
and is watched against a stated service level with an alert when the budget is
burning.

The work is proven in three tiers, and every deliverable is labelled with its tier,
so a reviewer always knows what ran on real infrastructure and what was proven
locally or on paper:

- **Built live, briefly.** Brought up on AWS from Terraform, used to capture real
  evidence, then destroyed the same day.
- **Proven locally, at zero cost.** Run on a local single-node Kubernetes cluster
  (kind in WSL2).
- **Designed and documented.** Written as code and runbooks, proven with validate,
  plan and a policy scan, and not left applied.

A note on repositories: the GitLab project is the live source of truth, where the CI
pipeline runs and ArgoCD reads from. This GitHub repository is the portfolio mirror.
The two are kept content-aligned; where a running layer's manifests have only
reached GitLab so far, that is called out rather than implied.

## Phase 1: Multi-environment Terraform foundation

**Tier: designed and validated.**

The foundation is a set of reusable Terraform modules for the network, EKS and IAM,
with dev, staging and production expressed as thin overlays over the same modules
(non-overlapping CIDR ranges per environment). Remote state is held in S3 with native
state locking and a customer-managed KMS key for encryption; no DynamoDB table is
used. A Checkov policy scan runs in CI as a gate.

Proven by: `terraform validate` and `plan` for all three environments, the policy
scan reports, and a state-lock demonstration in which a second concurrent apply is
refused. The gate is shown working by first failing a known-bad input and then
passing a clean one, so the evidence shows the control actually doing its job.

The bootstrap state bucket and KMS key are the only resources left standing, at
roughly one US dollar a month, because later phases need them.

**Demonstrates:** infrastructure as code, environment segregation, and a pre-apply
control gate.

## Phase 2: EKS cluster and workload identity

**Tier: built live, briefly.**

One real EKS cluster was brought up from Terraform in the pinned Region: managed node
groups, the AWS Load Balancer Controller, and IAM Roles for Service Accounts (IRSA)
built on the cluster's OIDC provider. Least privilege at the workload layer was proven
directly: a pod with a scoped service account successfully assumed its role and listed
only what its policy allowed, while a pod with no service account received no
credentials at all, because the nodes lock down the instance metadata service. A
sample workload was served through a live internet-facing load balancer. The whole
estate was then destroyed the same day, seventy resources removed cleanly, followed by
a sweep for orphaned load balancers, volumes and addresses.

**The finding worth keeping.** The first node group failed to join with no outbound
connectivity, despite correct routes, NAT, security groups and DNS. The root cause was
not in the Terraform at all: the AWS account carried a VPC Block Public Access setting
in block-bidirectional mode, applied during an earlier build's hardening, which blocks
all internet-gateway traffic across the whole Region and which security control
policies cannot express. The fix was a scoped, reversible VPC Block Public Access
exclusion that auto-deletes when the VPC is destroyed, so the account guardrail was
designed around and left intact, never weakened. This is exactly the posture a bank
expects: a control that blocks you is worked around within policy, not switched off.

**Demonstrates:** least privilege at the workload layer, no shared node credentials,
and respect for account guardrails.

## Phase 3: GitOps delivery

**Tier: proven locally on kind, and on the live cluster during the bring-up.**

Change reaches the cluster through a pipeline and a pull, never by hand. The GitLab CI
pipeline runs in five stages: test (Go vet and unit tests), build (a daemonless Kaniko
build to the project registry), scan (Trivy, failing on fixable HIGH and CRITICAL
findings), sign (keyless cosign using GitLab's OIDC identity), and promote (a
kustomize image-tag bump pushed back to the default branch, guarded so it only runs
there). Base images are pinned by digest, not by tag, so the scan cannot flip red on
unchanged code when an upstream tag is re-pushed.

ArgoCD then delivers from Git using an app-of-apps pattern. A commit was shown
becoming a running workload with no manual deployment, and drift self-heal was proven:
a deployment scaled by hand was restored to its declared replica count within about a
second.

**The finding worth keeping.** A Go standard-library vulnerability is compiled into the
application binary, so it is only cleared by bumping the build toolchain, not the
runtime base image. Determinism matters too: both a patch tag and a floating tag are
mutable in a registry, so base images are pinned by digest to keep the scan
reproducible.

**Demonstrates:** declarative, auditable change with no manual production access, and a
software supply chain that is scanned and signed.

## Phase 4: Progressive delivery and rollback

**Tier: proven locally.**

Releases are made reversible with Argo Rollouts running a canary strategy: a new
version takes a small share of traffic first, pauses for analysis, and only widens if
the analysis passes. A healthy release was shown promoting all the way to full traffic
on good metrics. A deliberately broken release (an image that cannot start) was shown
being aborted automatically on the rollout's progress deadline: the canary scaled back
to zero, the stable version kept serving throughout, and no human intervened.

**Demonstrates:** reversible change, blast-radius control, and resilience through
automated rollback.

## Phase 5: Centralised observability and a real release gate

**Tier: proven locally.**

This phase makes the platform observable and upgrades the release gate from a health
check to a real metric. The kube-prometheus-stack (Prometheus, Grafana, Alertmanager)
is delivered through ArgoCD. The canary gate now queries the canary's real HTTP success
rate and produces three outcomes, none of which fails open: it promotes at or above the
threshold, aborts below it, and pauses for a human when it cannot measure the canary at
all. A canary that serves only errors is correctly aborted rather than mistaken for
no-data, because the success-rate query falls back to a literal zero.

The rest of the observability picture was then completed:

- **Logs.** Loki stores logs and a Grafana Alloy agent, running as a DaemonSet, tails
  every pod's log file and ships it with its Kubernetes labels, so logs can be scoped
  to one workload. Loki is a second Grafana data source beside Prometheus.
- **Dashboards as code.** A service dashboard is delivered as a ConfigMap and imported
  by Grafana's sidecar, so it lives in Git, not in Grafana's database. It carries
  availability, request rate by response code, error-budget burn rate, and the live
  log stream on one screen.
- **Service level objectives.** A PrometheusRule states a 99 per cent availability
  objective, records the error ratio over four windows, and raises multi-window,
  multi-burn-rate alerts: a fast, critical alert when the budget is burning at roughly
  fourteen times its rate, and a slow, warning alert at six times. Pairing a long and a
  short window on each alert is the site-reliability-engineering pattern that pages on a
  real, sustained problem but not on a transient blip.
- **Alerting.** Alertmanager routes the burn-rate alert to email. Delivery is proven
  end to end against an in-cluster SMTP sink, so the full path works without any mailbox
  credential in Git. This email route was chosen in place of the originally planned chat
  channel; pointing it at a production relay is a one-line change.

**The demonstration that ties it together.** A fault was injected into the running
service and followed through every surface at once: the dashboard's availability fell
to zero with the response codes crossing from 200 to 500, the burn-rate panel climbed,
the logs streamed the errors, the fast and then the slow burn-rate alert fired, and the
alert emails arrived. Recovery was then carried out by handing control back to GitOps
rather than by patching the cluster, and the recovery was itself progressive: healing
the fault produced a new revision that was brought in through the canary and its
analysis gate, after which availability recovered and a resolved email closed the
incident. The whole incident lifecycle, fault to resolution, is evidenced.

**Demonstrates:** early detection, measurable service levels, and operational
resilience through a proven detect-alert-recover loop.

## What remains: Phases 6 to 9

- **Phase 6, Secrets management.** Move secrets into AWS Secrets Manager or Vault, pull
  them into the cluster with the External Secrets operator, and demonstrate rotation,
  with nothing secret in Git. The one remaining phase with a live AWS pull path.
- **Phase 7, Cost-optimisation automation.** A function or script that finds idle
  instances, unattached volumes and unused addresses, tags them and reports the
  savings.
- **Phase 8, Disaster recovery and backup.** Velero cluster backups, database backups,
  a cross-region restore drill, and runbooks.
- **Phase 9, Reporting and governance.** A platform runbook, architecture decision
  records, and a controls write-up mapping the platform to SOX IT general controls and
  the operational-resilience expectations of the UK PRA and FCA.

## How the controls map

Taken together, the five completed phases line up with the properties a platform and
technology-risk function is accountable for: safe change (Phases 1 and 3), reversibility
(Phase 4), resilience and early detection (Phase 5), and least privilege and
auditability (Phases 2 and 3). The full control mapping to SOX IT general controls and
PRA and FCA operational resilience is written up in Phase 9.
