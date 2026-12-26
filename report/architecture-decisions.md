# Architecture decisions, summarised

The full architecture decision records are in `docs/adr/`. This is a one-place summary
so the reasoning behind the main choices sits alongside the controls they produced.
Each decision is recorded in the standard context-decision-consequences form in its own
file.

| ADR | Decision | Why it matters for a bank platform |
| --- | --- | --- |
| 0001 | Record architecture decisions as ADRs | Decisions are traceable, with their context and trade-offs, which is what a change-control and audit process expects. |
| 0002 | Prove the platform in three tiers rather than running it continuously | Honest, inspection-ready scope at near-zero cost; a reviewer is told plainly what was proven live, locally, or by design, instead of a running estate being implied. |
| 0003 | GitLab CI for build, ArgoCD for delivery | Delivery is pull-based and declarative, the cluster follows Git (the audit record), and no pipeline holds cluster credentials. Integration is swappable; ArgoCD delivers regardless. |
| 0004 | S3 native state locking instead of DynamoDB | One fewer resource to secure, pay for and tear down, on a supported, non-deprecated mechanism; the lock is still proven by a refused concurrent apply. |
| 0005 | Network module written from native resources | Every network resource is in the repository and visible to the policy scan without fetching external code, and the module is short enough to review in one sitting. |
| 0006 | Community EKS module with a thin secure wrapper | The cluster is built the industry-standard way on a maintained module, while the platform owns the security-critical parts (IRSA trust, secure defaults) and pins the dependency by version. |

## The thread through the decisions

Two principles run through all of them. The first is honesty of scope: the three-tier
strategy (0002) and the ADR discipline itself (0001) exist so the repository states
exactly what was proven and how. The second is owning what matters most for security
while not reinventing the rest: the network module (0005) and the IRSA trust inside the
EKS wrapper (0006) are written by hand because they are small and security-critical and
should be readable in full, whereas the large, well-trodden EKS surface (0006) and the
state-locking mechanism (0004) lean on maintained, supported machinery. That balance,
owning the security-critical and reviewable, standardising the rest, is the same
judgement a platform team is paid to make.
