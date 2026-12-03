"""Application-specific errors."""


class MultiAgentError(RuntimeError):
    """Base error raised by the multi-agent application."""


class ConfigurationError(MultiAgentError):
    """Raised when hardcoded configuration is invalid."""


class AgentCallError(MultiAgentError):
    """Raised when a Cortex Agent call fails or has no usable response."""
