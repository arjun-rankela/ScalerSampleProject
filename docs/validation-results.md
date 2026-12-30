# Validation and results

## Evidence status

The learner reports completing the assessment but did not retain screenshots. The original project archive contains only starter code and tests. Final repository contents and account-specific terminal output were not available for independent verification in preparing this document.

This file is a reproducible test record and evidence worksheet, not a claim that the tests were executed again. Historical walkthrough outputs from a different account should not be submitted as this learner's proof. Save genuine output if it is still available. Do not recreate paid resources solely to obtain screenshots unless the assessment owner approves the cost.

| Assessment check | Expected result | Observed evidence for submitting learner |
|---|---|---|
| Task 1: Docker build and API | Versioned image; non-root; API works | Not independently verified |
| Task 2: Infrastructure | Terraform state in S3; EKS nodes Ready; metrics available; private RDS | Not independently verified |
| Task 3: v1 inconsistency | Task differs across Pods and disappears on restart | Not independently verified |
| 5.1 Persistence | Tasks survive Deployment restart | Output not retained/verified |
| 5.2 Consistency | Both replicas return identical task lists | Output not retained/verified |
| 5.3 Failed rollout | New Pods remain unready; old Pods continue serving; recovery succeeds | Output not retained/verified |
| 5.4 Allowed ingress | tools client receives HTTP 200 | Output not retained/verified |
| 5.5 Blocked ingress | default client times out | Output not retained/verified |
| 5.6 External egress | DNS resolves but external connection fails | Output not retained/verified |
| 5.7 Readiness | Database block causes readiness 503, liveness 200, unchanged restart counts; recovery succeeds | Output not retained/verified |
| 5.8 Autoscaling | HPA scales above 2 under load and returns to 2 after load stops | Output not retained/verified |
| Task 6: Cleanup | Project resources removed; no remaining project charges from idle resources | Output not retained/verified |

## Before testing

The following Bash commands assume a running assessment cluster and a configured, authorized kubectl context. The failure tests intentionally disrupt a development environment. Run one at a time, restore the configuration, and confirm recovery before continuing. Do not run them against production.

```bash
export AWS_DEFAULT_REGION=ap-south-1
export AWS_PAGER=""
aws sts get-caller-identity
kubectl config current-context
kubectl get nodes -o wide
kubectl top nodes
kubectl get pods,svc,hpa,networkpolicy -n task-board
kubectl get deploy task-board -n task-board \
  -o jsonpath='{.spec.template.spec.containers[*].image}{"\n"}'
```

The following variables identify the expected resources. Check actual names and adjust them if needed:

```bash
NS=task-board
DEPLOY=task-board
SELECTOR=app=task-board
SVC_URL=http://task-board.task-board.svc.cluster.local
kubectl get configmap -n "$NS"
kubectl get deployment "$DEPLOY" -n "$NS" -o jsonpath='{.spec.template.spec.containers[*].envFrom}{"\n"}'
CM=task-board-config  # replace with actual ConfigMap name
if [ -d k8s ]; then K8S_DIR=k8s; else K8S_DIR=kubernetes; fi
```

For internal request tests, define reusable shell functions. They use the Python standard library already in the application image and avoid assuming curl is installed there. Read-only list requests run against a single Pod's localhost address.

```bash
list_tasks() {
  kubectl exec -n "$NS" "$1" -- python -c '
import json, urllib.request
with urllib.request.urlopen("http://127.0.0.1:8080/api/tasks", timeout=5) as r:
    rows = json.load(r)
print(json.dumps(rows, sort_keys=True))
'
}
create_task() {
  kubectl exec -n "$NS" "$1" -- python -c '
import json, urllib.request, sys
body = json.dumps({"title": sys.argv[1]}).encode()
req = urllib.request.Request("http://127.0.0.1:8080/api/tasks",
    data=body, headers={"Content-Type":"application/json"}, method="POST")
with urllib.request.urlopen(req, timeout=5) as r:
    print(r.status, r.read().decode())
' "$2"
}
list_running_pods() {
  kubectl get pods -n "$NS" -l "$SELECTOR" \
    --field-selector=status.phase=Running \
    -o jsonpath='{.items[*].metadata.name}'
}
check_probes() {
  kubectl exec -n "$NS" "$1" -- python -c '
import urllib.request, urllib.error
for endpoint in ("/healthcheck","/readyz"):
    try:
        with urllib.request.urlopen("http://127.0.0.1:8080"+endpoint, timeout=10) as r:
            print(endpoint, r.status, r.read().decode())
    except urllib.error.HTTPError as e:
        print(endpoint, e.code, e.read().decode())
'
}
```

