# Phase 7: cost-optimisation automation

**Tier:** built. The detector is written, validated read-only against the account,
and demonstrated catching and tagging a real idle resource; the scheduled
deployment is documented as the production step.

**Goal:** find wasted spend automatically, tag it for review, and report the
saving, without deleting anything.

**Risk and resilience framing:** cost governance and waste control. A bank watches
cloud spend as a managed cost; automated detection turns an occasional manual
review into a standing control, with a human still deciding what is removed.

## What it does

`cost/idle_resources.py` (boto3) scans one region and finds:

- EC2 instances whose mean CPU over a look-back window (14 days by default) is
  below a threshold (10 per cent by default), read from CloudWatch.
- EBS volumes in the `available` state (unattached, still billed).
- Elastic IPs with no association (billed while idle).

For each finding it estimates the monthly saving from indicative eu-north-1 list
prices held in the script, prints a table, and writes a Markdown report.

## Steps

1. **Read-only run.** Reports and changes nothing:

   ```
   python cost/idle_resources.py --region eu-north-1 --report evidence/phase7/idle-report.md
   ```

2. **Tag, do not delete.** With `--apply-tags` the script adds `review=idle-candidate`
   to each candidate so a human decides. Deletion stays a separate, deliberate step.

   ```
   python cost/idle_resources.py --region eu-north-1 --apply-tags
   ```

3. **Report.** The Markdown report lists each resource, its detail, the estimated
   monthly saving, and whether it was tagged. An optional `--webhook` (or the
   `COST_REPORT_WEBHOOK` environment variable) posts a one-line summary to a
   Slack-style incoming webhook; it is off by default, so the demo needs no
   credential.

4. **Schedule (production step).** An EventBridge rule invoking a Lambda runs the
   detector on a schedule and posts the report, turning the one-off into a standing
   control. For the portfolio a read-only run and the demonstration below are
   enough; the scheduled deployment is the documented production step.

## Least privilege

The scoped policy is `cost/iam-policy.json`: read-only describes
(`ec2:Describe*` for instances, volumes and addresses, `cloudwatch:GetMetricStatistics`,
`sts:GetCallerIdentity`) plus a single `ec2:CreateTags` allowed only when the tag
being set is `review=idle-candidate`. The detector can never terminate or detach.

## Fail then prove

- **Clean baseline:** a read-only run returned no idle candidates against the
  account, an honest empty result.
- **Caught and tagged a real one:** a throwaway Elastic IP allocated and left
  unassociated was flagged by the detector (estimated $3.65 per month), tagged
  `review=idle-candidate` (confirmed with `aws ec2 describe-tags`), then released
  so nothing was left behind.

  ```
  ALLOC=$(aws ec2 allocate-address --region eu-north-1 --domain vpc --query AllocationId --output text)
  python cost/idle_resources.py --region eu-north-1 --apply-tags --report evidence/phase7/idle-report.md
  aws ec2 describe-tags --region eu-north-1 --filters "Name=resource-id,Values=$ALLOC"
  aws ec2 release-address --region eu-north-1 --allocation-id $ALLOC
  ```

## Evidence (`evidence/phase7/`)

- `idle-report.md`: the detector's report from the fail-then-prove run.
- `README.md` and `lab-notes.md`: what was proven and the chronological run.

## Done checklist

- [x] Detector written and validated read-only
- [x] Findings tagged, not deleted
- [x] Report produced (Markdown; webhook optional)
- [x] Scheduled deployment documented as the production step

**Next, Phase 8:** back up the platform and prove it can be restored.
