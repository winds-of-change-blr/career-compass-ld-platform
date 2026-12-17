# ADR 0002: Offline/online parity by construction

Status: accepted

## Context
Training-serving skew usually comes from two implementations of the same feature (SQL offline, service code online).

## Decision
One registry, one pure transform library, one context builder (`build_context`) reading through a
`SilverRepository` protocol. Offline = DuckDB repository, online = operational JSON repository. `materialise()`
computes every feature both ways and raises `TrainingServingSkewError` on any mismatch.

## Consequences
+ Skew is a test failure, not a production incident. Feature-set version = registry version + code hash.
- The repository layer must normalise storage types (JSON columns, NaN, ints); covered by `DuckDBRepository._normalise`.
