"""Orchestrator cohort formation and launch validation."""

from eddy.orchestrator.launch import (
    CohortDesignOutput,
    CohortFormationError,
    LaunchResult,
    LaunchSpec,
    ProposedResident,
    ProposedSkill,
    launch_residency,
    validate_cohort_design,
)

__all__ = [
    "CohortDesignOutput",
    "CohortFormationError",
    "LaunchResult",
    "LaunchSpec",
    "ProposedResident",
    "ProposedSkill",
    "launch_residency",
    "validate_cohort_design",
]
