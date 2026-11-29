"""Run the fixed payments consulting workflow without a language model."""

from pathlib import Path
from typing import Any

from .brief import Brief, build_brief
from .diagnosis import Diagnosis, diagnose
from .playbook import retrieve


def run_baseline(
    question: str,
    market: str,
    data_dir: Path,
    *,
    bank: str = "",
    end_period: str = "",
) -> tuple[Diagnosis, dict[str, Any], Brief]:
    diagnosis = diagnose(data_dir / "payments.csv", market=market, bank=bank, end_period=end_period)
    playbook = retrieve(question, market, data_dir / "playbooks")
    return diagnosis, playbook, build_brief(diagnosis, playbook)
