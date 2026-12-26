# Business report

For a business, risk and audit audience. It explains, without reading any code, what
the platform delivers, how it holds up under a realistic failure, what risk remains,
and what was proven live, locally, or by design.

## What the platform is

A delivery platform for a corporate bank: the shared system through which application
teams get their code to customers. The question it answers is the one a platform team
lives with every day. Application teams push changes constantly, so how does a change
reach customers safely, with every step controlled, reversible, observed and
auditable? The platform is built on AWS EKS with infrastructure as code, delivers
change through a pipeline and GitOps, releases gradually with automatic rollback, and
runs a central observability, secrets, cost and disaster-recovery stack.

## What it delivers, in business terms

- **Safe change.** A developer's change cannot reach customers by hand. It goes
  through a pipeline that tests, scans and signs it, and onto the cluster only by a
  controlled pull from version control. The record of what is running is the version
  history, which is exactly what an audit of change management looks for.
- **Reversibility.** A new version is given a small share of traffic first and watched.
  If it misbehaves, it is withdrawn automatically and the previous version keeps
  serving. A bad change does not reach every customer at once.
- **Resilience.** The platform watches itself against a stated availability objective
  and raises an alert when the error budget is burning, so a problem is seen before
  customers feel it. It can recover a lost workload from backup within minutes.
- **Least privilege.** Every workload and every person gets only the access they need,
  defined as code and reviewed before it takes effect. Secrets are held in a managed
  vault and never written into version control.

## How the controls hold under a realistic failure

The platform was not only built; it was made to fail on purpose and watched through the
recovery, so the controls are shown working rather than asserted.

- **A bad release.** A deliberately broken version was released. The platform aborted
  it automatically: the new version was pulled back to zero traffic and the stable
  version served throughout, with no one intervening.
- **A live incident.** A fault was injected into the running service. Availability fell
  on the dashboard, the logs streamed the errors, and the burn-rate alerts fired and
  emailed, first the critical one, then the warning. The fix was delivered back through
  the normal controlled path, itself released gradually, and a resolved alert closed
  the incident. The whole loop, from fault to resolution, is evidenced.
- **Loss of a workload.** The application's entire namespace was deleted to simulate
  total loss and restored from backup in about four seconds, well inside the
  fifteen-minute recovery objective. The automatic self-healing was paused during the
  drill so the recovery proved the backup, not the self-healing.

## Residual risks, stated plainly

- **Single-Region in the lab.** The live evidence used one AWS Region. Cross-Region
  disaster recovery for data is designed and documented, not run, because the lab
  application holds no database.
- **The database tier is by design.** The application is stateless, so database backup
  and point-in-time recovery are documented as the production step rather than
  demonstrated.
- **Not continuously running.** To keep cost near zero, the cloud cluster is brought up
  only for brief evidence runs. The Kubernetes layer is proven on a local cluster. This
  is a cost decision, stated openly; the code and manifests are the same ones a running
  estate would use.
- **Supply-chain dependencies.** The cluster uses a maintained community Terraform
  module whose internals a static scan does not descend into. It is pinned by version,
  which is the recognised control, and recorded as a documented exception.

## Honest statement of scope

The platform is proven in three tiers, and every deliverable says which one it sits in:

- **Built live, briefly.** The EKS cluster, workload identity and the secrets pull path
  were brought up on real AWS, used to capture evidence, and destroyed the same day.
- **Proven locally, at zero cost.** GitOps delivery, progressive delivery, observability
  and the disaster-recovery drill were run on a local single-node cluster.
- **Designed and documented.** Multi-environment separation, cost automation and the
  database side of disaster recovery are written as code and runbooks and validated,
  not left running.

Nothing in this report claims more than the evidence in the repository supports. A
reviewer can open the per-phase evidence folders and the controls mapping and check
each claim against what was actually run.

## What it would take to run in production

The platform is production-shaped, not production-run. Moving it to production means
running the EKS estate continuously across environments, pointing alerting at a real
relay and on-call rota, enabling the scheduled backups against durable cross-region
storage, and attaching the managed database with its snapshot and cross-region policy.
Each of these is a configuration change, not a redesign; the controls, the pipeline and
the runbooks are already in place.
