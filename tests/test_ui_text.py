"""The dashboard's interface strings: every key the app uses exists in both languages."""
import re
import string
from pathlib import Path

import pytest

from gtm_agent.samples import load_sample, sample_labels
from gtm_agent.ui_text import STRINGS, t

APP = Path(__file__).resolve().parent.parent / "app.py"
CJK = re.compile(r"[\u4e00-\u9fff]")


def _fields(text: str) -> set[str]:
    return {name for _, name, _, _ in string.Formatter().parse(text) if name}


def test_every_literal_key_used_by_the_app_is_defined():
    used = set(re.findall(r"""\bt\(\s*["']([a-z_]*[a-z])["']""", APP.read_text(encoding="utf-8")))
    assert used, "no t(...) calls found in app.py"
    assert used - set(STRINGS) == set()


@pytest.mark.parametrize("prefix,suffixes", [
    ("mode_", ("deepseek", "mock")),
    ("sev_", ("high", "medium", "low")),
    ("chip_", ("deepseek", "mock")),
    ("st_", ("idle", "running", "done", "blocked", "rewrite")),
    ("src_", ("sample", "paste", "url", "rule", "llm")),
    ("card_", ("research", "copywriter", "guardrail", "judge")),
    ("dim_", ("brand_consistency", "conversion_potential", "compliance")),
])
def test_dynamically_built_keys_are_defined(prefix, suffixes):
    for s in suffixes:
        assert prefix + s in STRINGS


def test_both_languages_use_the_same_placeholders():
    for key, (en, zh) in STRINGS.items():
        assert _fields(en) == _fields(zh), key


def test_english_strings_contain_no_chinese():
    for key, (en, _) in STRINGS.items():
        assert not CJK.search(en), key


def test_t_picks_language_and_fills_placeholders():
    assert t("guard_blocked", "en", r=1, n=3) == "Round 1: 3 blocked"
    assert t("guard_blocked", "zh-Hant", r=1, n=3) == "第 1 輪：攔截 3 項"


def test_sample_labels_follow_the_interface_language():
    en, zh = sample_labels("en"), sample_labels("zh-Hant")
    assert en.keys() == zh.keys()
    assert all(not CJK.search(label) for label in en.values())
    assert all(CJK.search(label) for label in zh.values())
    # the English label is display-only and must not leak into the product model
    assert load_sample("cloudnap_tea").name.startswith("眠雲")


@pytest.mark.parametrize("language", ["en", "zh-Hant"])
def test_dashboard_renders_in_each_language(language, monkeypatch):
    from streamlit.testing.v1 import AppTest

    monkeypatch.setenv("DEEPSEEK_API_KEY", "")   # force offline demo mode; .env does not override
    at = AppTest.from_file(str(APP), default_timeout=60)
    at.session_state["ui_lang"] = language
    at.run()
    assert not at.exception
    assert [s.value for s in at.subheader] == [t("h_input", language)]
    assert t("go", language) in [b.label for b in at.button]
    assert at.sidebar.header[0].value == t("settings", language)
