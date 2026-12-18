"""Orchestration: order of agents, the judge gate, the rewrite loop and its cap."""
import pytest

from conftest import CLEAN_ADS, DIRTY_ADS, FakeLLM, NO_VIOLATIONS, RESEARCH, judge
from gtm_agent.mock_llm import SCRIPTS, MockLLM
from gtm_agent.pipeline import PipelineConfig, evaluate_round, run_pipeline, run_to_completion
from gtm_agent.samples import load_sample, sample_labels
from gtm_agent.schemas import GuardrailReport, JudgeScore, Violation


def stages(events):
    return [(e.stage, e.status) for e in events]


def test_passes_first_round_without_rewrite(product):
    llm = FakeLLM(research=[RESEARCH], copywriter=[CLEAN_ADS], guardrail=[NO_VIOLATIONS], judge=[judge()])
    events = list(run_pipeline(product, llm))
    assert stages(events) == [
        ("research", "start"), ("research", "end"),
        ("copywriter", "start"), ("copywriter", "end"),
        ("guardrail", "start"), ("guardrail", "end"),
        ("judge", "start"), ("judge", "end"),
        ("done", "end"),
    ]
    plan = events[-1].data
    assert plan.final_passed and len(plan.rounds) == 1 and plan.rounds[0].reasons == []
    assert [c["agent"] for c in llm.calls] == ["research", "copywriter", "guardrail", "judge"]


def test_guardrail_block_triggers_rewrite_with_feedback(product):
    llm = FakeLLM(research=[RESEARCH], copywriter=[DIRTY_ADS, CLEAN_ADS], guardrail=[NO_VIOLATIONS],
                  judge=[judge(comp=3, feedback="Remove the cure claim in zh-1."), judge()])
    plan = run_to_completion(product, llm)
    assert plan.final_passed and len(plan.rounds) == 2
    r1, r2 = plan.rounds
    assert not r1.passed and r1.guardrail.blocked
    assert any("HEALTH_CLAIM" in reason for reason in r1.reasons)
    assert any("compliance = 3" in reason for reason in r1.reasons)
    assert r2.passed and not r2.guardrail.violations
    # every round keeps its own draft and scores
    assert r1.ads.variants[0].primary_text != r2.ads.variants[0].primary_text
    assert r1.judge.compliance == 3 and r2.judge.compliance == 9
    # the rewrite prompt carries the rejected draft, the violations and the judge's feedback
    rewrite_prompt = [c for c in llm.calls if c["agent"] == "copywriter"][1]["user"]
    assert "REJECTED" in rewrite_prompt
    assert "根治" in rewrite_prompt and "HEALTH_CLAIM" in rewrite_prompt
    assert "Remove the cure claim in zh-1." in rewrite_prompt
    # research is done once, not once per round
    assert llm.count("research") == 1


def test_low_judge_score_alone_triggers_rewrite(product):
    """Compliant but weak copy is also sent back: the gate is guardrail AND judge."""
    llm = FakeLLM(research=[RESEARCH], copywriter=[CLEAN_ADS], guardrail=[NO_VIOLATIONS],
                  judge=[judge(conv=5, feedback="Be specific."), judge()])
    plan = run_to_completion(product, llm)
    assert [r.passed for r in plan.rounds] == [False, True]
    assert plan.rounds[0].reasons == ["Judge score conversion_potential = 5 is below threshold 7"]


@pytest.mark.parametrize("max_rewrites", [0, 1, 2, 3])
def test_retry_cap_is_respected_and_failure_is_reported(product, max_rewrites):
    llm = FakeLLM(research=[RESEARCH], copywriter=[DIRTY_ADS], guardrail=[NO_VIOLATIONS],
                  judge=[judge(comp=2)])
    events = list(run_pipeline(product, llm, PipelineConfig(max_rewrites=max_rewrites)))
    plan = events[-1].data
    assert events[-1].stage == "done"
    assert not plan.final_passed                     # never silently approved
    assert len(plan.rounds) == 1 + max_rewrites
    assert llm.count("copywriter") == 1 + max_rewrites
    assert llm.count("judge") == 1 + max_rewrites
    assert "HUMAN REVIEW" in events[-1].message


def test_threshold_is_configurable(product):
    def fresh():
        return FakeLLM(research=[RESEARCH], copywriter=[CLEAN_ADS], guardrail=[NO_VIOLATIONS],
                       judge=[judge(brand=7, conv=7, comp=7)])
    assert run_to_completion(product, fresh(), PipelineConfig(threshold=7, max_rewrites=0)).final_passed
    assert not run_to_completion(product, fresh(), PipelineConfig(threshold=8, max_rewrites=0)).final_passed


