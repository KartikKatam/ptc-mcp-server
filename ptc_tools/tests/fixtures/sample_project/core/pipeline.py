"""Core pipeline module — hub file, imported by many others."""

import os
from pathlib import Path

from core.config import PipelineConfig, load_config
from core.errors import PipelineError, StageError
from utils.helpers import validate_input, format_output


# Module-level mutable state (for contracts tests)
_registry: dict[str, type] = {}
_run_count: int = 0


class Pipeline:
    """Main pipeline class."""

    MAX_STAGES: int = 10

    def __init__(self, config: PipelineConfig) -> None:
        self.config = config
        self.stages: list = []
        self._results: list = []

    def add_stage(self, stage: "Stage") -> None:
        """Add a processing stage."""
        if len(self.stages) >= self.MAX_STAGES:
            raise PipelineError("Too many stages")
        self.stages.append(stage)

    def run(self, input_data: list) -> list:
        """Run the pipeline — impure (mutates self._results, writes log)."""
        global _run_count
        _run_count += 1

        validated = validate_input(input_data)
        results = []
        for stage in self.stages:
            try:
                validated = stage.process(validated)
                results.append(validated)
            except Exception as e:
                raise StageError(f"Stage failed: {e}") from e

        self._results = results

        # Side effect: file write
        log_path = Path(os.environ.get("PIPELINE_LOG", "/tmp/pipeline.log"))
        log_path.write_text(f"Completed {len(results)} stages\n")

        return format_output(results)

    def get_results(self) -> list:
        """Pure accessor — no side effects."""
        return list(self._results)


class Stage:
    """Base stage class."""

    def __init__(self, name: str) -> None:
        self.name = name

    def process(self, data: list) -> list:
        """Process data — meant to be overridden."""
        return data


def register_stage(name: str, cls: type) -> None:
    """Register a stage class in the global registry."""
    _registry[name] = cls


def create_pipeline(config_path: str | None = None) -> Pipeline:
    """Factory function — reads config, creates Pipeline."""
    config = load_config(config_path)
    return Pipeline(config)