## Preliminary checks — Terraform and private RDS

From the main Terraform directory:

```bash
terraform fmt -check -recursive
terraform validate
terraform state list
terraform output
# Replace the placeholders with the actual backend bucket and state key.
aws s3api get-bucket-versioning --bucket "<state-bucket>"
aws s3api get-bucket-encryption --bucket "<state-bucket>"
aws s3api get-public-access-block --bucket "<state-bucket>"
aws s3api head-object --bucket "<state-bucket>" --key "<state-key>" \
  --query '{LastModified:LastModified,ServerSideEncryption:ServerSideEncryption}'
```

Do not download or share the state file as evidence. It may contain secrets. Verify the node group status, VPC CNI enforcement and database properties:

```bash
aws eks list-nodegroups --cluster-name task-board-eks
aws eks list-addons --cluster-name task-board-eks
aws eks describe-addon --cluster-name task-board-eks --addon-name vpc-cni \
  --query 'addon.configurationValues'
aws rds describe-db-instances --db-instance-identifier task-board-db \
  --query 'DBInstances[0].{Status:DBInstanceStatus,Public:PubliclyAccessible,Encrypted:StorageEncrypted,Class:DBInstanceClass,Storage:AllocatedStorage}'
```

From a ready v2 application Pod, test TCP connectivity to RDS using its non-secret environment setting.

```bash
POD=$(list_running_pods | awk '{print $1}')
kubectl exec -n "$NS" "$POD" -- python -c '
import os,socket
with socket.create_connection((os.environ["DB_HOST"],int(os.getenv("DB_PORT","5432"))),timeout=5):
    print("PostgreSQL TCP connection succeeded")
'
```

From a laptop outside the VPC (PowerShell), use the actual RDS endpoint:

```powershell
Test-NetConnection -ComputerName "<rds-hostname>" -Port 5432
```

Expected: connection succeeds inside the authorized Pod, fails outside the VPC. Record both genuine outputs. A timeout outside alone is not proof of the exact security group rule; verify the SG and PubliclyAccessible setting as well.

## Task 3.1 — Original v1 baseline

Run this only with the in-memory v1 image deployed to two ready replicas, before the database migration. Do not overwrite a verified v2 environment just to recreate historical evidence.

```bash
kubectl rollout status deployment/"$DEPLOY" -n "$NS"
kubectl get pods -n "$NS" -l "$SELECTOR"
POD1=$(list_running_pods | awk '{print $1}')
POD2=$(list_running_pods | awk '{print $2}')
list_tasks "$POD1"
list_tasks "$POD2"
create_task "$POD1" "v1 memory demonstration"
list_tasks "$POD1"
list_tasks "$POD2"
kubectl rollout restart deployment/"$DEPLOY" -n "$NS"
kubectl rollout status deployment/"$DEPLOY" -n "$NS" --timeout=5m
for POD in $(list_running_pods); do
  echo "===== $POD ====="; list_tasks "$POD"
done
```

Expected: the new task appears only in Pod 1 and disappears when the Deployment replaces the old processes. The v1 data structure belongs to each process.

---

## 5.1 — Persistence after restart

Begin with v2 deployed, all replicas ready, and RDS available.

```bash
kubectl rollout status deployment/"$DEPLOY" -n "$NS" --timeout=5m
POD=$(list_running_pods | awk '{print $1}')
MARKER="Persistence test $(date -u +%Y%m%dT%H%M%SZ)"
create_task "$POD" "$MARKER"
echo "Before restart: $POD"; list_tasks "$POD"
kubectl rollout restart deployment/"$DEPLOY" -n "$NS"
kubectl rollout status deployment/"$DEPLOY" -n "$NS" --timeout=5m
kubectl get pods -n "$NS" -l "$SELECTOR"
for POD in $(list_running_pods); do
  echo "After restart: $POD"; list_tasks "$POD"
done
```

**Expected:** the same task ID and title appear after Pods are replaced. Record the old and new Pod names and responses. A successful rollout alone is not a persistence test.

