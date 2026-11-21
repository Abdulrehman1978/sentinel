# ADR 0009: Manifest Management Engine — Kustomize

## Context
Kubernetes workloads in Sentinel require structured, reproducible YAML declarations across base definitions, resource constraints, and environment-specific overlays (dev vs staging).

Per `AGENTS.md` Section 5.2 and operating constraints, we must choose **one manifest tool** and avoid hybrid complexity. The options considered:
1. **Helm**: Template-based packaging engine using Go templates and values files.
2. **Kustomize**: Template-free, overlay-driven declarative configuration engine built into `kubectl`.

## Decision
We adopt **Kustomize** as Sentinel's single manifest management tool.

## Plain-English Explanation
Helm uses template string substitution, which is powerful for distributing third-party charts to external users but introduces indentation errors, untyped variable bugs, and drift in custom application monorepos. Kustomize uses pure declarative Kubernetes YAML: you write valid, lintable manifests in `base/`, and customize environment differences (image tags, replicas, resource limits) in `overlays/` using native JSON/strategic merge patches. Kustomize runs natively in `kubectl` (`kubectl apply -k`) and is supported out of the box by Argo CD without external chart dependencies.

## Consequences
### Positive
- Built-in to `kubectl` (`kubectl apply -k` and `kubectl kustomize`), requiring zero separate templating binaries.
- All manifests in `base/` are 100% valid Kubernetes objects that can be validated with Checkov and `kubeconform`.
- Argo CD natively recognizes and renders Kustomize overlays without custom plugins.
- Eliminates "Helm template debugging" and chart repository hosting overhead.

### Negative / Trade-offs
- Less convenient for distributing packaged applications to external customers compared to Helm charts.
- Complex conditional logic is discouraged; configuration differences must be expressed via explicit file patches.
