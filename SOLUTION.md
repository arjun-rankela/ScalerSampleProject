# DevOps Task Board — Solution

## 1. Project overview

The DevOps Task Board is a Python HTTP application with an HTML, CSS and JavaScript frontend. It lets a user view, create, complete and delete tasks. This assessment takes the original application from an in-memory implementation to a containerized, multi-replica application backed by PostgreSQL on Amazon RDS.

The target environment uses AWS Mumbai (`ap-south-1`), Terraform for infrastructure, a private EKS worker node group, a public container registry or ECR, a ClusterIP Service, network policies and a Horizontal Pod Autoscaler (HPA).

The original application has two weaknesses: its tasks disappear when a process restarts, and replicas maintain separate task lists. Moving tasks to a shared PostgreSQL database addresses both.

**Documentation status:** The learner reports completing the project. This document describes the implementation approach and repeatable checks based on the supplied assessment README and historical walkthrough. Account-specific deployment outputs for the submitting learner were not supplied or independently verified. No screenshots or fabricated command outputs are included. Refer to [validation results](docs/validation-results.md) for the evidence status and instructions for collecting genuine results.

## 2. Architecture

![Target architecture](docs/architecture.png)

The diagram represents the assessment's target design, not a live AWS console view. See [Architecture and design](docs/architecture.md) for subnet layout, traffic flow and security decisions.

## 3. Repository organization

The assessment recommends the following organization. Keep existing application and infrastructure files in their current paths; if your manifests are under `kubernetes/` instead of `k8s/`, use that directory in the commands.

```text
ScalerSampleProject/
├── devops-task-board/
│   ├── app.py
│   ├── database.py              # if using a separate database module
│   ├── requirements.txt         # PostgreSQL dependency
│   ├── index.html
│   └── static/
├── terraform/
│   ├── bootstrap/              # S3 state backend
│   ├── backend.tf
│   ├── versions.tf
│   ├── providers.tf
│   ├── variables.tf
│   ├── network.tf
│   ├── iam.tf
│   ├── eks.tf
│   ├── security.tf
│   ├── rds.tf
│   └── outputs.tf
├── k8s/                        
│   ├── v1/
│   ├── v2/
│   └── network-policies/
├── docs/
│   ├── architecture.png
│   ├── architecture.md
│   ├── validation-results.md
│   ├── theory-answers.md
│   ├── troubleshooting.md
│   ├── cleanup.md
│   └── evidence/
│       └── README.md
├── Dockerfile                  # may instead be in devops-task-board/
├── .dockerignore                # belongs in the Docker build context
├── .gitignore
├── SOLUTION.md
└── readme.md
```

This is a logical layout, not a verified inventory of the learner's submitted fork. This documentation bundle does not replace application code, Terraform or Kubernetes manifests.

## 4. Prerequisites and initial setup

- Git, Docker, Terraform (1.10 or later if using native S3 locking), AWS CLI v2 and kubectl.
- An authorized AWS identity with permission for the resources described in the assignment.
- A container registry account if using Docker Hub; a Terraform-managed repository if using ECR.
- An AWS Budget alert and sufficient account quota/credits.

Commands below use Bash in AWS CloudShell or a local Bash shell. Docker builds can be run on the local machine with Docker Desktop. PowerShell users should use `curl.exe` and adapt Bash variable syntax. Verify the region and identity before creating or deleting anything.

```bash
git clone <your-fork-url>
cd ScalerSampleProject
git status
export AWS_REGION=ap-south-1
export AWS_DEFAULT_REGION=ap-south-1
export AWS_PAGER=""
aws sts get-caller-identity
git --version
docker --version
terraform version
kubectl version --client
```

Set the actual registry path, without a tag. Do not paste credentials in documentation or commit them to Git.

```bash
export IMAGE_REPO="<dockerhub-username>/devops-task-board"
```

## 5. Task 1 — Containerize and publish the original application

Use a minimal supported Python slim base, exclude unnecessary files from the build context with `.dockerignore`, run as a dedicated non-root account, send logs to stdout/stderr and expose TCP 8080. The original application does not require third-party Python dependencies.

To reproduce v1, use the original in-memory code revision and its matching Dockerfile. Do not build v1 from the final PostgreSQL version or overwrite an existing release tag. The following example assumes the Dockerfile is in the application directory.

