# Contributing

## Licensing and contribution status

No project software licence has been selected. The repository's LICENSES/README.md explicitly records this status. Until an explicit licence and contributor-rights policy are approved, AstraVCS is **review-only**: no code, documentation, SDK, plugin or asset pull requests are being accepted. Do not describe this project as open source or assume permission to reuse, redistribute or create derivative works.

Architecture feedback is welcome through GitHub issues/discussions. Cite the exact milestone, requirement, source revision and verification evidence.

## Useful review areas

- Immutable repository/object model and semantic identity.
- Transactionality, crash consistency, recovery and backup/restore.
- Merge/conflict semantics and Git import/export interoperability.
- Capability security, hosted authorization and multi-tenant isolation.
- Review evidence, protected-ref policy and merge-queue correctness.
- Python semantic oracle versus deferred Rust qualification.

Do not treat the Python reference implementation as proof that the Rust implementation is qualified or the full hosted platform is production-ready.

## AI-assisted review disclosure

Disclose AI tools/models where practical, assisted areas and human verification. Reviewers remain accountable for claims and citations. Do not submit generated bulk content, unverified security claims or code patches before licensing is resolved.