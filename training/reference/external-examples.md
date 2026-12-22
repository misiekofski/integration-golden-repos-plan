# How other companies do it: sourced examples

Real, public examples behind the "Jak to robią inni" slides on Days 1–3. Every row links to the
page it comes from. Vendor case studies are marked as such: they are marketing, so treat their
claims as the company's own account. Researched 2026-12-22.

## Team ownership: platform vs stream-aligned, "you build it, you run it"

| Company | What they did | Source |
|---|---|---|
| Spotify | "Golden Paths": an opinionated, supported way to build each kind of software (backend service, data pipeline, …), as a step-by-step tutorial in their developer portal. Built to fix fragmented tooling and "rumour-driven development". | [Spotify Engineering, 2020](https://engineering.atspotify.com/2020/08/how-we-use-golden-paths-to-solve-fragmentation-in-our-software-ecosystem) |
| Zalando | Moved from 5 central on-call teams to every delivery team being on call for the critical services it owns ("you build it, you run it"). SRE became an enabling role per product area. | [Zalando Engineering, 2021](https://engineering.zalando.com/posts/2021/09/sre-journey-part1.html) |
| Amazon | "Two-pizza teams": small teams with end-to-end ownership of what they build and run. | [AWS whitepaper](https://docs.aws.amazon.com/whitepapers/latest/introduction-devops-aws/two-pizza-teams.html) |
| European bank (anonymous) | Reorganised into stream-aligned squads, platform chapters (Azure, DevOps, test automation) and enabling teams, with a 15-day release cycle and 10% capacity for tech debt. No numbers published. | [Team Topologies blog](https://teamtopologies.com/news-blogs-newsletters/banking-at-scale-a-blueprint-for-delivery-transformation-using-team-topologies) |

## Trunk, build once, gated pipelines, small batches

| Company | What they did | Source |
|---|---|---|
| Facebook | From 3 pushes a day plus a weekly release branch with 500–700 cherry-picks a day, to near-continuous push from master: employees → 2% → 100%. Unfinished features ship dark behind Gatekeeper flags. | [Engineering at Meta, 2017](https://engineering.fb.com/2017/08/31/web/rapid-release-at-massive-scale/) |
| DORA | High performers keep 3 or fewer active branches, merge to trunk at least daily, and have no code freezes. Long approval chains push teams into big batches. | [dora.dev](https://dora.dev/capabilities/trunk-based-development/) |
| Slack | ~12 deploys a day: staging with smoke tests → dogfood → canary (~2%) → 10/25/50/75/100% with metric checks between steps. Roll back first, investigate after. | [Slack Engineering, 2020](https://slack.engineering/deploys-at-slack/) |
| Slack | 73% of customer-facing incidents came from Slack's own changes. Automatic metric-based rollback cut customer impact hours by about 90%. | [Slack Engineering, 2025](https://slack.engineering/deploy-safety/) |
| GitHub | 2% canary → 20% canary → production, automated gates between stages, one-click pause and rollback. | [GitHub Blog, 2021](https://github.blog/enterprise-software/devops/improving-how-we-deploy-github/) |

## Feature flags: release ≠ deploy

| Company | What they did | Source |
|---|---|---|
| GitHub | Flags target users, orgs, repositories or apps; staff first, then a percentage. CI runs with all flags off and all on; a script opens the PR that removes a dead flag. | [GitHub Blog, 2021](https://github.blog/engineering/infrastructure/ship-code-faster-safer-feature-flags/) |

No public example of rolling out per plant or per store was found. GitHub's "actor" idea maps
directly: for this team the actor is the plant (Lab 4).

## Reliable integrations: webhooks, idempotency, outbox, DLQ, reconciliation

| Company | What they did | Source |
|---|---|---|
| Stripe | Webhooks: verify the HMAC signature on the raw body, reject old timestamps, answer 2xx fast and process async, deduplicate by event ID, don't assume order. Stripe retries for up to 3 days with backoff. | [Stripe docs](https://docs.stripe.com/webhooks) |
| Stripe | Idempotency keys: the client sends a key, the server stores the result per key, so a retry never charges twice. Backoff with jitter. | [Stripe blog, 2017](https://stripe.com/blog/idempotency) |
| Shopify | Verify the HMAC header, deduplicate by webhook ID, order by timestamp, and run **reconciliation jobs** because delivery "isn't always guaranteed". | [Shopify docs](https://shopify.dev/docs/apps/build/webhooks/best-practices) |
| Uber | Failed messages go to retry queues with growing delays, then a DLQ with list/purge/replay. One bad message never blocks the stream. | [Uber Engineering, 2018](https://www.uber.com/blog/reliable-reprocessing/) |
| Zapier | Transactional outbox in front of Kafka at ~15k events/s; honest lessons on where it broke and what they changed. | [Zapier blog, 2026](https://zapier.com/blog/lessons-from-using-outbox-pattern-at-scale) |

## Event-driven integration with SAP / ERP

| Company | What they did | Source |
|---|---|---|
| HEINEKEN | Solace as the event foundation of the "Digital Backbone": an event is published once and consumed by production, shipping, inventory, payments and the data lake, instead of point-to-point and batch integrations. Vendor case study, undated. | [Solace customer story](https://solace.com/company/customers/heineken/), [Diginomica, 2022](https://diginomica.com/heinekens-event-driven-architecture-key-becoming-connected-brewer) |
| Sonos | ERP, order management and SaaS connected through an event mesh; queues absorb demand peaks and maintenance windows instead of polling. Vendor case study. | [Solace customer story](https://solace.com/company/customers/sonos/) |

## Observability for integrations

| Company | What they did | Source |
|---|---|---|
| Gearset | OpenTelemetry across async queues: ~100 lines of middleware carry `traceparent` in message metadata. Alerting moved from queue length to latency SLOs. | [InfoQ talk](https://www.infoq.com/presentations/opentelemetry-queue-observability) |
| Google SRE / Spotify | SLOs for data flows: freshness, correctness and completeness measured end to end; Spotify counts published vs delivered events with an independent auditor. | [SRE Workbook](https://sre.google/workbook/data-processing/) |
| Google SRE | Error budget = 1 − SLO, agreed by product and engineering; when it is spent, releases stop and the time goes to reliability. | [SRE book](https://sre.google/sre-book/embracing-risk/) |

## Serverless / Azure Functions

| Company | What they did | Source |
|---|---|---|
| SPAR NL | ~450 stores, 6–10k orders a day. Replaced legacy middleware with Azure Functions, Event Grid and Logic Apps; one function per step (validate → map → distribute); Premium plan for peaks. Interfaces named by domain for monitoring. Vendor case study. | [Microsoft customer story, 2023](https://www.microsoft.com/en/customers/story/1607488243744944969-spar-nl-readies-future-retail-with-azure-integration-services) |
| SparePartsNow | Durable Functions for order → invoice → payment → delivery flows that run for days; customised for idempotency and versioning. Vendor case study. | [Microsoft customer story, 2023](https://www.microsoft.com/en/customers/story/1620881869789987855-sparepartsnow-manufacturing-azure-services) |
| Amazon Prime Video | A Step Functions + Lambda monitoring service hit limits at ~5% of expected load; moving it into one process on containers cut cost by 90%. Lesson: choose compute per workload. | [InfoQ, 2023](https://www.infoq.com/news/2023/05/prime-ec2-ecs-saves-costs/) (original post no longer online) |

## Incremental modernisation

| Company | What they did | Source |
|---|---|---|
| Grocery retailer (Thoughtworks) | Strangler fig: black-box tests and logging first, then a gateway in front, then one endpoint at a time moved to the new service. | [Thoughtworks, 2023](https://www.thoughtworks.com/en-us/insights/articles/embracing-strangler-fig-pattern-legacy-modernization-part-one) |
| Shopify | Modular monolith instead of microservices; a CI tool scores boundary violations so progress is measurable. | [Shopify Engineering, 2019](https://shopify.engineering/deconstructing-monolith-designing-software-maximizes-developer-productivity) |

## Not found

- No enterprise case with published DORA numbers before and after.
- No public per-plant or per-store feature-flag rollout story.
- No named SAP Advanced Event Mesh customer with numbers.
