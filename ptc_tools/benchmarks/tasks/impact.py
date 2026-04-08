"""Change impact benchmark tasks."""

from ptc_tools.benchmarks.harness import BenchmarkTask

_CR = "/workspace/benchmarks/repos"
_LR = "/home/kartik/personal/ptc-mcp/benchmarks/repos"

TASKS = [
    BenchmarkTask(
        task_id="IM-1",
        domain="impact",
        question=(
            "Analyze the impact of modifying server/server.py (the main handler) "
            "in the ptc-mcp project at /workspace/ptc_tools. What files are affected? "
            "What is the risk level? Which tests need to be run?"
        ),
        expected_output_keys=["affected_files", "risk_level", "test_files", "blast_radius"],
        ground_truth_file="IM-1.json",
        metadata={
            "target": "ptc-mcp", "change_file": "server/server.py",
            "container_path": "/workspace/ptc_tools",
            "local_path": "/home/kartik/personal/ptc-mcp/ptc_tools",
        },
    ),
    BenchmarkTask(
        task_id="IM-2",
        domain="impact",
        question=(
            f"Analyze the impact of renaming the schemas/ directory to models/ "
            f"in the agentic_workflow project at {_CR}/agentic_workflow. "
            "What files import from schemas/? What would break?"
        ),
        expected_output_keys=["affected_files", "broken_imports", "risk_level", "migration_steps"],
        ground_truth_file="IM-2.json",
        metadata={
            "target": "agentic_workflow", "change_type": "directory_rename",
            "container_path": f"{_CR}/agentic_workflow",
            "local_path": f"{_LR}/agentic_workflow",
        },
    ),
    BenchmarkTask(
        task_id="IM-3",
        domain="impact",
        question=(
            "Analyze the impact of adding a required parameter to build_graph() "
            "in ptc_tools/repomap.py. Which files call build_graph()? "
            "What is the full blast radius?"
        ),
        expected_output_keys=["callers", "blast_radius", "risk_level", "test_coverage"],
        ground_truth_file="IM-3.json",
        metadata={
            "target": "ptc-mcp", "change_type": "interface_change",
            "container_path": "/workspace/ptc_tools",
            "local_path": "/home/kartik/personal/ptc-mcp/ptc_tools",
        },
    ),
    BenchmarkTask(
        task_id="IM-4",
        domain="impact",
        question=(
            f"Analyze the impact of changing the team-message.schema.json format "
            f"in the agentic_workflow project at {_CR}/agentic_workflow. "
            "Which agents and skills reference this schema? What protocol changes would be needed?"
        ),
        expected_output_keys=["affected_agents", "affected_skills", "protocol_changes", "risk_level"],
        ground_truth_file="IM-4.json",
        metadata={
            "target": "agentic_workflow", "change_type": "protocol_change",
            "container_path": f"{_CR}/agentic_workflow",
            "local_path": f"{_LR}/agentic_workflow",
        },
    ),
]
