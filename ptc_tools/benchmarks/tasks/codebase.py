"""Codebase analysis benchmark tasks.

Path convention:
- container_path: /workspace/benchmarks/repos/{name} (for ptc_execute)
- local_path: ~/personal/ptc-mcp/benchmarks/repos/{name} (for Read/Glob)
- ptc_tools is special: /workspace/ptc_tools (container) or ~/personal/ptc-mcp/ptc_tools (local)

Tasks use container paths in questions (agents using Read/Glob should resolve to local equivalent).
"""

from ptc_tools.benchmarks.harness import BenchmarkTask

# Base paths — container mounts ~/personal/ptc-mcp as /workspace
_CR = "/workspace/benchmarks/repos"  # container repos path
_LR = "/home/kartik/personal/ptc-mcp/benchmarks/repos"  # local repos path

TASKS = [
    BenchmarkTask(
        task_id="CB-1",
        domain="codebase",
        question=(
            f"Analyze the drone_slam project at {_CR}/drone_slam (11 Python files). "
            "Identify the main modules and their dependencies. Which files are most "
            "architecturally important? What are the key abstractions?"
        ),
        expected_output_keys=["modules", "dependencies", "key_files", "abstractions"],
        ground_truth_file="CB-1.json",
        metadata={
            "target": "drone_slam", "size": "small", "file_count": 11,
            "container_path": f"{_CR}/drone_slam",
            "local_path": f"{_LR}/drone_slam",
        },
    ),
    BenchmarkTask(
        task_id="CB-2",
        domain="codebase",
        question=(
            "Analyze the ptc-mcp project at /workspace/ptc_tools (~132 Python files). "
            "How does the PTC server route requests to containers? Trace the request "
            "path from incoming MCP call to code execution in a container."
        ),
        expected_output_keys=["request_path", "key_files", "routing_mechanism", "container_lifecycle"],
        ground_truth_file="CB-2.json",
        metadata={
            "target": "ptc-mcp", "size": "medium", "file_count": 132,
            "container_path": "/workspace/ptc_tools",
            "local_path": "/home/kartik/personal/ptc-mcp/ptc_tools",
        },
    ),
    BenchmarkTask(
        task_id="CB-3",
        domain="codebase",
        question=(
            f"Analyze the agentic_workflow project at {_CR}/agentic_workflow (~184 files). "
            "Explain the agent lifecycle: how are agents spawned, how do they communicate "
            "via messages, and how does handoff work?"
        ),
        expected_output_keys=["spawn_mechanism", "message_protocol", "handoff_flow", "key_files"],
        ground_truth_file="CB-3.json",
        metadata={
            "target": "agentic_workflow", "size": "medium", "file_count": 184,
            "container_path": f"{_CR}/agentic_workflow",
            "local_path": f"{_LR}/agentic_workflow",
        },
    ),
    BenchmarkTask(
        task_id="CB-4",
        domain="codebase",
        question=(
            f"Analyze the FastAPI project at {_CR}/fastapi. "
            "Explain the middleware and dependency injection architecture. How does "
            "FastAPI resolve dependencies at request time?"
        ),
        expected_output_keys=["middleware_chain", "dependency_injection", "resolution_mechanism", "key_files"],
        ground_truth_file="CB-4.json",
        metadata={
            "target": "fastapi", "size": "large",
            "container_path": f"{_CR}/fastapi",
            "local_path": f"{_LR}/fastapi",
        },
    ),
    BenchmarkTask(
        task_id="CB-5",
        domain="codebase",
        question=(
            f"Analyze the Django project at {_CR}/django. "
            "Explain ORM query compilation: how does a QuerySet get compiled into SQL? "
            "Trace the path from .filter() to the final SQL string."
        ),
        expected_output_keys=["queryset_pipeline", "sql_compilation", "key_classes", "key_files"],
        ground_truth_file="CB-5.json",
        metadata={
            "target": "django", "size": "very_large",
            "container_path": f"{_CR}/django",
            "local_path": f"{_LR}/django",
        },
    ),
    BenchmarkTask(
        task_id="CB-6",
        domain="codebase",
        question=(
            f"Analyze the firefly/central project at {_CR}/firefly (~647 TypeScript files). "
            "Explain the API endpoint structure and routing. How are routes defined "
            "and how do they map to handlers?"
        ),
        expected_output_keys=["routing_structure", "endpoint_patterns", "handler_mapping", "key_files"],
        ground_truth_file="CB-6.json",
        metadata={
            "target": "firefly", "size": "medium", "file_count": 647,
            "language": "typescript",
            "container_path": f"{_CR}/firefly",
            "local_path": f"{_LR}/firefly",
        },
    ),
]
