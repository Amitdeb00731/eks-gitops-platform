# eks-gitops-platform

A production-style delivery platform for a corporate bank, built and proven end to
end. It provisions AWS EKS with Terraform, delivers change through GitLab CI and
ArgoCD, rolls releases out gradually with automated rollback, and runs a centralised
observability, secrets, cost and disaster-recovery stack, all defined as code.

### ▶ Live portfolio site: https://amitdeb00731.github.io/eks-gitops-platform/

An interactive walkthrough: the architecture, every phase with how it was proven, the
mechanisms that make it safe, and the controls mapped to industry frameworks.

### 🧊 3D workflow scene: https://amitdeb00731.github.io/eks-gitops-platform/eks-3d-scene.html

An animated, interactive 3D view of the delivery workflow, from a developer's commit to
a running, watched, recoverable service. Play or pause each stage, step through them,
and click any node to look closely. It is embedded on the live site above and also runs
standalone at the link. (GitHub does not run scripts inside this README, so the scene
only renders on the live site, not here.)

The question it answers is the one a bank platform team lives with: application teams
push code all the time, so how does that code reach customers safely, with every
change controlled, reversible, observed and auditable.

## Start here

| If you are a... | Read |
| --- | --- |
| Recruiter or reviewer, short on time | the [live site](https://amitdeb00731.github.io/eks-gitops-platform/), then [`PROGRESS.md`](PROGRESS.md) |
| Risk, audit or governance reader | [`report/business-report.md`](report/business-report.md) and [`report/controls-mapping.md`](report/controls-mapping.md) |
| Engineer who wants to run it | [`docs/`](docs/) and the "Run the local tier" section below |
| Operator | [`report/runbook.md`](report/runbook.md) |

## What it demonstrates

A corporate and investment bank runs most of its services on a shared platform. The
platform team is accountable for four things that also sit at the centre of
cloud-security and technology-risk work:

- **Safe change.** Code reaches production only through a controlled, auditable
  pipeline, never by hand.
- **Reversibility.** Progressive delivery with automated rollback stops a bad change
  reaching every customer at once.
- **Resilience.** The platform is observed against service-level objectives, so
  failures are seen before customers feel them, and it can recover from loss.
- **Least privilege and auditability.** Infrastructure, access and policy are defined
  as code, reviewed and scanned before they are applied, and every action is logged.

## Architecture

```mermaid
flowchart LR
  push[Developer push] --> ci[GitLab CI<br/>build, test, scan, sign]
  ci --> img[Signed image<br/>in registry]
  img --> cfg[Config repo<br/>image tag bumped]
  cfg --> argo[ArgoCD<br/>auto-sync]
  argo --> eks[EKS cluster<br/>Argo Rollouts canary]
  eks --> obs[Observability<br/>Prometheus, Grafana, Loki]
  obs --> alert[Alertmanager<br/>email alerts]
  obs -. metrics drive rollback .-> eks
```

A developer's commit never reaches production by hand. It runs through the pipeline,
is deployed to the cluster by ArgoCD from Git, rolled out gradually, and watched, with
bad metrics triggering an automatic rollback.

## How it is proven, and at what cost

A permanently running multi-cluster EKS estate would cost well over 150 US dollars a
month and would not fit a development laptop. This build does not run one. It proves
the platform in three tiers, and every deliverable is labelled with its tier:

- **Built live, briefly.** One real EKS cluster is brought up from Terraform, used to
  capture genuine AWS evidence, then destroyed the same day.
- **Proven locally, at zero cost.** The Kubernetes layer runs on a local kind cluster.
- **Designed and documented.** Multi-environment separation and the database side of
  disaster recovery are written as code and runbooks and validated, not left applied.

The repository is the deliverable. All code, manifests, pipelines, policies,
dashboards and runbooks are real and committed.

## Phases

| Phase | Area | Tier | Status |
| --- | --- | --- | --- |
| 1 | Multi-environment Terraform foundation | Designed and validated | Complete |
| 2 | EKS cluster and workload identity | Built live, briefly | Complete |
| 3 | GitOps delivery (GitLab CI and ArgoCD) | Local and live | Complete |
| 4 | Progressive delivery and rollback | Local | Complete |
| 5 | Centralised observability | Local | Complete |
| 6 | Secrets management | Built live, briefly | Complete |
| 7 | Cost-optimisation automation | Designed, proven live | Complete |
| 8 | Disaster recovery and backup | Proven locally | Complete |
| 9 | Reporting and governance | Written | Complete |

See [`PROGRESS.md`](PROGRESS.md) for the full phase-by-phase account.

## Repository layout

```
index.html      the interactive portfolio site (served by GitHub Pages)
terraform/      modules, per-environment overlays, policy config
kubernetes/     application base, ArgoCD definitions, Argo Rollouts specs
helm/           values for the observability stack
ci/             GitLab CI pipeline: build, test, scan, sign
observability/  Grafana dashboards as code, SLO definitions, alert rules
cost/           idle-resource detector, IAM policy, sample savings report
dr/             Velero backup store, restore runbook
docs/           phase guides and architecture decision records
evidence/       per-phase outputs and screenshots
report/         platform runbook, controls mapping, business report, ADR summary
```

## Run the local tier

The local tier needs Docker, kind, kubectl, Helm and the ArgoCD CLI. Each phase guide
under `docs/` lists its own steps. Nothing in the local tier touches AWS or costs
money.

```bash
kind create cluster --name gitops
kubectl create namespace argocd
kubectl apply -n argocd -f https://raw.githubusercontent.com/argoproj/argo-cd/stable/manifests/install.yaml
kubectl apply -f kubernetes/argocd/root.yaml
kubectl -n argocd get applications
```

## Standards

The controls map to the NIST Secure Software Development Framework, SOX IT general
controls, and the operational-resilience expectations of the UK PRA and FCA. The full
mapping, cited to evidence, is in [`report/controls-mapping.md`](report/controls-mapping.md).

## A note on scope and records

GitLab CI and ArgoCD are the live source of truth; this repository is the portfolio
presentation. The detailed engineering lab notes (the gritty troubleshooting logs) are
kept in the private working record rather than here, so this repository reads as a
clean project demonstration. Every claim is labelled with the tier at which it was
proven, and nothing claims more than the committed evidence supports.

## Licence

MIT. See `LICENSE`.
