# Heineken Task Management: DevOps Evolution training material

Hands-on material for the 3-day plan in [`../v3-training.md`](../v3-training.md). The
architecture background is in [`../v3-architecture-options.md`](../v3-architecture-options.md).

| Day | Theme | Material |
|---|---|---|
| 1 | See the system: flow, Conway, the branch model | [`day1/`](day1/README.md) |
| 2 | Ship safely: pipeline, gates, releases, subscription | [`day2/`](day2/README.md) |
| 3 | Run and evolve: observability, reliability, platform choice | [`day3/`](day3/README.md) |

Raw material for Days 2–3 from earlier drafts: [`reference/`](reference/README.md).

Every lab runs on a laptop with **Git ≥ 2.40** and **Python 3.12** (or `uv`). It needs no
Azure access, no Heineken code and no network after setup (Lab 6 also needs the OpenTelemetry
SDK, which `uv run` provides). The Azure parts are trainer demos
and are marked as such.

Before every delivery, check that the tools still tell the story the slides tell:

```bash
uv run pytest training -q
```
