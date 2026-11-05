---
name: demo-vs-production-honesty
description:
  Separates demo and production. A DEMO mark for every preview, every mockup and every
  surface with sample or placeholder data (previews of the "UI first" phase and website
  drafts), no demo, placeholder or roadmap content in productive UI, a sober
  presentation without self labels such as "perfect" or "production-ready". Use for demo
  data, mockups, previews, placeholder data and every productive surface that has to
  show missing capabilities.
---

# demo-vs-production-honesty

## Preview and production

- **Preview and draft** (UI first, web design drafts): coherent, plausible demo data
  with real names from the existing data, visibly marked as DEMO (header bar or badge).
  Actions that only take effect in memory say so ("Preview, not saved yet").
- Mark placeholders (values that need a real source: address, contact, reviews, quotes)
  visibly as placeholders and never fill them with invented values. The DEMO mark stays
  even when a draft is "obviously" one.
- **Production:** no demo, sample, placeholder or roadmap content and no phase labels. A
  missing capability is called "not available", "not connected" or "not installed".
- Never invent a metric to make a widget look full. What is not measured is called "not
  collected".

## Presentation to the operator

- Name placeholders and assumptions one by one: what is a placeholder, what was an
  assumption, where a value is missing from. "Contains some placeholders" is not enough.
- Describe the result soberly: what is implemented and what was not checked. Judging
  labels such as "perfect", "production-ready" or "fully implemented" do not belong in
  the presentation. The operator makes the judgement. Do not reuse labels the operator
  has rejected.
- A note such as "Self acceptance: passed" with a list of findings is a check result,
  not a label.

Domain rules of a project (such as the demo mark on medical practice websites) belong in
its `CLAUDE.md` or `AGENTS.md` or in the skills of the project.
