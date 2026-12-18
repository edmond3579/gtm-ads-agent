"""Output validation and the schema-retry loop in call_structured."""
import pytest
from pydantic import ValidationError

from conftest import CLEAN_ADS, FakeLLM, ad, judge
from gtm_agent.agents import _count_check, normalise_ids
from gtm_agent.llm import DiskCache, StructuredOutputError, call_structured, extract_json
from gtm_agent.schemas import AdSet, AdVariant, JudgeScore


def test_valid_output_is_parsed_first_time():
    llm = FakeLLM(judge=[judge()])
    stats = []
    out = call_structured(llm, agent="judge", system="s", user="u", schema=JudgeScore, stats=stats)
    assert out.compliance == 9
    assert llm.count("judge") == 1
    assert [s.valid for s in stats] == [True]


def test_schema_is_embedded_in_system_prompt():
    llm = FakeLLM(judge=[judge()])
    call_structured(llm, agent="judge", system="SYS", user="u", schema=JudgeScore)
    system = llm.calls[0]["system"]
    assert system.startswith("SYS")
    assert "conversion_potential" in system and "JSON Schema" in system


def test_invalid_json_then_valid_retries_and_feeds_back_errors():
    llm = FakeLLM(judge=["this is not json", judge()])
    stats, retries = [], []
    out = call_structured(llm, agent="judge", system="s", user="ORIGINAL TASK", schema=JudgeScore,
                          stats=stats, on_retry=lambda n, e: retries.append((n, e)))
    assert out.brand_consistency == 8
    assert llm.count("judge") == 2
    assert [s.valid for s in stats] == [False, True]
    assert len(retries) == 1
    second_user = llm.calls[1]["user"]
    assert second_user.startswith("ORIGINAL TASK")          # the task is kept
    assert "rejected by the validator" in second_user       # and the errors are appended


def test_out_of_range_score_is_rejected_and_retried():
    llm = FakeLLM(judge=[judge(comp=11), judge(comp=9)])
    out = call_structured(llm, agent="judge", system="s", user="u", schema=JudgeScore)
    assert out.compliance == 9
    assert "compliance" in llm.calls[1]["user"]


def test_gives_up_after_retry_budget():
    llm = FakeLLM(judge=["{}"])
    stats = []
    with pytest.raises(StructuredOutputError):
        call_structured(llm, agent="judge", system="s", user="u", schema=JudgeScore,
                        max_retries=2, stats=stats)
    assert llm.count("judge") == 3                # 1 attempt + 2 retries, then stop
    assert all(not s.valid for s in stats)


def test_extra_check_failure_triggers_retry():
    only_zh = {"variants": [v for v in CLEAN_ADS["variants"] if v["language"] == "zh"]}
    llm = FakeLLM(copywriter=[only_zh, CLEAN_ADS])
    out = call_structured(llm, agent="copywriter", system="s", user="u", schema=AdSet,
                          extra_check=_count_check(2))
    assert len(out.variants) == 4
    assert "expected exactly 2 variants with language 'en'" in llm.calls[1]["user"]


def test_markdown_fenced_json_is_accepted():
    assert extract_json('```json\n{"a": 1}\n```') == '{"a": 1}'
    assert extract_json('Here you go: {"a": 1} hope that helps') == '{"a": 1}'


def test_ad_variant_rejects_unknown_cta_and_overlong_headline():
    with pytest.raises(ValidationError):
        AdVariant(**ad("en", "A perfectly fine primary text.", cta="BUY_BITCOIN"))
    with pytest.raises(ValidationError):
        AdVariant(**ad("en", "A perfectly fine primary text.", headline="x" * 200))


def test_judge_accepts_integral_floats_but_not_fractions():
    assert JudgeScore(**judge(brand=8.0)).brand_consistency == 8
    with pytest.raises(ValidationError):
        JudgeScore(**judge(brand=8.5))


def test_ids_are_normalised_regardless_of_model_output():
    ads = AdSet(**CLEAN_ADS)
    ads.variants[0].id = "whatever"
    assert [v.id for v in normalise_ids(ads).variants] == ["zh-1", "zh-2", "en-1", "en-2"]


def test_disk_cache_roundtrip_and_key_sensitivity(tmp_path):
    cache = DiskCache(tmp_path)
    k1 = DiskCache.key("m", "sys", "user", 0.0)
    assert cache.get(k1) is None
    cache.set(k1, {"text": "hello"})
    assert cache.get(k1) == {"text": "hello"}
    assert DiskCache.key("m", "sys", "user changed", 0.0) != k1   # prompt change => new key
    assert DiskCache.key("m2", "sys", "user", 0.0) != k1          # model change => new key


def test_deepseek_client_serves_repeat_calls_from_cache_without_calling_the_api(tmp_path):
    from types import SimpleNamespace
    from gtm_agent.llm import DeepSeekClient

    client = DeepSeekClient(api_key="test-not-a-real-key", cache=DiskCache(tmp_path))
    api_calls = []

    def fake_create(**kwargs):
        api_calls.append(kwargs)
        return SimpleNamespace(
            model="served-model",
            choices=[SimpleNamespace(message=SimpleNamespace(content='{"ok": true}'))],
            usage=SimpleNamespace(prompt_tokens=7, completion_tokens=3),
        )

    client._client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=fake_create)))
    first = client.complete(agent="judge", system="s", user="u", meta={})
    second = client.complete(agent="judge", system="s", user="u", meta={})
    third = client.complete(agent="judge", system="s", user="different", meta={})
    assert (first.cached, second.cached, third.cached) == (False, True, False)
    assert first.text == second.text and len(api_calls) == 2
    assert api_calls[0]["response_format"] == {"type": "json_object"}
    assert api_calls[0]["temperature"] == 0.0          # judge runs at temperature 0
    assert client.served_model == "served-model"
