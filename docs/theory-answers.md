# Assessment questions and answers

## Task 2.1 — Why is Terraform state locking necessary?

**Question:** What could go wrong if two people run `terraform apply` at the same time without state locking?

Terraform uses its state to associate configuration resources with real AWS resources. Without a lock, two operations could read the same old state and make conflicting changes. Both could attempt to create the same resource, modify a resource while the other deletes it, or write different versions of the state. The later state write could overwrite information written by the earlier operation. The result might be orphaned resources, inconsistent state or unexpected infrastructure changes.

State locking allows only one state-writing operation at a time for that backend. The second operation waits or fails rather than making concurrent changes. Native S3 locking uses a lock object; a DynamoDB locking table is another option described in the assessment. Bucket versioning is also useful for recovery, but versioning alone does not prevent concurrent writers.

Do not disable locking to work around an error. Force-unlock is only appropriate after confirming that no active operation owns the lock.

## Task 4.2 — Are Kubernetes Secrets encrypted by base64?

**Question:** Kubernetes Secrets are base64-encoded. Is that encryption? Who can read a Secret in your cluster?

No. Base64 only represents binary data as text. Anyone who has the encoded value can decode it without a key. It is not encryption and does not protect confidentiality.

Access depends on permissions. A Kubernetes user or service account with appropriate RBAC permissions such as `get`, `list` or `watch` on Secrets in the namespace can retrieve the data. An identity able to create or edit workloads that mount or consume a Secret may also be able to read its contents indirectly. Cluster administrators and sufficiently privileged node or workload processes can have access depending on their privileges.

Use least-privilege RBAC, restrict access to the namespace and workloads, protect the control-plane storage and enable or verify encryption at rest appropriate to the cluster. Avoid putting secret values in Git, logs or screenshots. Encoding, at-rest encryption, and access control are different protections.

## Task 4.5 — Why use a NetworkPolicy as well as an RDS security group?

**Question:** The RDS security group already restricts access to the database. What does the egress NetworkPolicy add?

The RDS security group protects the database by restricting inbound TCP port 5432 to authorized worker security groups. It does not, by itself, restrict every other destination that an application Pod can contact.

The egress NetworkPolicy limits traffic leaving selected application Pods. With default-deny and narrow allow rules, the Pods can contact cluster DNS and the two database subnet CIDRs on the required ports, but should not be able to contact arbitrary internet destinations. This reduces exposure if an application is compromised and narrows unintended network communication.

Together, these controls provide two layers of protection: the RDS security group controls access to RDS, and NetworkPolicy controls selected Pod traffic. NetworkPolicy needs an enforcing CNI and correct policy selectors. An ipBlock on a subnet is broader than a single database IP; PostgreSQL authentication and the RDS security group still apply.
