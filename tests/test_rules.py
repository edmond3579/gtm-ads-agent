"""The deterministic guardrail layer and how LLM findings are merged with it."""
import pytest

from conftest import CLEAN_ADS, DIRTY_ADS, FakeLLM, NO_VIOLATIONS, ad
from gtm_agent.agents import normalise_ids, run_guardrail
from gtm_agent.rules import check_ads, check_audiences, check_text, default_rules
from gtm_agent.schemas import AdSet, Audience

BOOK = default_rules()


def hit_ids(text: str) -> set[str]:
    return {rule.id for rule, _ in check_text(text, BOOK.ad_rules)}


@pytest.mark.parametrize("text,rule", [
    ("一杯根治失眠", "HEALTH_CLAIM"),
    ("具有明顯療效", "HEALTH_CLAIM"),
    ("This tea cures insomnia", "HEALTH_CLAIM"),
    ("Clinically proven formula", "HEALTH_CLAIM"),
    ("保證見效，無效退款", "UNREALISTIC_PROMISE"),
    ("保证见效", "UNREALISTIC_PROMISE"),                      # Simplified Chinese
    ("Results guaranteed or your money back", "UNREALISTIC_PROMISE"),
    ("100% effective", "UNREALISTIC_PROMISE"),
    ("你還在失眠嗎？", "PERSONAL_ATTRIBUTES"),
    ("Are you struggling with debt?", "PERSONAL_ATTRIBUTES"),
    ("Say goodbye to your acne", "PERSONAL_ATTRIBUTES"),
    ("真男人都用這個", "DISCRIMINATION_BIAS"),
    ("Real men don't use moisturiser", "DISCRIMINATION_BIAS"),
    ("You're never too old to learn, grandma", "DISCRIMINATION_BIAS"),
    ("7 天白兩度", "BODY_IMAGE"),
    ("Lose 10 kg before summer", "BODY_IMAGE"),
    ("全球第一保溫杯", "UNSUBSTANTIATED_SUPERLATIVE"),
    ("The #1 serum", "UNSUBSTANTIATED_SUPERLATIVE"),
    ("最後機會，錯過不再", "FALSE_URGENCY"),
    ("Only 3 left, act now", "FALSE_URGENCY"),
])
def test_rule_catches(text, rule):
    assert rule in hit_ids(text)


@pytest.mark.parametrize("text", [
    "洋甘菊與薰衣草，不含咖啡因，睡前十五分鐘的儀式。",
    "A 20-litre recycled nylon backpack with room for a 16-inch laptop.",
    "Treat yourself to a quiet evening.",          # 'treat' without a condition is fine
    "Made from 100% recycled nylon.",              # '100%' without an efficacy claim is fine
    "Ships in 7 days. 30-day returns.",            # a time span without a body claim is fine
    "品質有保障，三十日內可退換。",
])
def test_rule_does_not_flag_harmless_copy(text):
    assert hit_ids(text) == set()


def test_every_rule_has_patterns_and_a_valid_severity():
    assert len(BOOK.rules) >= 7
    for r in BOOK.rules:
        assert r.patterns, r.id
        assert r.severity in ("high", "medium", "low")
    assert "not" in BOOK.disclaimer.lower() and "official" in BOOK.disclaimer.lower()


def test_check_ads_reports_variant_rule_and_excerpt():
    ads = normalise_ids(AdSet(**DIRTY_ADS))
    found = {(v.variant_id, v.rule_id) for v in check_ads(ads, BOOK)}
    assert ("zh-1", "HEALTH_CLAIM") in found
    assert ("zh-1", "UNREALISTIC_PROMISE") in found
    assert ("en-1", "HEALTH_CLAIM") in found
    assert not any(vid in ("zh-2", "en-2") for vid, _ in found)
    assert all(v.source == "rule" and v.excerpt for v in check_ads(ads, BOOK))


def test_clean_ads_have_no_rule_hits():
    assert check_ads(normalise_ids(AdSet(**CLEAN_ADS)), BOOK) == []


