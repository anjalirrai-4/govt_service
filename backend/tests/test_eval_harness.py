"""Tests verifying the Phase 7 evaluation harness runs and reports Section 12 metrics."""

from __future__ import annotations

import importlib.util
from pathlib import Path

from tests.conftest import REPO_ROOT


def test_eval_harness_passes_with_full_citation_validity() -> None:
    eval_script = REPO_ROOT / "eval" / "run_eval.py"
    spec = importlib.util.spec_from_file_location("run_eval", eval_script)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    report = mod.run_evaluation(Path(REPO_ROOT / "data" / "eval" / "test_set.jsonl"))
    assert report["total_cases"] >= 40
    assert report["failures_count"] == 0, f"Eval failures: {report['failures']}"
    metrics = report["metrics"]
    assert metrics["clarification_precision"] == 1.0
    assert metrics["clarification_recall"] == 1.0
    assert metrics["refusal_when_unsupported_rate"] == 1.0
    assert metrics["citation_validity"] == 1.0
    assert metrics["followup_resolution_accuracy"] == 1.0
