# Phase 7 lab notes: cost optimisation automation

Account 963910216975, region eu-north-1. The detector is `cost/idle_resources.py`
(boto3), run from Git Bash with read-only credentials for the account.

## Run

1. **Baseline, read-only.** Ran the detector with no flags against the account. It
   described EC2 instances, EBS volumes and Elastic IPs, read CloudWatch CPU over
   the 14 day window, and reported no idle candidates. Nothing in the account
   changed. This confirms the detector works end to end and returns an honest empty
   result when there is no waste.

2. **Fail then prove.** To show the detector actually catches waste, allocated a
   throwaway Elastic IP and left it unassociated:

   ```
   ALLOC=$(aws ec2 allocate-address --region eu-north-1 --domain vpc --query AllocationId --output text)
   ```

   Ran the detector with `--apply-tags`. It flagged the Elastic IP as
   `eip-unassociated`, estimated the saving at $3.65 per month, and applied the tag
   `review=idle-candidate`. `describe-tags` confirmed the tag on the allocation
   (`ResourceType: elastic-ip`). The populated report is `idle-report.md`.

3. **Cleanup.** Released the Elastic IP:

   ```
   aws ec2 release-address --region eu-north-1 --allocation-id $ALLOC
   ```

   `describe-addresses` then returned an empty list, so the demo left nothing
   behind. Total cost of the demonstration was a few minutes of one idle public IP.

## Notes

- The detector never deletes. With `--apply-tags` it adds one review tag; without
  it, it only reports. Removing a tagged resource stays a separate, deliberate
  action, so a false positive costs a tag, never data.
- Savings come from indicative eu-north-1 list prices in the script's `PRICES`
  table; they are estimates to be confirmed against the bill.
- The production form is an EventBridge rule invoking a Lambda that runs this
  logic on a schedule and posts the report, which is documented in
  `docs/07-cost-optimisation.md` and `cost/README.md` but not deployed for the
  portfolio.
