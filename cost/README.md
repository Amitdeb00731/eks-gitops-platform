# Cost optimisation: idle resource detector

`idle_resources.py` finds common sources of wasted AWS spend and reports an
estimated monthly saving. It is read-only by default and never deletes anything;
the most it will do, and only when asked, is tag a resource for a human to review.

## What it checks

- **Idle EC2** instances: running instances whose mean CPU over a look-back
  window (14 days by default) is below a threshold (10 per cent by default), read
  from CloudWatch.
- **Unattached EBS volumes**: volumes left in the `available` state, still billed.
- **Unassociated Elastic IPs**: allocated but attached to nothing, billed while idle.

Each finding carries an estimated monthly saving from the indicative eu-north-1
list prices in `PRICES`. Adjust `PRICES` for another region or a negotiated rate.

## Running it

Read-only (reports, changes nothing):

```
python idle_resources.py --region eu-north-1 --report reports/idle-report.md
```

Tag the candidates for review as well (reversible, adds `review=idle-candidate`):

```
python idle_resources.py --region eu-north-1 --apply-tags
```

Options: `--days`, `--cpu-threshold`, `--tag-key`, `--tag-value`, `--report`,
`--webhook` (or the `COST_REPORT_WEBHOOK` environment variable) to post a one-line
summary to a Slack-style incoming webhook, and `--profile` for a named AWS profile.

Needs `boto3` (`pip install boto3`) and AWS credentials in the environment.

## IAM permissions

The scoped policy is in `iam-policy.json`: read-only describes plus a single
`ec2:CreateTags` allowed only when the tag being set is `review=idle-candidate`,
so the role can never terminate or detach anything.

Read-only run:

- `ec2:DescribeInstances`, `ec2:DescribeVolumes`, `ec2:DescribeAddresses`
- `cloudwatch:GetMetricStatistics`
- `sts:GetCallerIdentity`

Add only for `--apply-tags`:

- `ec2:CreateTags`

## Scheduling (production step)

For a standing control, run the detector on a schedule with an EventBridge rule
invoking a Lambda that runs this logic and posts the report, so an occasional
manual review becomes continuous. For the portfolio a read-only run and a sample
report are enough; the scheduled deployment is the documented production step.

## Safety

The detector tags, it does not delete. Removing a resource stays a separate,
deliberate action a human takes after reviewing the tagged candidates, so a false
positive costs a tag, never data.
