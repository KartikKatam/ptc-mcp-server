"""Configuration module — reads env vars, has import-time side effects."""

import os
import sys
from pathlib import Path


class PipelineConfig:
    """Pipeline configuration."""

    def __init__(
        self,
        max_retries: int = 3,
        timeout: float = 30.0,
        output_dir: str = "/tmp/output",
    ) -> None:
        self.max_retries = max_retries
        self.timeout = timeout
        self.output_dir = output_dir


def load_config(path: str | None = None) -> PipelineConfig:
    """Load config from file or environment.

    Reads environment variables (for contracts tests).
    """
    max_retries = int(os.environ.get("PIPELINE_MAX_RETRIES", "3"))
    timeout = float(os.getenv("PIPELINE_TIMEOUT", "30.0"))
    output_dir = os.environ.get("OUTPUT_DIR", "/tmp/output")

    # Platform check (for contracts tests)
    if sys.platform == "linux":
        cache_dir = Path.home() / ".cache" / "pipeline"
    else:
        cache_dir = Path("/tmp") / "pipeline-cache"

    return PipelineConfig(
        max_retries=max_retries,
        timeout=timeout,
        output_dir=output_dir,
    )


# Import-time side effect: module-level function call
_default_config = load_config()
