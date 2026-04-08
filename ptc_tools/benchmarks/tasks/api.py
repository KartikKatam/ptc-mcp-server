"""API surface benchmark tasks."""

from ptc_tools.benchmarks.harness import BenchmarkTask

TASKS = [
    BenchmarkTask(
        task_id="AP-1",
        domain="api",
        question=(
            "Analyze pydantic's API surface. List all model configuration options "
            "and validator types (field_validator, model_validator, etc.). "
            "For each validator, provide the signature and key parameters."
        ),
        expected_output_keys=["config_options", "validators", "signatures"],
        ground_truth_file="AP-1.json",
        metadata={"library": "pydantic", "complexity": "complex"},
    ),
    BenchmarkTask(
        task_id="AP-2",
        domain="api",
        question=(
            "Analyze httpx's async client API. List all async methods available "
            "on AsyncClient, timeout configuration options, and transport customization. "
            "Provide signatures for the main request methods."
        ),
        expected_output_keys=["async_methods", "timeout_config", "transport_options", "signatures"],
        ground_truth_file="AP-2.json",
        metadata={"library": "httpx", "complexity": "moderate"},
    ),
    BenchmarkTask(
        task_id="AP-3",
        domain="api",
        question=(
            "Analyze pandas' DataFrame aggregation API. List all groupby methods, "
            "aggregation functions (agg, transform, apply), and their parameter "
            "signatures. Include window functions."
        ),
        expected_output_keys=["groupby_methods", "aggregation_functions", "window_functions", "signatures"],
        ground_truth_file="AP-3.json",
        metadata={"library": "pandas", "complexity": "large"},
    ),
    BenchmarkTask(
        task_id="AP-4",
        domain="api",
        question=(
            "Analyze scikit-learn's Pipeline and transformer API. List all "
            "pipeline-related classes, the transformer protocol (fit/transform/predict), "
            "and column transformer configuration options."
        ),
        expected_output_keys=["pipeline_classes", "transformer_protocol", "column_transformer", "signatures"],
        ground_truth_file="AP-4.json",
        metadata={"library": "scikit-learn", "complexity": "large"},
    ),
    BenchmarkTask(
        task_id="AP-5",
        domain="api",
        question=(
            "Analyze pathlib's Path class API. List all path manipulation methods "
            "grouped by category (navigation, query, modification, I/O). "
            "Provide signatures for each."
        ),
        expected_output_keys=["navigation_methods", "query_methods", "modification_methods", "io_methods", "signatures"],
        ground_truth_file="AP-5.json",
        metadata={"library": "pathlib", "complexity": "small"},
    ),
]
