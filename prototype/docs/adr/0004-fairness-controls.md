# ADR 0004: Fairness controls for leave and rotational shifts

Status: accepted

## Context
Historical promotion labels in the backtest cohort under-promote people who took approved leave or worked
rotational shifts. Naive features (hours logged, zero-filled appraisals) let a model learn that bias.

## Decision
1. Registry marks proxies (`hours_logged_last_quarter`) and protected attributes (`rotational_shift`,
   `leave_days_last_year`) as non-model-inputs; `guard_columns` enforces it.
2. Appraisal strength is pro-rated over active months, never zero-filled.
3. Kamiran-Calders reweighing during training; group membership is a weight, never an input.
4. Capacity policy: shifts move the study slot, they do not reduce the weekly budget; leave reduces capacity only
   on the leave days.
5. Monitor selection-rate parity (4/5ths rule) per release.

## Consequences
Parity on the temporal test window: leave 0.48 -> 0.97, shift 0.74 -> 0.90, for ~0.01 AUC.
