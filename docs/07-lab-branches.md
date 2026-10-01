# Turning the repos into labs

The repos are production references. The labs are the same repos with holes in them. Keeping
those two things in one repository — rather than forking a separate "training" copy — is
what stops the labs rotting the moment the reference improves.

---

## Branch model

Per repo:

| Ref | Contents | Maintained by |
|---|---|---|
| `main` | the complete golden reference | normal development |
| `lab/start` | `main` minus the lab deliverable, plus TODOs and failing tests | rebased onto `main` before each delivery |
| `lab/checkpoint-1..n` | known-good state after each lab step | regenerated from `main` |
| `lab/solution` | tag pointing at the `main` commit used for the course | tagged per cohort |
| `teaching/breaking-pr` | an open PR that fails a CI gate on purpose | kept open |

`lab/start` is produced by a **script**, not by hand:
`scripts/make-lab.ps1` removes the files listed in `lab/manifest.yaml`, replaces them with
stubs carrying `# TODO(lab-1):` markers, and leaves the tests in place and failing. Rebasing
the labs onto an improved `main` is then a 20-minute job rather than a half-day of merge
archaeology — this is why it is worth the ~3h to build.

Checkpoint branches matter more than they look. With 80% hands-on and a mixed room, someone
*will* fall behind in lab 1; `git checkout lab/checkpoint-2` gets them back in the room
instead of losing them for the rest of the day.

---

## Lab guide format

One `labs/NN-title.md` per lab, in the repo, with:

1. **Goal** — one sentence, in terms of the learning objective it serves.
2. **Starting point** — the exact `git checkout` command.
3. **Steps** — each with the command to run, what success looks like, and a
   `<details>`-folded hint.
4. **Checkpoint** — "you should now see X"; the branch to jump to if not.
5. **Stretch goal** — for the fast half of the room. Non-optional to write: without it the
   fast participants get bored and start helping loudly.
6. **What you just learned** — three bullets tying back to the objective.

---

## Mapping: objectives → labs → gates

| Learning objective | Lab | The artifact that proves it |
|---|---|---|
| 1. Integration security | Lab 1 step 2, Lab 2 step 6 | token validation tests; gitleaks gate; managed-identity deploy |
| 2. GraphQL schema & performance | Lab 2 steps 2–5 | N+1 query-count test in CI; cost-limit rejection |
| 3. ETL/ELT design & quality | Lab 3 steps 1–4 | quarantine + replay; asset checks blocking downstream |
| 4. Observability & error handling | all three, Lab 3 step 6 | one trace spanning REST → ETL → GraphQL |
| 5. Contract & integration testing in CI/CD | Lab 1 steps 3–4, Lab 3 step 5 | `oasdiff` / `graphql-inspector` / data-contract gates going red |
| 6. Governance | Lab 1 step 4, Lab 3 step 5 | deprecations file enforcement; catalog entry required by CI |

Every objective lands on something **executable**. If an objective can only be demonstrated
by a slide, it is not being taught — that is the test to apply when reviewing the material.

---

## Teaching props worth building

Small, high-leverage, easy to forget until the week before:

- **The breaking PR** — open, red, with the `oasdiff` output visible. Opens Module 1's
  CI section.
- **The N+1 flame graph** — a screenshot/trace of 51 queries next to the 3-query version.
- **The anti-pattern GraphQL type** — a database-shaped schema to critique.
- **The bad-data fixture** — a CSV with nulls, duplicates, an out-of-range value and a
  renamed column, each triggering a different check.
- **The 3am scenario** — a prepared incident ("orders stopped appearing at 02:15") that
  participants debug using only the dashboard, traces and correlation IDs. Best 45 minutes
  of Day 3 if the observability work was done properly.

---

## Maintenance after the course

- Lab branches are rebased before each delivery; the script makes this cheap.
- `main` stays a normal, evolving repo — the success criteria measure adoption of `main`,
  not of the lab branches.
- Record, per cohort, which checkpoint people actually jumped to. It is the most honest
  signal about which lab step is mistimed.