```bash
cd devops-task-board
docker build -t devops-task-board:v1 .
docker run -d --name task-board-v1 -p 8080:8080 devops-task-board:v1
docker images devops-task-board
docker exec task-board-v1 id
docker logs task-board-v1
curl -fsS http://localhost:8080/healthcheck
curl -fsS http://localhost:8080/readyz
curl -fsS http://localhost:8080/api/tasks
curl -fsS -X POST http://localhost:8080/api/tasks \
  -H 'Content-Type: application/json' -d '{"title":"Container validation"}'
```

Open `http://localhost:8080`; verify the new task appears. The image size, effective user and successful HTTP responses are useful evidence.

```bash
docker login
docker tag devops-task-board:v1 "$IMAGE_REPO:v1"
docker push "$IMAGE_REPO:v1"
docker stop task-board-v1
docker rm task-board-v1
cd ..
```

If the Dockerfile lives in the repository root, build there instead and use the matching context. A private registry requires configured pull credentials; a public Docker Hub image does not.

## 6. Task 2 — Provision infrastructure with Terraform

### 6.1 Remote state

Create the S3 backend before the main infrastructure. The bootstrap uses its own local state (or a separate pre-existing backend); keep that state secure and available for teardown. Configure bucket versioning, encryption and blocking of public access.

```bash
cd terraform/bootstrap
terraform init
terraform fmt -check
terraform validate
terraform plan -out=bootstrap.tfplan
terraform apply bootstrap.tfplan
```

Use the actual bootstrap bucket name and region in the main Terraform backend. Native S3 locking requires `use_lockfile = true` and the appropriate IAM permissions for the state and lock objects. Do not commit the bootstrap state, plan files or credentials.

### 6.2 Main infrastructure

The network is `10.0.0.0/16` across two Availability Zones. Terraform provisions a public subnet with NAT, two private worker subnets, two private RDS subnets, route tables, security groups and IAM roles. It provisions an EKS managed node group and the four required add-ons, plus a private PostgreSQL instance with encrypted storage.

Before applying, select a Kubernetes version in EKS standard support and verify the requested instance types are available in the authorized account. The assignment specifies `t3.medium` workers (2 minimum, 2 desired, 3 maximum). If that type is rejected by the account's free-tier restrictions, document and obtain approval for any substitute rather than silently changing the requirement.

```bash
cd ..
# Prepare terraform.tfvars from terraform.tfvars.example.
# Supply sensitive variables securely; never commit the real file.
terraform init
terraform fmt -check -recursive
terraform validate
terraform plan -out=deployment.tfplan
# Review the plan and cost implications before applying.
terraform apply deployment.tfplan
terraform state list
terraform output
aws eks update-kubeconfig --region "$AWS_REGION" --name task-board-eks
kubectl get nodes -o wide
kubectl top nodes
kubectl get pods -n kube-system
```

Use the actual output names in your Terraform configuration. Do not export sensitive Terraform values or state as evidence. Verify bucket versioning, encryption and public-access settings, and confirm the main state object is in S3.

Check network connectivity to RDS from a Pod and from your laptop as described in [validation results](docs/validation-results.md). Verify that the RDS security group authorizes only the group attached to worker nodes on TCP 5432.

## 7. Task 3 — Migrate to PostgreSQL

### 7.1 Establish the baseline

Deploy the v1 image with two replicas and no database. Create a task on one Pod, compare each Pod's task list separately, then restart the Deployment. Because the original list is stored inside each Python process, the task should be missing from the other replica and disappear when the original process is replaced.

Use the per-Pod procedure in [validation results](docs/validation-results.md). Do not use one Service port-forward to claim that every Pod was tested.

### 7.2 Upgrade the application