## 5.2 — Cross-replica data consistency

Wait until at least two v2 Pods are ready and no old Pods are terminating. Avoid concurrent task mutations while taking the comparison.

```bash
POD1=$(list_running_pods | awk '{print $1}')
POD2=$(list_running_pods | awk '{print $2}')
create_task "$POD1" "Replica consistency $(date -u +%Y%m%dT%H%M%SZ)"
for POD in $(list_running_pods); do
  echo "===== $POD ====="; list_tasks "$POD"
done
```

**Expected:** each individual Pod returns the same task records, including the new task. Compare ID, title and done status; list order may be normalized if the API does not guarantee it.

## 5.3 — Failed rollout and recovery

Confirm the Deployment's rolling-update configuration keeps old replicas available and that enough capacity exists for a new Pod. The application must run its HTTP server even if PostgreSQL is unavailable at startup.

```bash
kubectl get deployment "$DEPLOY" -n "$NS" \
  -o jsonpath='{.spec.strategy}{"\n"}'
GOOD_HOST=$(kubectl get configmap "$CM" -n "$NS" -o jsonpath='{.data.DB_HOST}')
# Stop if GOOD_HOST is empty or the ConfigMap name is wrong.
test -n "$GOOD_HOST" && printf '%s\n' "Original DB_HOST saved."
```

Only proceed once the saved hostname is valid.

```bash
kubectl patch configmap "$CM" -n "$NS" --type merge \
  -p '{"data":{"DB_HOST":"nonexistent-db.invalid"}}'
kubectl rollout restart deployment/"$DEPLOY" -n "$NS"
kubectl rollout status deployment/"$DEPLOY" -n "$NS" --timeout=90s
kubectl get pods,replicaset -n "$NS"
kubectl get endpointslices -n "$NS" -l kubernetes.io/service-name=task-board
kubectl run rollout-client -n tools --image=curlimages/curl:8.12.1 \
  --restart=Never --rm -i --command -- \
  curl --max-time 10 -fsS "$SVC_URL/api/tasks"
```

Identify a **new** running but unready Pod from the listing and use `check_probes <new-pod-name>` to show 200 for liveness and 503 for readiness. The rollout status command is expected to time out while the new Pods stay unready.

Restore immediately:

```bash
PATCH=$(python3 -c 'import json,sys; print(json.dumps({"data":{"DB_HOST":sys.argv[1]}}))' "$GOOD_HOST")
kubectl patch configmap "$CM" -n "$NS" --type merge -p "$PATCH"
kubectl rollout restart deployment/"$DEPLOY" -n "$NS"
kubectl rollout status deployment/"$DEPLOY" -n "$NS" --timeout=5m
kubectl get pods -n "$NS"
```

**Expected:** old ready replicas continue answering the Service, new replicas run but do not pass readiness, then the corrected rollout succeeds. A CrashLoopBackOff instead of a running, unready Pod is a failure of the required startup behavior.

## 5.4 — NetworkPolicy allows tools

```bash
kubectl run tools-check -n tools --image=curlimages/curl:8.12.1 \
  --restart=Never --rm -i --command -- \
  curl --max-time 10 -sS -i "$SVC_URL/healthcheck"
```

**Expected:** HTTP 200. This is a direct client Pod-to-Service request, not port-forwarding.

## 5.5 — NetworkPolicy blocks default namespace

```bash
kubectl run default-check -n default --image=curlimages/curl:8.12.1 \
  --restart=Never --rm -i --command -- \
  curl --connect-timeout 5 --max-time 10 -sS -i "$SVC_URL/healthcheck"
```

**Expected:** connection times out with a nonzero curl exit status. Default namespace DNS should still resolve the Service. An image pull error, DNS failure or an unavailable Service does not demonstrate policy enforcement; first confirm the tools client can connect.

## 5.6 — NetworkPolicy blocks arbitrary external egress

First confirm that a tools client can reach the external test endpoint (a control test). Then use an application Pod to check DNS and attempt the same connection.

