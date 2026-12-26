# Phase 7 evidence: cost optimisation automation

Phase 7 turns an occasional manual cost review into a standing, automated control.
`cost/idle_resources.py` scans the account for three common sources of wasted
spend, estimates the monthly saving, and tags the candidates for a human to
review. It is read-only by default and never deletes anything.

## What was proven, live

- **Clean baseline.** A read-only run against account 963910216975 (eu-north-1)
  returned no idle candidates, confirming the detector runs end to end against the
  live account with read-only permissions and reports an honest empty result.
- **Detection, tagging and costing (fail then prove).** A throwaway Elastic IP was
  allocated and left unassociated, the classic idle-spend case. The detector then:
  - flagged it (`eip-unassociated`, public IP recorded, no association),
  - estimated the saving at $3.65 per month,
  - applied the review tag `review=idle-candidate`, confirmed by `describe-tags`
    (`ResourceType: elastic-ip`).

  The Elastic IP was released immediately afterwards, so the demo left nothing
  behind. The populated run is in `idle-report.md`.

## What it checks

- Idle EC2 instances (mean CPU below a threshold over a 14 day window, from
  CloudWatch).
- Unattached EBS volumes (`available` state, still billed).
- Unassociated Elastic IPs (billed while idle).

## Controls demonstrated

| Control | How |
| --- | --- |
| Waste detection | Scans EC2, EBS and EIP and reports an estimated monthly saving |
| Safe by default | Read-only; `--apply-tags` only tags, deletion is never automated |
| Least privilege | `cost/iam-policy.json`: read-only describes plus `ec2:CreateTags` restricted to the `review=idle-candidate` tag |
| Human in the loop | Candidates are tagged for review, not removed |
| Standing control | Documented EventBridge plus Lambda schedule turns the one-off into continuous |

## Honest scope

- Savings are estimates from indicative eu-north-1 on-demand list prices held in
  the script; confirm against the bill before acting.
- The scheduled EventBridge and Lambda deployment is documented as the production
  step, not stood up for the portfolio; the read-only run and the fail-then-prove
  demo are the evidence.

## Files

- `idle-report.md`: the detector's own report from the fail-then-prove run.
- `lab-notes.md`: the chronological run.
- Detector and its policy: `cost/idle_resources.py`, `cost/iam-policy.json`,
  `cost/README.md`.