Replace the in-memory task list and ID counter with PostgreSQL-backed operations. Preserve the existing JSON and HTTP API contract:

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/` | Dashboard |
| GET | `/healthcheck` | Process liveness |
| GET | `/readyz` | Database-aware readiness |
| GET | `/api/tasks` | Read tasks |
| POST | `/api/tasks` | Create task |
| PATCH | `/api/tasks/<id>` | Change completion state |
| DELETE | `/api/tasks/<id>` | Delete task |

Use parameterized SQL, database-generated IDs, committed transactions and repeatable schema initialization. Handle simultaneous initialization safely (for example, serialize initialization with a PostgreSQL advisory lock in a transaction). Never drop data during startup. Use bounded connection attempts and keep retrying in the background until the database becomes available; the HTTP server must continue serving liveness during an outage. Readiness returns 503 until initialization and database connectivity succeed. Avoid logging the password or a connection string that embeds it.

The final application must load settings through environment variables:

| Variable | Source | Value |
|---|---|---|
| DB_HOST | ConfigMap | Actual RDS hostname |
| DB_PORT | ConfigMap | 5432 |
| DB_NAME | ConfigMap | taskboard |
| DB_SSLMODE | ConfigMap | require |
| DB_USER | Secret | Actual database username |
| DB_PASSWORD | Secret | Actual database password |

Add the PostgreSQL client dependency to the application's requirements and include it in the final container image. Build and publish v2 from the migrated source.

```bash
cd devops-task-board
docker build -t devops-task-board:v2 .
docker tag devops-task-board:v2 "$IMAGE_REPO:v2"
docker push "$IMAGE_REPO:v2"
cd ..
```

The final source and registry contents must be checked in the actual fork. In particular, a startup routine that exits after a fixed number of database retries does not fully meet the assessment.

## 8. Task 4 — Deploy and secure the v2 application

Set the directory based on the real repository structure. Review all manifests, especially the namespace, image name, ConfigMap name, Secret reference and database subnet CIDRs.

```bash
if [ -d k8s ]; then K8S_DIR=k8s; else K8S_DIR=kubernetes; fi
find "$K8S_DIR" -type f | sort
kubectl create namespace task-board --dry-run=client -o yaml | kubectl apply -f -
kubectl create namespace tools --dry-run=client -o yaml | kubectl apply -f -
```

Create the real database Secret outside Git. In Bash, read the values without echoing the password, then pass them to kubectl. Do not enable shell tracing or share the rendered Secret.

```bash
read -rp 'Database username: ' DB_USER
read -rsp 'Database password: ' DB_PASSWORD; echo
kubectl create secret generic task-board-db -n task-board \
  --from-literal=DB_USER="$DB_USER" \
  --from-literal=DB_PASSWORD="$DB_PASSWORD" \
  --dry-run=client -o yaml | kubectl apply -f -
unset DB_USER DB_PASSWORD
```

Apply the reviewed ConfigMap, Deployment and Service manifests individually or as a directory only if it contains no real/placeholder Secret to overwrite the live one. For example, if `v2/` has only the intended deployable manifests:

```bash
kubectl apply -f "$K8S_DIR/v2/"
kubectl rollout status deployment/task-board -n task-board --timeout=5m
kubectl get deploy,pods,svc -n task-board -o wide
```

The Deployment uses at least two replicas initially, readiness and liveness HTTP probes, CPU and memory requests/limits, and rolling updates. Set `maxUnavailable: 0` and `maxSurge: 1` for the availability demonstration, subject to node capacity.

The Service must be ClusterIP, not LoadBalancer, mapping port 80 to container port 8080. Access the dashboard temporarily:

```bash
kubectl port-forward -n task-board svc/task-board 8080:80
```

The VPC CNI must have NetworkPolicy enforcement enabled. Apply the DNS, PostgreSQL and tools ingress allow rules before the default-deny rule to minimize interruption when transitioning an already-running workload. Then confirm all four policies are present. Ensure the RDS subnet CIDRs in the policy match Terraform.

```bash
kubectl apply -f "$K8S_DIR/network-policies/"
kubectl get networkpolicy -n task-board
kubectl get pods -n task-board
```

Apply the HPA manifest from its actual repository path if it was not already included in v2. It should target the Deployment with min 2, max 5 and 60% average CPU utilization. Once the HPA manages scale, remove `spec.replicas` from the maintained Deployment manifest (coordinate the transition so the existing replica count is not unintentionally reset).

```bash
kubectl get hpa -n task-board
kubectl top pods -n task-board
kubectl get pods,svc,hpa,networkpolicy -n task-board
kubectl logs -n task-board deployment/task-board --tail=20
```

## 9. Task 5 — Verification and results

The required checks are persistence, cross-replica consistency, failed rollout recovery, allowed ingress, blocked ingress, blocked external egress, database-aware readiness and autoscaling in both directions.

See [validation results](docs/validation-results.md) for the exact commands, expected outcomes and the evidence worksheet. Expected outcomes are not presented as observed results. The supplied original ZIP contains starter application files, not the final deployed configuration. Historical reference logs from another execution/account are not treated as proof of this learner's AWS resources.


