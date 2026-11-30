# AstraVCS Documentation Audit — 2026-11-30

Scope: documentation-only audit performed through a connector-based repository scan on 2026-11-30. No build, test, or qualification command was executed by this audit. Observations come from the repository's own documentation and commit history as observed on this date.

## Purpose

AstraVCS is a clean-sheet version-control and software-development platform designed around immutable reproducible revisions, stable logical changes, persistent node identity, first-class conflicts, recoverable repository operations, native large-object support, secure internet hosting, native desktop applications, AI/agent integrations, and a capability-based plugin ecosystem.

## Milestone state recorded by README

- Current milestone v0.62.1.0 (immutable autonomous-agent target-binding): an executable reference implementation now covers the local VCS core, durable semantic/object storage, native large objects, Git import/export, NodeID-aware merge/conflicts, hosted APIs, capability security, collaboration/checks, plugins/AI/agents, SDK/client surfaces, scale indexes, cryptographic assurance, automation contracts, hosted-storage abstractions, and the v0.11.0-v0.62.1.0 additions.
- Preserved from earlier durable milestones: revision-scoped review evidence, verified inline review anchors, protected-ref mergeability and policy enforcement, HA-safe merge queues, Repository Format 1, Bundle V2, compatibility negotiation, signed release sets, shared hosted authorization, Astra-only continuation qualification.
- Milestone line: v0.11.0 compatibility negotiation + Git OID mapping; v0.15.0 server alpha; v0.19.0 HA/multi-region; v0.23.0 packaging; v0.25.0 security hardening; v0.62.1.0 immutable target-binding with provenance-aware code-owner reviewer synchronization, stale-target fencing, and permanent regressions.
- Implementation principle: repository meaning is stable; storage, indexes, transports, UI frameworks, AI models, plugin runtimes, and server topology are replaceable implementation details. Repository Format 1 makes this explicit: semantic IDs and repository-view state are stable contracts; storage layout, indexes, chunking, compression, transports, workspace materialization, and caches are versioned implementations.
- Rust crates are a mirrored implementation surface; Rust qualification is explicitly deferred in this runtime because cargo/rustc are unavailable. The Python reference implementation is the executable semantic oracle until the Rust toolchain gate can run.
- Bootstrap strategy: Git is the bootstrap VCS; AstraVCS will not become self-hosting until repository repair, export, backup/restore, compatibility, and self-hosting qualification gates are satisfied.

## Observed activity (commit history)

- 2026-11-18 merge of origin/main docs handoff into local main
- 2026-11-17 merge origin/main docs handoff into local main
- 2026-11-04 docs: document missing AstraVCS source import; docs: add Milestone 2 attestation handoff; docs: add audit reconciliation requirements
- Latest push observed 2026-11-18.

## Observations and recommended documentation actions

1. The README documents a "missing AstraVCS source import" (2026-11-04 commits and the Milestone 2 attestation handoff); resolving which executable source is canonical and recording it in the README would close the largest current ambiguity between the claimed v0.62.1.0 capability surface and the imported tree.
2. The Rust-qualification deferral is runtime-specific (cargo/rustc unavailable in the authoring environment); record the exact reason and the intended re-qualification trigger in the README or a short QUALIFICATION.md so the deferral does not read as permanent.
3. The milestone list (v0.11.0 through v0.62.1.0) appears twice in the README with overlapping wording; deduplicate into one canonical milestone table.
4. Bootstrap boundary is clearly stated (Git until self-hosting gates pass); a short doc mapping each self-hosting gate to its current evidence class would make progress auditable.
5. Keep Repository Format 1 semantics and implementation-versioning claims separate in any new docs, per the stated implementation principle.