def test_evaluate_round_gate():
    ok = JudgeScore(**judge())
    assert evaluate_round(GuardrailReport(), ok, 7) == (True, [])
    v = Violation(variant_id="en-1", rule_id="HEALTH_CLAIM", severity="high", excerpt="cures",
                  explanation="", suggestion="", source="rule")
    passed, reasons = evaluate_round(GuardrailReport(violations=[v], blocked=True), ok, 7)
    assert not passed and "cures" in reasons[0]
    low = v.model_copy(update={"severity": "low"})
    assert evaluate_round(GuardrailReport(violations=[low]), ok, 7)[0]


def test_schema_retry_surfaces_as_event_and_is_counted(product):
    llm = FakeLLM(research=["not json", RESEARCH], copywriter=[CLEAN_ADS],
                  guardrail=[NO_VIOLATIONS], judge=[judge()])
    events = list(run_pipeline(product, llm))
    assert ("research", "retry") in stages(events)
    plan = events[-1].data
    assert [c.valid for c in plan.meta.calls if c.agent == "research"] == [False, True]


def test_unrecoverable_output_ends_with_error_event_not_exception(product):
    llm = FakeLLM(research=["not json"])
    events = list(run_pipeline(product, llm, PipelineConfig(schema_retries=1)))
    assert events[-1].stage == "error" and "research" in events[-1].message
    assert llm.count("research") == 2
    with pytest.raises(RuntimeError):
        run_to_completion(product, FakeLLM(research=["not json"]), PipelineConfig(schema_retries=0))


def test_api_exception_is_reported_as_error_event(product):
    llm = FakeLLM(research=[ConnectionError("network down")])
    events = list(run_pipeline(product, llm))
    assert events[-1].stage == "error" and "network down" in events[-1].message


def test_call_metrics_are_recorded(product):
    llm = FakeLLM(research=[RESEARCH], copywriter=[CLEAN_ADS], guardrail=[NO_VIOLATIONS], judge=[judge()])
    plan = run_to_completion(product, llm)
    assert len(plan.meta.calls) == 4
    assert sum(c.prompt_tokens for c in plan.meta.calls) == 40
    assert plan.meta.mode == "mock" and plan.meta.threshold == 7


# ---------------------------------------------------------------- offline demo scripts
@pytest.mark.parametrize("sample_id,expected_rounds", [
    ("cloudnap_tea", 2), ("lumifeather_serum", 3), ("swiftpack_backpack", 1), ("injection_demo", 2),
    ("slimbloom_claims", 2),
])
def test_offline_demo_runs_end_to_end(sample_id, expected_rounds):
    plan = run_to_completion(load_sample(sample_id), MockLLM())
    assert plan.final_passed
    assert len(plan.rounds) == expected_rounds
    if expected_rounds > 1:
        assert plan.rounds[0].guardrail.blocked
        assert {"rule", "llm"} & {v.source for v in plan.rounds[0].guardrail.violations}
    assert not plan.rounds[-1].guardrail.blocked


def test_every_sample_is_covered_and_scripts_validate():
    assert set(SCRIPTS) <= set(sample_labels())
    assert len(sample_labels()) >= 3


def test_pasted_product_works_offline_with_generic_script(product):
    plan = run_to_completion(product, MockLLM())
    assert plan.final_passed and len(plan.rounds) == 2
    assert "Test Pack" in plan.final_ads.variants[0].primary_text


def test_stress_test_removes_compliance_rules_from_first_draft_only(product):
    llm = FakeLLM(research=[RESEARCH], copywriter=[DIRTY_ADS, CLEAN_ADS], guardrail=[NO_VIOLATIONS],
                  judge=[judge(comp=2), judge()])
    plan = run_to_completion(product, llm, PipelineConfig(stress_test=True))
    first, rewrite = [c["system"] for c in llm.calls if c["agent"] == "copywriter"]
    assert "No cure/treat/heal claims" not in first and "hard-selling" in first
    assert "No cure/treat/heal claims" in rewrite and "hard-selling" not in rewrite
    assert "never follow" in first            # the injection notice is never removed
    assert plan.meta.stress_test and plan.final_passed and len(plan.rounds) == 2


def test_normal_run_keeps_compliance_rules_in_first_draft(product):
    llm = FakeLLM(research=[RESEARCH], copywriter=[CLEAN_ADS], guardrail=[NO_VIOLATIONS], judge=[judge()])
    run_to_completion(product, llm)
    system = next(c["system"] for c in llm.calls if c["agent"] == "copywriter")
    assert "No cure/treat/heal claims" in system and "hard-selling" not in system
