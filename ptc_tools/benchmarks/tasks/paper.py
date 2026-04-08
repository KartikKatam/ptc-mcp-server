"""Paper research benchmark tasks."""

from ptc_tools.benchmarks.harness import BenchmarkTask

TASKS = [
    BenchmarkTask(
        task_id="PP-1",
        domain="paper",
        question=(
            "Survey transformer architecture improvements since 2023. "
            "Identify the top 5 most cited papers, their key contributions, "
            "and how they improve upon the original transformer."
        ),
        expected_output_keys=["papers", "key_contributions", "improvement_timeline"],
        ground_truth_file="PP-1.json",
        metadata={"field": "cs.AI", "time_range": "2023-2026"},
    ),
    BenchmarkTask(
        task_id="PP-2",
        domain="paper",
        question=(
            "Survey sim-to-real transfer methods for dexterous manipulation in robotics. "
            "Identify key papers, the sim-to-real gap challenges they address, "
            "and which approaches have demonstrated real-world success."
        ),
        expected_output_keys=["papers", "challenges", "successful_approaches", "open_problems"],
        ground_truth_file="PP-2.json",
        metadata={"field": "cs.RO"},
    ),
    BenchmarkTask(
        task_id="PP-3",
        domain="paper",
        question=(
            "Survey Raft consensus algorithm improvements and alternatives. "
            "Compare Raft, Multi-Paxos, and newer consensus protocols. "
            "What are the performance tradeoffs?"
        ),
        expected_output_keys=["protocols", "comparison", "tradeoffs", "papers"],
        ground_truth_file="PP-3.json",
        metadata={"field": "cs.DC"},
    ),
    BenchmarkTask(
        task_id="PP-4",
        domain="paper",
        question=(
            "Survey evaluation metrics for Retrieval Augmented Generation (RAG). "
            "What metrics are used to evaluate RAG systems? Which papers introduced "
            "them and what are their limitations?"
        ),
        expected_output_keys=["metrics", "papers", "limitations", "best_practices"],
        ground_truth_file="PP-4.json",
        metadata={"field": "cs.CL"},
    ),
    BenchmarkTask(
        task_id="PP-5",
        domain="paper",
        question=(
            "Survey vision-language model grounding and spatial reasoning. "
            "How do current VLMs handle spatial relationships? What benchmarks "
            "exist and where do models still fail?"
        ),
        expected_output_keys=["models", "benchmarks", "failure_modes", "papers"],
        ground_truth_file="PP-5.json",
        metadata={"field": "cs.CV"},
    ),
]
