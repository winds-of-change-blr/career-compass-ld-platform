# ADR 0001: Deterministic extraction on the gate-critical path

Status: accepted

## Context
Skill evidence, unsaid-expectation reconciliation and experience checks feed quality gates and, through them,
decisions about real people (probation readiness, promotion evidence). Every extracted fact must be explainable
to an employee who contests it.

## Decision
Use taxonomy-alias matching with exact evidence spans (line number + snippet) and heuristic levels
(listed = 2, strong-verb project bullet = 3, "basic" = 1). Semantic retrieval (TF-IDF) is used only as a fallback for
items the taxonomy cannot map, and its score is recorded.

## Consequences
+ Reproducible, auditable, zero model risk on the gate path.
- Misses paraphrases. Mitigation: unmapped items are surfaced to the L&D partner; aliases are versioned in
  `config/skills_taxonomy.yaml`. An LLM extractor can be added behind `SkillExtractor` provided its output is
  validated against the taxonomy and spans are preserved.
