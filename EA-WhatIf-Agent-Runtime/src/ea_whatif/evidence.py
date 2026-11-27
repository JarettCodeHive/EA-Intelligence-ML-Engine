"""Shared result classifications used by every scenario."""

from enum import Enum


class EvidenceType(str, Enum):
    OBSERVED = "observed"
    CALCULATED = "calculated"
    ASSUMPTION_BASED = "assumption_based"
    PREDICTED = "predicted"
    STATISTICAL_EXTRAPOLATION = "statistical_extrapolation"
    QUALITATIVE = "qualitative"
    UNAVAILABLE = "unavailable"

