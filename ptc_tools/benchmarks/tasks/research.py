"""Web research benchmark tasks."""

from ptc_tools.benchmarks.harness import BenchmarkTask

TASKS = [
    BenchmarkTask(
        task_id="WR-1",
        domain="research",
        question=(
            "Compare FastAPI, Django, and Flask for async performance in 2026. "
            "Include benchmark numbers, key architectural differences for async, "
            "and when to choose each framework."
        ),
        expected_output_keys=["frameworks", "benchmarks", "architectural_comparison", "recommendations"],
        ground_truth_file="WR-1.json",
        metadata={"subdomain": "software_comparison"},
    ),
    BenchmarkTask(
        task_id="WR-2",
        domain="research",
        question=(
            "What are Python async best practices for production in 2026? "
            "Cover structured concurrency (TaskGroups), error handling, "
            "cancellation, and common pitfalls."
        ),
        expected_output_keys=["best_practices", "patterns", "pitfalls", "examples"],
        ground_truth_file="WR-2.json",
        metadata={"subdomain": "technical_howto"},
    ),
    BenchmarkTask(
        task_id="WR-3",
        domain="research",
        question=(
            "Compare WebAssembly Python runtime options: Pyodide, PyScript, "
            "and other alternatives. What are the capabilities, limitations, "
            "and performance characteristics of each?"
        ),
        expected_output_keys=["runtimes", "comparison", "limitations", "performance"],
        ground_truth_file="WR-3.json",
        metadata={"subdomain": "emerging_tech"},
    ),
    BenchmarkTask(
        task_id="WR-4",
        domain="research",
        question=(
            "CUDA out of memory in PyTorch with large batch training: "
            "what are all the solutions? Cover gradient checkpointing, "
            "mixed precision, gradient accumulation, model sharding, and DeepSpeed."
        ),
        expected_output_keys=["solutions", "comparison", "when_to_use", "code_examples"],
        ground_truth_file="WR-4.json",
        metadata={"subdomain": "troubleshooting"},
    ),
    BenchmarkTask(
        task_id="WR-5",
        domain="research",
        question=(
            "Pydantic V2 migration from V1: document all breaking changes for "
            "model_validator, field_validator, ConfigDict, and model_dump. "
            "Provide before/after code examples for each."
        ),
        expected_output_keys=["breaking_changes", "migration_steps", "code_examples", "gotchas"],
        ground_truth_file="WR-5.json",
        metadata={"subdomain": "api_migration"},
    ),
]
