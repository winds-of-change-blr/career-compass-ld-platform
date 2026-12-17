"""Domain exceptions. Each one maps to a distinct operational response in the orchestrator or listener."""

from __future__ import annotations


class PipelineError(Exception):
    """Base class for all pipeline errors."""


class TransientConnectorError(PipelineError):
    """Upstream source temporarily unavailable; safe to retry."""


class LeakageError(PipelineError):
    """A training or serving request touched a target / future-dated column."""


class FairnessError(PipelineError):
    """A protected or proxy-blocked attribute was requested as a model input."""


class TrainingServingSkewError(PipelineError):
    """Offline and online feature values diverged for the same entity and cut-off."""


class PrerequisiteViolationError(PipelineError):
    """A scheduled module would start before one of its prerequisites has finished."""


class PrerequisiteCycleError(PipelineError):
    """The selected module set contains a prerequisite cycle and cannot be ordered."""