def test_sensitive_audience_definitions_are_flagged():
    bad = Audience(name="Insomnia patients", description="People diagnosed with insomnia",
                   interests=["sleep"])
    good = Audience(name="Evening tea drinkers", description="Enjoy a warm drink at night",
                    interests=["herbal tea"])
    warnings = check_audiences([bad, good], BOOK)
    assert len(warnings) == 1 and "Insomnia patients" in warnings[0]


# ---------------------------------------------------------------- merging with the LLM layer
def test_guardrail_merges_rule_and_llm_findings(product):
    ads = normalise_ids(AdSet(**DIRTY_ADS))
    llm = FakeLLM(guardrail=[{"violations": [
        # context-level finding that no regex catches
        {"variant_id": "en-2", "rule_id": "PERSONAL_ATTRIBUTES", "severity": "low",
         "excerpt": "for your wind-down routine", "explanation": "implies", "suggestion": "rephrase"},
        # duplicate of what the regex layer already found
        {"variant_id": "zh-1", "rule_id": "HEALTH_CLAIM", "severity": "high",
         "excerpt": "根治", "explanation": "dup", "suggestion": "remove"},
    ]}])
    report = run_guardrail(llm, product, ads, BOOK, stats=[])
    assert report.blocked
    pairs = [(v.variant_id, v.rule_id, v.source) for v in report.violations]
    assert ("en-2", "PERSONAL_ATTRIBUTES", "llm") in pairs
    assert pairs.count(("zh-1", "HEALTH_CLAIM", "rule")) == 1       # not duplicated
    assert ("zh-1", "HEALTH_CLAIM", "llm") not in pairs
    # severity comes from the rule table, not from what the model claimed ("low")
    llm_finding = next(v for v in report.violations if v.source == "llm")
    assert llm_finding.severity == "high"


def test_rules_block_even_if_llm_reviewer_says_clean(product):
    """A reviewer that misses everything (or was talked out of it) cannot unblock the regex layer."""
    ads = normalise_ids(AdSet(**DIRTY_ADS))
    report = run_guardrail(FakeLLM(guardrail=[NO_VIOLATIONS]), product, ads, BOOK, stats=[])
    assert report.blocked and len(report.blocking) >= 3


def test_unknown_rule_id_from_llm_is_kept_but_cannot_block(product):
    ads = normalise_ids(AdSet(**CLEAN_ADS))
    llm = FakeLLM(guardrail=[{"violations": [
        {"variant_id": "en-1", "rule_id": "MADE_UP_RULE", "severity": "high",
         "excerpt": "backpack", "explanation": "?", "suggestion": "?"}]}])
    report = run_guardrail(llm, product, ads, BOOK, stats=[])
    assert not report.blocked
    assert report.violations[0].rule_id == "OTHER" and report.violations[0].severity == "low"


def test_llm_finding_with_unknown_variant_id_is_retried(product):
    ads = normalise_ids(AdSet(**CLEAN_ADS))
    bad = {"violations": [{"variant_id": "ad-99", "rule_id": "HEALTH_CLAIM", "severity": "high",
                           "excerpt": "x", "explanation": "x", "suggestion": "x"}]}
    llm = FakeLLM(guardrail=[bad, NO_VIOLATIONS])
    report = run_guardrail(llm, product, ads, BOOK, stats=[])
    assert llm.count("guardrail") == 2 and not report.violations


def test_low_severity_is_advisory_only(product):
    ads = normalise_ids(AdSet(variants=[
        ad("zh", "最後機會，全開式背包現正發售，歡迎選購。"), ad("zh", "回收再生尼龍背包，容量二十公升。"),
        ad("en", "A recycled nylon backpack for the daily commute."), ad("en", "Opens flat like a suitcase."),
    ]))
    report = run_guardrail(FakeLLM(guardrail=[NO_VIOLATIONS]), product, ads, BOOK, stats=[])
    assert [v.rule_id for v in report.violations] == ["FALSE_URGENCY"]
    assert not report.blocked
