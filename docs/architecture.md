# Architecture and design

![DevOps Task Board target architecture](architecture.png)

The illustration is a reference architecture based on the assessment requirements. It is not a screenshot or an independently verified inventory of deployed AWS resources.

## Components

| Component | Responsibility |
|---|---|
| Docker image v1 | Original in-memory application, used to demonstrate the limitations |
| Docker image v2 | PostgreSQL-backed application with database-aware readiness |
| Image registry | Stores versioned container images for EKS workers to pull |
| S3 backend | Stores Terraform infrastructure state with versioning, encryption, restricted access and locking |
| VPC | Isolates application and database resources within the private network |
| Internet gateway and NAT gateway | Provide outbound internet connectivity for private worker nodes, without making the nodes directly internet-accessible |
| EKS control plane and managed node group | Run and manage Kubernetes workloads |
| RDS PostgreSQL | Shared persistent task storage |
| ClusterIP Service | Stable internal address and request distribution across ready application Pods |
| ConfigMap and Secret | Non-secret DB settings and DB credentials, respectively |
| NetworkPolicies | Restrict ingress to tools and egress to DNS and PostgreSQL |
| Metrics Server and HPA | Collect resource metrics and scale application replicas |

## Subnet and routing plan

The following CIDRs are a suggested implementation of the required VPC layout. Check the actual Terraform network variables and outputs before using them in policies.

| Subnet | Availability Zone | Example CIDR | Default route |
|---|---|---|---|
| Public NAT subnet | AZ 1 | 10.0.1.0/24 | Internet gateway |
| Private worker subnet 1 | AZ 1 | 10.0.11.0/24 | NAT gateway |
| Private worker subnet 2 | AZ 2 | 10.0.12.0/24 | NAT gateway |
| Private database subnet 1 | AZ 1 | 10.0.21.0/24 | None; VPC-local routes |
| Private database subnet 2 | AZ 2 | 10.0.22.0/24 | None; VPC-local routes |

The VPC CIDR is `10.0.0.0/16`. Both EKS and RDS receive two subnets in separate Availability Zones. A two-subnet DB subnet group does not mean the single-AZ RDS instance is replicated across both AZs. A single NAT gateway is sufficient for the assessment but is not a highly available production design.

## Application request flow

1. A test client in the `tools` namespace contacts `task-board.task-board.svc.cluster.local:80`.
2. DNS resolves the Service; its endpoints identify ready Pods.
3. The Service targets the application container on TCP 8080.
4. The Pod uses ConfigMap settings and Secret credentials to connect to the private RDS endpoint on TCP 5432.
5. SQL operations execute against one shared data store, so a replacement replica can read previously stored tasks.

For dashboard access from a workstation, kubectl port-forward uses the Kubernetes API. It is not public internet exposure and is not a valid proof of NetworkPolicy enforcement.

## Traffic policy

| Flow | Intended result |
|---|---|
| tools namespace → application, TCP 8080 | Allowed |
| default namespace → application | Denied |
| application → CoreDNS, UDP/TCP 53 | Allowed |
| application → DB subnet CIDRs, TCP 5432 | Allowed, subject to RDS SG and authentication |
| application → arbitrary external site | Denied |
| internet → RDS | No public endpoint; denied |

AWS security groups operate at the VPC/resource level. Kubernetes NetworkPolicies additionally govern selected Pod traffic. Enable enforcement in the AWS VPC CNI before interpreting policy test results. The private worker subnet NAT route permits infrastructure connectivity and container image pulls; it does not override application Pod egress policy.

## Availability and scaling

The assessment requests at least two application replicas, with an HPA range of 2–5 replicas and a 60% CPU target measured against resource requests. Worker node scaling (2–3 instances) and application Pod scaling are separate. The node group's maximum does not install a cluster autoscaler; HPA does not itself add EC2 nodes.

Readiness determines whether a Pod receives Service traffic. Liveness checks the process independent of the database. During a database outage, healthy application processes should remain alive while becoming unready. During a failed rollout caused by a new Pod's incorrect connection configuration, old ready replicas should continue serving, assuming the rollout strategy and capacity permit.

## Security and configuration

- Private EKS worker subnets and private RDS.
- RDS inbound TCP 5432 restricted to the worker-node security group.
- Versioned Terraform state protected by S3 access controls and encryption.
- Separate ConfigMap and Secret; never commit actual credentials.
- Non-root application container.
- Scoped API endpoint access, authorized AWS and Kubernetes identities.
- Parameterized queries and encrypted database connections (`DB_SSLMODE=require`).

For a production system additional measures would include stricter TLS certificate verification, least-privilege database roles, backups, monitoring, multi-AZ resilience and centralized secret rotation. These are distinctions from the assessment's minimum configuration, not claims of implemented features.
