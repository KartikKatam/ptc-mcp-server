"""API handler — imports from core.pipeline, creates dependency edge."""

from __future__ import annotations

import json
import logging

from core.pipeline import Pipeline, create_pipeline, Stage
from core.errors import PipelineError

logger = logging.getLogger(__name__)


def handle_request(request_data: dict) -> dict:
    """Handle an API request — impure (logging, pipeline side effects)."""
    logger.info("Handling request: %s", json.dumps(request_data))

    try:
        pipeline = create_pipeline()
        pipeline.add_stage(Stage("default"))
        result = pipeline.run(request_data.get("items", []))
        return {"status": "ok", "result": result}
    except PipelineError as e:
        logger.error("Pipeline error: %s", e)
        return {"status": "error", "message": str(e)}


def health_check() -> dict:
    """Health check — pure."""
    return {"status": "healthy"}
