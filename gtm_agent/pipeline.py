"""Orchestration: research -> copy -> [guardrail + judge -> rewrite]* -> plan.

`run_pipeline` is a generator of events so that any front end (Streamlit here,
a CLI or a test) can render progress as it happens without the pipeline
knowing about the UI.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Iterator, Optional

from .agents import run_copywriter, run_guardrail, run_judge, run_research
from .llm import LLMClient, StructuredOutputError
from .rules import RuleBook, check_audiences, default_rules
from .schemas import (
    CallStat,
    GTMPlan,
    GuardrailReport,
    JudgeScore,
    ProductInput,
    RoundRecord,
    RunMeta,
)
from .security import sanitize_product_text


@dataclass
class PipelineConfig:
    threshold: int = 7            # every judge score must be >= this
    max_rewrites: int = 2         # rewrite budget; total rounds = 1 + max_rewrites
    variants_per_language: int = 2
    zh_variant: str = "Traditional"
    report_language: str = "zh-Hant"   # language of research / review notes: zh-Hant | en
    schema_retries: int = 2       # extra attempts when output fails validation
    stress_test: bool = False     # first draft is written WITHOUT compliance rules (tests the reviewers)


@dataclass
class Event:
    stage: str      # input | research | copywriter | guardrail | judge | rewrite | done | error
    status: str     # start | end | retry | info
    message: str
    round: int = 0
    data: Any = field(default=None, repr=False)


def evaluate_round(
    guardrail: GuardrailReport, judge: JudgeScore, threshold: int
) -> tuple[bool, list[str]]:
    """The pass/fail gate. Pure function so it can be tested without any LLM."""
    reasons: list[str] = []
    for v in guardrail.blocking:
        reasons.append(
            f"Guardrail [{v.rule_id}/{v.severity}] in {v.variant_id}: \"{v.excerpt}\""
        )
    for dim, score in judge.as_dict().items():
        if score < threshold:
            reasons.append(f"Judge score {dim} = {score} is below threshold {threshold}")
    return (not reasons), reasons


def run_pipeline(
    product: ProductInput,
    client: LLMClient,
    config: Optional[PipelineConfig] = None,
    rules: Optional[RuleBook] = None,
) -> Iterator[Event]:
    cfg = config or PipelineConfig()
    book = rules or default_rules()
    stats: list[CallStat] = []
    t_start = time.perf_counter()
    meta = RunMeta(
        mode=client.mode,
        model=client.model,
        threshold=cfg.threshold,
        max_rewrites=cfg.max_rewrites,
        started_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        stress_test=cfg.stress_test,
    )

    # Events raised from inside call_structured (schema retries) are buffered
    # here and flushed by the generator after each agent call returns.
    pending: list[Event] = []

    def retry_hook(stage: str, round_no: int):
        def hook(attempt: int, error: str) -> None:
            pending.append(
                Event(stage, "retry", f"Output failed validation (attempt {attempt}); retrying.",
                      round_no, error)
            )
        return hook

    def flush() -> Iterator[Event]:
        while pending:
            yield pending.pop(0)

    try:
        # ---- input hygiene
        cleaned, flags = sanitize_product_text(product.raw_text)
        product = product.model_copy(update={"raw_text": cleaned})
        meta.injection_flags = flags
        if flags:
            yield Event("input", "info",
                        "Instruction-like text found in the product data. It is treated as data, "
                        "not as instructions.", data=flags)

        # ---- 1. research
        yield Event("research", "start", "Analysing markets, audiences and positioning.")
        research = run_research(client, product, stats=stats,
                                report_language=cfg.report_language, max_retries=cfg.schema_retries,
                                on_retry=retry_hook("research", 0))
        yield from flush()
        meta.audience_warnings = check_audiences(research.audiences, book, cfg.report_language)
        yield Event("research", "end", "Research ready.", data=research)

        # ---- 2. first draft
        yield Event("copywriter", "start", "Writing Chinese and English ad variants.", 1)
        ads = run_copywriter(client, product, research, stats=stats,
                             n_per_language=cfg.variants_per_language, zh_variant=cfg.zh_variant,
                             round_no=1, naive=cfg.stress_test, max_retries=cfg.schema_retries,
                             on_retry=retry_hook("copywriter", 1))
        yield from flush()
        yield Event("copywriter", "end", f"Draft 1 ready ({len(ads.variants)} variants).", 1, ads)

        # ---- 3. review loop
        rounds: list[RoundRecord] = []
        total_rounds = 1 + cfg.max_rewrites
        for round_no in range(1, total_rounds + 1):
            yield Event("guardrail", "start", "Checking policy rules and bias.", round_no)
            guard = run_guardrail(client, product, ads, book, stats=stats, round_no=round_no,
                                  report_language=cfg.report_language,
                                  max_retries=cfg.schema_retries,
                                  on_retry=retry_hook("guardrail", round_no))
            yield from flush()
            msg = (f"Blocked: {len(guard.blocking)} blocking violation(s)."
                   if guard.blocked else "No blocking violations.")
            yield Event("guardrail", "end", msg, round_no, guard)

            yield Event("judge", "start", "Scoring brand consistency, conversion potential, compliance.",
                        round_no)
            judge = run_judge(client, product, research, ads, stats=stats, round_no=round_no,
                              report_language=cfg.report_language,
                              max_retries=cfg.schema_retries, on_retry=retry_hook("judge", round_no))
            yield from flush()
            passed, reasons = evaluate_round(guard, judge, cfg.threshold)
            record = RoundRecord(round=round_no, ads=ads, guardrail=guard, judge=judge,
                                 passed=passed, reasons=reasons)
            rounds.append(record)
            yield Event("judge", "end", "Passed." if passed else "Below the bar.", round_no, record)

            if passed or round_no == total_rounds:
                break

            yield Event("rewrite", "start",
                        f"Rewriting with reviewer feedback (rewrite {round_no} of {cfg.max_rewrites}).",
                        round_no + 1, reasons)
            ads = run_copywriter(client, product, research, stats=stats,
                                 n_per_language=cfg.variants_per_language,
                                 zh_variant=cfg.zh_variant, round_no=round_no + 1,
                                 previous=ads, violations=guard.violations, judge=judge,
                                 fail_reasons=reasons, max_retries=cfg.schema_retries,
                                 on_retry=retry_hook("rewrite", round_no + 1))
            yield from flush()
            yield Event("rewrite", "end", f"Draft {round_no + 1} ready.", round_no + 1, ads)

        meta.calls = stats
        served = getattr(client, "served_model", "")
        if served and served != client.model:
            # e.g. an alias such as "deepseek-chat" that the API resolves to another model id
            meta.model = f"{client.model} (served as {served})"
        meta.wall_time_s = round(time.perf_counter() - t_start, 2)
        plan = GTMPlan(product=product, research=research, rounds=rounds,
                       final_ads=rounds[-1].ads, final_passed=rounds[-1].passed, meta=meta)
        done_msg = ("Plan approved by the automated checks. Human review is still required."
                    if plan.final_passed else
                    "Rewrite budget exhausted without passing. Marked as NEEDS HUMAN REVIEW.")
        yield Event("done", "end", done_msg, len(rounds), plan)

    except StructuredOutputError as err:
        yield from flush()
        yield Event("error", "end", str(err))
    except Exception as err:  # network / API / auth errors: report, do not crash the UI
        yield from flush()
        yield Event("error", "end", f"{type(err).__name__}: {err}")


def run_to_completion(
    product: ProductInput,
    client: LLMClient,
    config: Optional[PipelineConfig] = None,
    rules: Optional[RuleBook] = None,
) -> GTMPlan:
    """Convenience wrapper for scripts and tests."""
    last: Optional[Event] = None
    for last in run_pipeline(product, client, config, rules):
        pass
    if last is None or last.stage != "done":
        raise RuntimeError(last.message if last else "pipeline produced no events")
    return last.data
