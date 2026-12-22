# Lab 0: Value stream map of one real change (60 min)

**Goal:** measure how a change travels from "ticket ready" to "running in Prod" today, with
the whole room, including PO and functional leads. The numbers become the baseline we
measure the 90-day plan against.

**Input:** the timeline of one real change (requested in pre-work). Better two: a normal
change and a hotfix. Jira history, PR dates and Release Calendar entries are enough.

## Steps

### 1. Draw it (25 min, whiteboard or Miro)

One sticky note per step, left to right. For each step write:

| Field | Meaning | Example |
|---|---|---|
| Step | What happens | "Cherry-pick into taskmanagement/test" |
| Owner | Who does it (role, not name) | Dev / Quality Lead / Functional Lead NL / Release manager |
| Work | Hours someone actively worked on it | 1 h |
| Wait | Calendar hours it sat in a queue before the next step | 24 h |
| Hand-off? | Does ownership change after this step? | yes |
| Rework? | Was it sent back? Is it a merge or cherry-pick that only exists because of the branch model? | yes |

Prompts if the room goes quiet:
- "What happened between the PR being approved and it reaching Test?"
- "When Tosca found something, where did the fix start from?"
- "Who decided this change goes into this release and not the next one? When?"
- "After the hotfix, how did it get back to development?"
- "Where did you wait for a BA or for SAP domain knowledge?"

### 2. Calculate it (10 min)

Copy `vsm-example.csv` to `vsm-heineken.csv`, replace the rows with the wall, and run:

```powershell
python training/day1/tools/vsm.py training/day1/vsm-heineken.csv
```

`vsm-example.csv` is an **illustrative** flow with their branch model. Use it only to show the
output format.

### 3. Read it (20 min)

| Number | What it tells us | Usual finding |
|---|---|---|
| Lead time | Ticket ready → Prod | Weeks, for hours of work |
| Flow efficiency | Work ÷ lead time | Under 10% is normal for hand-off-heavy flows |
| Hand-offs | Ownership changes | Each one is a queue, and the org chart is visible in it |
| Rework steps | Merges/cherry-picks/back-merges + sent-back | Pure branch-model cost |
| Longest wait | The real bottleneck | Usually an approval or a release date, not coding |

Circle the three biggest waits. For each, ask: **is this wait protecting something (safety,
compliance), or is it waiting for a person or a date?** Note the "protecting" ones: we keep
their purpose and automate them (Day 2: approvals as pipeline checks, Tosca as a gate).

### 4. Baseline DORA (5 min)

Fill in from the VSM and Release Calendar (rough numbers are fine):

| DORA metric | Today (estimate) | How we got the number |
|---|---|---|
| Deployment frequency to Prod | | Release Calendar |
| Lead time for changes (merge → Prod) | | VSM |
| Change failure rate | | Hotfixes ÷ releases, last quarter |
| Time to restore | | Last incident or hotfix |

Keep this sheet. Day 3 closing uses it as the "before" column.
