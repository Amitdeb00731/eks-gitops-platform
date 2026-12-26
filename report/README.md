# report

The written deliverables that sit above the code (Phase 9).

- **`runbook.md`** the operations runbook: how the platform is deployed, promoted,
  observed, recovered and rotated, written for an engineer who did not build it.
- **`controls-mapping.md`** the controls mapping: each control the platform
  implements, traced to NIST SSDF, SOX ITGC, and the UK PRA and FCA
  operational-resilience expectations, with every row cited to its evidence.
- **`business-report.md`** the business report: what the platform delivers, how the
  controls hold under a realistic failure, the residual risks and an honest statement
  of scope, for a reader who does not read Terraform.
- **`architecture-decisions.md`** a one-place summary of the decision records in
  `docs/adr/`, so the reasoning behind the main choices sits alongside the controls
  they produced.

These documents translate the build into the language a reviewer, an auditor,
and a hiring panel each read in. The code proves the platform runs; the reports
explain why it is trustworthy.
