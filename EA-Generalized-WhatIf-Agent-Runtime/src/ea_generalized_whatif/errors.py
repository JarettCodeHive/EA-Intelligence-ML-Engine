"""Domain-specific exceptions surfaced by the runtime."""


class WhatIfError(Exception):
    """Base class for expected runtime errors."""


class ConfigurationError(WhatIfError):
    """Configuration or registry content is invalid."""


class PlanningError(WhatIfError):
    """The Agent planning response is unusable."""


class UnsupportedScenarioError(PlanningError):
    """The question does not map to an approved capability."""


class CalculationUnavailable(WhatIfError):
    """An approved calculation cannot be completed with available inputs."""


class ExplanationError(WhatIfError):
    """The explanation is missing, malformed, or numerically unsafe."""
