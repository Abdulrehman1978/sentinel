# ADR 0010: GitOps Secret Management Strategy — SOPS with age Encryption

## Context
In a GitOps workflow, all cluster configuration is committed to Git. However, committing plaintext Kubernetes `Secret` resources to version control is a catastrophic security violation.

We evaluated two sanctioned approaches:
1. **Bitnami Sealed Secrets**:
   A Kubernetes CRD controller encrypts secrets with an in-cluster public key into `SealedSecret` resources.
   - *Failure Mode*: When a kind cluster is deleted and rebuilt (`make cluster-down` -> `make up`), the newly deployed controller generates a brand new private key. All previously committed `SealedSecret` resources in Git become permanently undecryptable unless complex manual TLS key backup and restoration scripts run before controller boot.
2. **Mozilla SOPS with `age` Asymmetric Key**:
   Secrets are encrypted locally using `age` public keys and committed to Git as encrypted YAML. The developer/operator maintains the private key in `~/.sentinel/age-key.txt` (outside Git, chmod 0600). Argo CD decrypts secrets transparently during manifest rendering via a lightweight Kustomize SOPS generator or plugin.

## Decision
We adopt **Mozilla SOPS with `age` encryption** as Sentinel's primary GitOps secret management mechanism.

## Plain-English Explanation
If we used Sealed Secrets, tearing down the kind cluster would destroy the in-cluster private key, breaking `make up` from scratch because the committed secrets couldn't be decrypted. With SOPS and age, the encryption key belongs to you and lives safely outside Git on your workstation. When `make up` creates the cluster, it loads your age private key into a single Kubernetes secret in `argocd`, allowing Argo CD to decrypt secrets on the fly. The cluster can be rebuilt 100 times without ever re-encrypting the repository secrets.

## Consequences
### Positive
- Fully reproducible: `make cluster-down` followed by `make up` works cleanly from scratch.
- Secrets are encrypted with modern, audit-friendly X25519 cryptography (`age`).
- Git diffs remain readable: SOPS encrypts secret values while preserving YAML keys and metadata.
- Zero secrets committed in plaintext.

### Negative / Trade-offs
- The operator must preserve their `~/.sentinel/age-key.txt` file outside Git.
- Requires SOPS and age binaries on the development workstation.
