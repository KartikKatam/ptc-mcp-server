"""Tests for pipeline — imports from core.pipeline and core.errors."""

from core.pipeline import Pipeline, Stage, create_pipeline
from core.config import PipelineConfig
from core.errors import PipelineError, StageError


def test_pipeline_creation():
    config = PipelineConfig()
    pipeline = Pipeline(config)
    assert len(pipeline.stages) == 0


def test_add_stage():
    config = PipelineConfig()
    pipeline = Pipeline(config)
    pipeline.add_stage(Stage("test"))
    assert len(pipeline.stages) == 1


def test_pipeline_factory():
    pipeline = create_pipeline()
    assert isinstance(pipeline, Pipeline)
