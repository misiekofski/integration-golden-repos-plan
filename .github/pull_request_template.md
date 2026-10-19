<!--
Keep this short. A template nobody fills in honestly is worse than no template,
so everything below is either answerable in one line or deletable.
-->

## What and why

<!-- One or two sentences. The *why* is the half a reviewer cannot reconstruct. -->

## Contract impact

<!--
Delete the lines that do not apply. The committed contract is the reviewed
artifact — if this box says "no change" and `contracts/` shows a diff, one of the
two is wrong, and CI will say which.
-->

- [ ] No contract change.
- [ ] **Additive** change (new operation, new optional field, new enum value on an
      output). Safe for existing consumers.
- [ ] **Breaking** change. Requires the `breaking-change-approved` label *and* an
      entry in `contracts/deprecations.yaml` with a sunset date. Say below who the
      affected consumers are and how they have been told.

<!-- If breaking: who is affected, and how were they told? -->

## Checks

- [ ] `make check` passes locally (or `.\make.ps1 check` on Windows).
- [ ] New behaviour has a test that fails without the change.
- [ ] Any new configuration is in `.env.example` with a comment, and in the
      Terraform if the service needs it when deployed.
- [ ] No secret, key, connection string or token in the diff — including in test
      fixtures and in Terraform.

## Observability

<!-- Delete if this is not a behavioural change. -->

- [ ] Failures raise a `PlatformError` with a code from the shared taxonomy, so they
      arrive as Problem Details rather than a 500.
- [ ] Anything new that can fail is logged with its correlation ID.

## Decisions

<!--
If this PR makes a choice that the next person would otherwise have to reverse-
engineer — a trade-off, a library, a shape of data — write an ADR in docs/adr/ and
link it here. Three paragraphs now saves an afternoon later.
-->
