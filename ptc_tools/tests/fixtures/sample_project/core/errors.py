"""Error types — leaf module, no internal imports."""


class PipelineError(Exception):
    """Base pipeline error."""

    def __init__(self, message: str, code: int = 0) -> None:
        super().__init__(message)
        self.code = code


class StageError(PipelineError):
    """Error in a pipeline stage."""

    def __init__(self, message: str, stage_name: str = "") -> None:
        super().__init__(message)
        self.stage_name = stage_name


class ConfigError(PipelineError):
    """Configuration error."""
    pass
