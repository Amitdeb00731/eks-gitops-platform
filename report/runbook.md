# Platform operations runbook

How to operate the platform, written for an engineer who did not build it. It covers
the routine operations and the two incidents the platform is designed to handle: a bad
release and the loss of a workload. Commands assume the GitLab project as the source of
truth and ArgoCD delivering to the cluster.

## Platform at a glance

- **Source of truth:** the GitLab repository. CI builds, scans and signs images; a
  promote step writes the new image tag back to Git. Nothing is deployed by hand.
- **Delivery:** ArgoCD, app-of-apps pattern. A `root` application owns the child
  applications (the sample app, the rollout, observability, logging). ArgoCD
  reconciles the cluster to Git and self-heals drift.
- **Release safety:** Argo Rollouts runs a canary with an analysis gate on the real
  HTTP success rate.
- **Observability:** Prometheus, Grafana, Loki and Alertmanager, all delivered through
  ArgoCD. Alerts go to email.
- **Backup:** Velero backs up the application namespace to object storage.

## Deploy a new service

1. Add the service's Kubernetes manifests under `kubernetes/` and a child ArgoCD
   application under `kubernetes/argocd/apps/`, pointing at the manifests.
2. Open a merge request. CI runs test, build, scan and sign; the pipeline must be
   green.
3. Merge to the default branch. The promote step writes the built image tag into Git.
4. ArgoCD picks up the new child application and syncs it. Confirm with
   `kubectl -n argocd get applications` (the new app should be `Synced` and `Healthy`).

## Promote a release

Releases are promoted automatically by the canary analysis gate. A change to the
application is merged, CI builds and signs the new image, the tag is written to Git,
and Argo Rollouts brings the new version in as a canary. If the analysis passes, the
rollout promotes to full traffic on its own. To watch it:

```
kubectl argo rollouts get rollout sample-app-rollout -n sample-app --watch
```

To force a promotion past a pause (only when the analysis is healthy and a human has
decided to proceed):

```
kubectl argo rollouts promote sample-app-rollout -n sample-app --full
```

## Respond to a failed rollout

A canary that fails analysis, or an image that cannot start, is aborted automatically:
the canary scales to zero and the stable version keeps serving. No action is required
to stay safe. To diagnose:

```
kubectl argo rollouts get rollout sample-app-rollout -n sample-app
kubectl -n sample-app describe rollout sample-app-rollout
```

Fix the cause in Git (correct the image tag or the code) and merge; the corrected
version comes in through the same canary path. Do not patch the cluster by hand; let
GitOps deliver the fix.

## Read the dashboards

Grafana is delivered by the observability stack. Port-forward and open it:

```
kubectl -n monitoring port-forward svc/kube-prometheus-stack-grafana 3000:80
```

The "Sample App SLO" dashboard carries availability, request rate by response code,
the error-budget burn rate, and the live log stream from Loki on one screen. If a stat
panel looks frozen after an incident, set the time picker to a relative range (for
example "Last 15 minutes") and enable auto-refresh; an absolute range can show a cached
value.

## Follow an alert

Burn-rate alerts are routed by Alertmanager to email. In the lab the mailbox is an
in-cluster sink (Mailpit); in production this is a real relay.

- **SampleAppErrorBudgetBurnFast (critical):** the error budget is burning at roughly
  fourteen times its sustainable rate over both a one-hour and a five-minute window.
  Treat as a live incident: open the dashboard, scope the errors in Loki
  (`{namespace="sample-app"}`), and find the recent change.
- **SampleAppErrorBudgetBurnSlow (warning):** a slower burn over six-hour and
  thirty-minute windows. Investigate, but it is not a page.

Recovery is carried out by handing control back to GitOps (merge the fix), not by
patching the cluster. A resolved email closes the incident once the error ratio drops
back under the threshold.

## Secrets

Application secrets are held in AWS Secrets Manager and pulled into the cluster by the
External Secrets operator through a scoped IRSA role (Phase 6). The secret value is
never in Git. To rotate, update the value in Secrets Manager; the operator refreshes
the Kubernetes secret on its interval, and a pod restart picks up the new value. The
role is scoped to `GetSecretValue` and `DescribeSecret` on the one secret, with
`kms:Decrypt` via the dedicated key.

## Cost review

The cost detector (Phase 7) finds idle EC2 instances, unattached EBS volumes and
unassociated Elastic IPs, estimates the monthly saving and, with `--apply-tags`, tags
candidates `review=idle-candidate`. It never deletes. Run it read-only first:

```
python cost/idle_resources.py --region eu-north-1 --report
```

Review the report, then tag candidates for an owner to action.

## Disaster recovery

Full detail is in `dr/runbook.md`. In short:

1. Backups run on a schedule to object storage (hourly in the standing schedule).
2. To recover a lost namespace: pause ArgoCD (root first, then the children) so
   self-heal cannot mask the restore, delete or confirm the loss, then
   `velero restore create <name> --from-backup <backup> --wait`.
3. Verify the workload, then re-enable ArgoCD to hand control back to Git.

The restore drill was rehearsed and timed: the application namespace was restored in
about four seconds, well inside the fifteen-minute recovery-time objective. The
database side of disaster recovery (snapshots and cross-region copy) is documented as
the production step; the lab application is stateless.

## Escalation

- GitOps is the source of truth: when in doubt, reconcile the cluster to Git rather
  than editing it live.
- Account guardrails (fixed Region, protected security services, multi-factor for
  sensitive deletes) are worked around within policy, never disabled.