```bash
kubectl run egress-control -n tools --image=curlimages/curl:8.12.1 \
  --restart=Never --rm -i --command -- \
  curl --connect-timeout 5 --max-time 10 -I https://example.com
POD=$(list_running_pods | awk '{print $1}')
kubectl exec -n "$NS" "$POD" -- python -c '
import socket
host="example.com"
print("DNS:",socket.getaddrinfo(host,443,type=socket.SOCK_STREAM))
try:
    with socket.create_connection((host,443),timeout=5):
        print("UNEXPECTED: external connection allowed")
except OSError as exc:
    print("External TCP connection failed:",type(exc).__name__,str(exc))
'
```

**Expected:** DNS succeeds but the application Pod cannot open an external TCP connection. Confirm the control succeeds; if the public test site itself is unavailable, the result is inconclusive. No actual customer data is sent.

## 5.7 — Database-aware readiness

Verify that the default-deny policy and DNS allowance exist, and that no other policy permits PostgreSQL egress. Capture restart counts before the test.

```bash
kubectl get pods -n "$NS"
kubectl get networkpolicy -n "$NS"
POD=$(list_running_pods | awk '{print $1}')
check_probes "$POD"
kubectl delete networkpolicy allow-postgres-egress -n "$NS"
kubectl get pods -n "$NS" -w
```

Once the readiness probe marks the Pods unready, stop the watch with Ctrl+C. Use direct Pod exec, not the Service, because the Service may now have no ready endpoints.

```bash
kubectl get pods -n "$NS"
for POD in $(list_running_pods); do
  echo "===== $POD ====="; check_probes "$POD"
done
```

Restore the actual reviewed PostgreSQL policy file even if the test fails:

```bash
kubectl apply -f "$K8S_DIR/network-policies/allow-postgres-egress.yaml"
kubectl get pods -n "$NS" -w
# Stop the watch when ready. Then:
kubectl get pods -n "$NS"
for POD in $(list_running_pods); do
  echo "===== $POD ====="; check_probes "$POD"
done
```

**Expected:** readiness is 503 while DB access is blocked, liveness remains 200, Pod restart counts do not increase, and readiness recovers when the policy returns. Capture before, during and after. Keep the outage brief.

## 5.8 — Horizontal Pod Autoscaling

Ensure the HPA is configured for 2–5 replicas and 60% average CPU utilization, Metrics Server is healthy, and CPU requests exist on the application containers.

```bash
kubectl get hpa -n "$NS"
kubectl top pods -n "$NS"
kubectl get pods -n "$NS"
```

Use a temporary client in tools to generate bounded concurrent requests to the Service. This is an isolated assessment workload, not an external load test. The example uses 16 workers for up to four minutes; adjust cautiously if the cluster cannot provide sufficient test traffic.

```bash
kubectl run load-generator -n tools --image=python:3.13-slim \
  --restart=Never --command -- python -u -c '
import concurrent.futures,time,urllib.request
deadline=time.monotonic()+240
url="http://task-board.task-board.svc.cluster.local/healthcheck"
def worker():
    count=0
    while time.monotonic()<deadline:
        try:
            with urllib.request.urlopen(url,timeout=5) as r:
                r.read()
            count+=1
        except Exception:
            time.sleep(0.1)
    return count
with concurrent.futures.ThreadPoolExecutor(max_workers=16) as executor:
    print("Successful requests:",sum(executor.map(lambda _: worker(),range(16))))
'
kubectl get hpa -n "$NS" -w
```

In a separate terminal, capture:

```bash
kubectl top pods -n task-board
kubectl get pods -n task-board
kubectl describe hpa -n task-board
```

Stop the test early by deleting the load generator if necessary; otherwise remove the completed Pod when the bounded load ends.

```bash
kubectl delete pod load-generator -n tools --ignore-not-found
kubectl get hpa -n task-board -w
```

**Expected:** CPU rises above target and HPA scales beyond two replicas, at most five. Once load stops, utilization drops, then replicas return to two after the configured downscale stabilization period (commonly several minutes). Record the actual counts, CPU readings and both scale directions. If scale-in is not observed, mark the check partial, not passed.

---

## Recording outputs

For every test, retain the date, command, actual output and outcome. Update the evidence-status table only after collecting real output. Example worksheet (not a test result):

```text
Check: 5.1 Persistence
Date/time:
Command(s):
Observed output:
Expected result: task survives Pod replacement.
Outcome: Not verified / Pass / Fail / Inconclusive
Notes:
```

Use text files in [evidence/](evidence/README.md). Never include credentials, access tokens, raw Terraform state, or Secret data.
