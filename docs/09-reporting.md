# Phase 9: reporting and governance

**Tier:** written.

**Goal:** the platform is documented for the two audiences who judge it: operators who
run it, and risk and audit readers who assure it. This phase closes the build.

**Risk and resilience framing:** auditability and the business view. The controls built
in Phases 1 to 8 are mapped to recognised frameworks so a reviewer can see, control by
control, what is in place and how it is evidenced.

## Deliverables (as built, in `report/`)

1. **Platform operations runbook** (`report/runbook.md`). How to operate the platform:
   deploy a new service, promote a release, respond to a failed rollout, read the
   dashboards, follow an alert, rotate a secret, run a cost review, and carry out the
   disaster-recovery steps. Written for an engineer who did not build it.
2. **Controls mapping** (`report/controls-mapping.md`). Each control traced to the NIST
   Secure Software Development Framework, SOX IT general controls (change management,
   segregation of duties, audit trail), and the UK PRA and FCA operational-resilience
   expectations (SS1/21, SYSC 15A). Every row cites the evidence that proves it.
3. **Business report** (`report/business-report.md`). For a business and risk audience,
   in plain language: what the platform delivers, how the controls hold under a
   realistic failure, the residual risks, and an honest statement of scope.
4. **Architecture decisions, summarised** (`report/architecture-decisions.md`). The
   decision records in `docs/adr/` gathered into one place, so the reasoning behind the
   main choices sits alongside the controls they produced.

## Consolidation

The top-level `PROGRESS.md` gives the full phase-by-phase account of what was built and
proven, and the top-level `README.md` carries the one-paragraph framing and the phase
table. Both are current through Phase 9.

## Done checklist

- [x] Platform runbook written
- [x] Controls mapping written, every row cited
- [x] Business report written, scope stated honestly
- [x] Architecture decisions summarised

This closes the build. The repository stands as a complete, honest, inspection-ready
account of a production-style bank delivery platform: infrastructure as code,
controlled and auditable delivery, reversible releases, observability with a real
service-level gate, managed secrets, cost governance, and a rehearsed disaster-recovery
drill, each proven at a stated tier and mapped to the controls a technology-risk
function is accountable for.
