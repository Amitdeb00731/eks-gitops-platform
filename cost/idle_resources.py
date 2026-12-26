#!/usr/bin/env python3
"""Detect idle, wasteful AWS resources and report the monthly saving.

The detector is read-only by default. It finds three common sources of wasted
spend and reports an estimated monthly saving if they were removed:

  * EC2 instances whose average CPU over a look-back window is below a threshold.
  * EBS volumes left in the ``available`` state (unattached, still billed).
  * Elastic IPs with no association (billed while idle).

It never deletes anything. With ``--apply-tags`` it adds a review tag (by default
``review=idle-candidate``) so a human can decide; without it, nothing in the
account changes. Deletion stays a separate, deliberate action.

Prices are indicative eu-north-1 on-demand list prices held in PRICES below;
treat the savings as estimates and adjust PRICES for another region or for a
negotiated rate.

Usage (read-only):
    python idle_resources.py --region eu-north-1

Tag the candidates as well:
    python idle_resources.py --region eu-north-1 --apply-tags

The IAM permissions needed are read-only (ec2:Describe*, cloudwatch:GetMetricStatistics)
plus ec2:CreateTags only when --apply-tags is used.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
import urllib.request
from dataclasses import dataclass, field, asdict

import boto3
from botocore.exceptions import ClientError

HOURS_PER_MONTH = 730

# Indicative eu-north-1 on-demand list prices. Estimates only; adjust as needed.
PRICES = {
    # EBS storage, USD per GB-month, by volume type.
    "ebs_gb_month": {
        "gp3": 0.0836,
        "gp2": 0.0952,
        "io1": 0.1309,
        "io2": 0.1309,
        "st1": 0.0486,
        "sc1": 0.0162,
        "standard": 0.0608,
    },
    "ebs_gb_month_default": 0.10,
    # An unassociated Elastic IP, USD per hour.
    "eip_hour": 0.005,
    # EC2 on-demand, USD per hour, by instance type. Extend as needed.
    "ec2_hour": {
        "t3.nano": 0.0054,
        "t3.micro": 0.0108,
        "t3.small": 0.0216,
        "t3.medium": 0.0432,
        "t3.large": 0.0864,
        "t3.xlarge": 0.1728,
        "m5.large": 0.107,
        "m5.xlarge": 0.214,
        "c5.large": 0.097,
        "c5.xlarge": 0.194,
        "r5.large": 0.141,
    },
}


@dataclass
class Finding:
    kind: str
    resource_id: str
    detail: str
    monthly_saving: float
    saving_known: bool = True
    tagged: bool = False


@dataclass
class Report:
    account: str
    region: str
    generated_at: str
    look_back_days: int
    cpu_threshold: float
    apply_tags: bool
    findings: list = field(default_factory=list)

    @property
    def total_known_saving(self) -> float:
        return round(sum(f.monthly_saving for f in self.findings if f.saving_known), 2)


def _ebs_monthly(size_gb: int, vol_type: str) -> float:
    rate = PRICES["ebs_gb_month"].get(vol_type, PRICES["ebs_gb_month_default"])
    return round(size_gb * rate, 2)


def _eip_monthly() -> float:
    return round(PRICES["eip_hour"] * HOURS_PER_MONTH, 2)


def _ec2_monthly(instance_type: str):
    rate = PRICES["ec2_hour"].get(instance_type)
    if rate is None:
        return None
    return round(rate * HOURS_PER_MONTH, 2)


def find_idle_ec2(ec2, cw, days: int, cpu_threshold: float) -> list:
    """Running instances whose mean CPU over the window is below the threshold."""
    findings = []
    end = dt.datetime.now(dt.timezone.utc)
    start = end - dt.timedelta(days=days)

    reservations = ec2.describe_instances(
        Filters=[{"Name": "instance-state-name", "Values": ["running"]}]
    ).get("Reservations", [])

    for reservation in reservations:
        for inst in reservation.get("Instances", []):
            instance_id = inst["InstanceId"]
            instance_type = inst.get("InstanceType", "unknown")
            stats = cw.get_metric_statistics(
                Namespace="AWS/EC2",
                MetricName="CPUUtilization",
                Dimensions=[{"Name": "InstanceId", "Value": instance_id}],
                StartTime=start,
                EndTime=end,
                Period=86400,
                Statistics=["Average"],
            ).get("Datapoints", [])

            if not stats:
                # No metrics in the window (for example a just-launched instance).
                findings.append(
                    Finding(
                        kind="ec2-no-metrics",
                        resource_id=instance_id,
                        detail=f"{instance_type}, no CPU datapoints in {days}d, review manually",
                        monthly_saving=0.0,
                        saving_known=False,
                    )
                )
                continue

            mean_cpu = sum(p["Average"] for p in stats) / len(stats)
            if mean_cpu < cpu_threshold:
                monthly = _ec2_monthly(instance_type)
                findings.append(
                    Finding(
                        kind="ec2-idle",
                        resource_id=instance_id,
                        detail=f"{instance_type}, mean CPU {mean_cpu:.1f}% over {days}d",
                        monthly_saving=monthly if monthly is not None else 0.0,
                        saving_known=monthly is not None,
                    )
                )
    return findings


def find_unattached_ebs(ec2) -> list:
    findings = []
    volumes = ec2.describe_volumes(
        Filters=[{"Name": "status", "Values": ["available"]}]
    ).get("Volumes", [])
    for vol in volumes:
        vol_id = vol["VolumeId"]
        size = vol.get("Size", 0)
        vol_type = vol.get("VolumeType", "gp3")
        findings.append(
            Finding(
                kind="ebs-unattached",
                resource_id=vol_id,
                detail=f"{size} GiB {vol_type}, status available",
                monthly_saving=_ebs_monthly(size, vol_type),
            )
        )
    return findings


def find_unassociated_eips(ec2) -> list:
    findings = []
    addresses = ec2.describe_addresses().get("Addresses", [])
    for addr in addresses:
        if not addr.get("AssociationId"):
            alloc_id = addr.get("AllocationId", addr.get("PublicIp", "unknown"))
            findings.append(
                Finding(
                    kind="eip-unassociated",
                    resource_id=alloc_id,
                    detail=f"public IP {addr.get('PublicIp', 'unknown')}, no association",
                    monthly_saving=_eip_monthly(),
                )
            )
    return findings


def apply_tags(ec2, findings: list, tag_key: str, tag_value: str) -> None:
    """Tag each finding that maps to a taggable resource id. Reversible."""
    taggable = {"ec2-idle", "ec2-no-metrics", "ebs-unattached", "eip-unassociated"}
    for f in findings:
        if f.kind not in taggable:
            continue
        try:
            ec2.create_tags(
                Resources=[f.resource_id],
                Tags=[{"Key": tag_key, "Value": tag_value}],
            )
            f.tagged = True
        except ClientError as exc:
            print(f"  could not tag {f.resource_id}: {exc}", file=sys.stderr)


def render_markdown(report: Report) -> str:
    lines = [
        "# Idle resource report",
        "",
        f"- Account: {report.account}",
        f"- Region: {report.region}",
        f"- Generated: {report.generated_at}",
        f"- Look-back: {report.look_back_days} days, CPU threshold {report.cpu_threshold}%",
        f"- Mode: {'tags applied' if report.apply_tags else 'read-only (no changes)'}",
        "",
    ]
    if not report.findings:
        lines.append("No idle candidates found.")
        return "\n".join(lines) + "\n"

    lines += [
        f"Estimated monthly saving if all removed: **${report.total_known_saving:.2f}**",
        "",
        "| Type | Resource | Detail | Monthly saving (USD) | Tagged |",
        "| --- | --- | --- | --- | --- |",
    ]
    for f in report.findings:
        saving = f"{f.monthly_saving:.2f}" if f.saving_known else "n/a"
        lines.append(
            f"| {f.kind} | {f.resource_id} | {f.detail} | {saving} | {'yes' if f.tagged else 'no'} |"
        )
    lines.append("")
    lines.append(
        "Savings are estimates from indicative list prices; confirm against the bill "
        "before acting. Each resource is tagged for a human to review, never deleted."
    )
    return "\n".join(lines) + "\n"


def post_webhook(url: str, report: Report) -> None:
    """Post a short summary to a Slack-style incoming webhook, if a URL is given."""
    text = (
        f"*Idle resource report* ({report.region}, account {report.account})\n"
        f"{len(report.findings)} candidate(s), estimated monthly saving "
        f"${report.total_known_saving:.2f}."
    )
    payload = json.dumps({"text": text}).encode("utf-8")
    req = urllib.request.Request(
        url, data=payload, headers={"Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            resp.read()
        print("Posted summary to webhook.")
    except Exception as exc:  # noqa: BLE001 - report and carry on
        print(f"Could not post to webhook: {exc}", file=sys.stderr)


def build_report(session, args) -> Report:
    ec2 = session.client("ec2", region_name=args.region)
    cw = session.client("cloudwatch", region_name=args.region)
    account = session.client("sts", region_name=args.region).get_caller_identity()["Account"]

    findings = []
    findings += find_idle_ec2(ec2, cw, args.days, args.cpu_threshold)
    findings += find_unattached_ebs(ec2)
    findings += find_unassociated_eips(ec2)

    report = Report(
        account=account,
        region=args.region,
        generated_at=dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%SZ"),
        look_back_days=args.days,
        cpu_threshold=args.cpu_threshold,
        apply_tags=args.apply_tags,
        findings=findings,
    )

    if args.apply_tags:
        apply_tags(ec2, findings, args.tag_key, args.tag_value)

    return report


def parse_args(argv=None):
    p = argparse.ArgumentParser(description="Detect idle AWS resources and report the saving.")
    p.add_argument("--region", default="eu-north-1", help="AWS region to scan.")
    p.add_argument("--days", type=int, default=14, help="CPU look-back window in days.")
    p.add_argument(
        "--cpu-threshold",
        type=float,
        default=10.0,
        help="Mean CPU percent below which an instance is idle.",
    )
    p.add_argument(
        "--apply-tags",
        action="store_true",
        help="Tag candidates for review. Omit for a read-only run.",
    )
    p.add_argument("--tag-key", default="review", help="Tag key to apply.")
    p.add_argument("--tag-value", default="idle-candidate", help="Tag value to apply.")
    p.add_argument("--report", default=None, help="Path to write the Markdown report.")
    p.add_argument(
        "--webhook",
        default=os.environ.get("COST_REPORT_WEBHOOK"),
        help="Optional Slack-style webhook URL (or set COST_REPORT_WEBHOOK).",
    )
    p.add_argument("--profile", default=None, help="Optional AWS named profile.")
    return p.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)
    session = boto3.Session(profile_name=args.profile) if args.profile else boto3.Session()

    try:
        report = build_report(session, args)
    except ClientError as exc:
        print(f"AWS error: {exc}", file=sys.stderr)
        return 1

    markdown = render_markdown(report)
    print(markdown)

    if args.report:
        os.makedirs(os.path.dirname(os.path.abspath(args.report)), exist_ok=True)
        with open(args.report, "w", encoding="utf-8") as fh:
            fh.write(markdown)
        print(f"Report written to {args.report}")

    if args.webhook:
        post_webhook(args.webhook, report)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
