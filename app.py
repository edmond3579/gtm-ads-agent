"""Streamlit dashboard for the GTM Ads Agent.

Run:  streamlit run app.py
The UI is available in English (default) and Traditional Chinese; switch in the
sidebar. Interface strings live in gtm_agent/ui_text.py.
"""
from __future__ import annotations

import html
import os
import re

import pandas as pd
import streamlit as st
from dotenv import load_dotenv

from gtm_agent.fetch import FetchError, fetch_product_page
from gtm_agent.llm import DeepSeekClient, DiskCache
from gtm_agent.mock_llm import MockLLM
from gtm_agent.pipeline import Event, PipelineConfig, run_pipeline
from gtm_agent.report import summarise_calls, to_csv, to_json, to_markdown
from gtm_agent.rules import default_rules
from gtm_agent.samples import load_sample, sample_labels
from gtm_agent.schemas import AdSet, GTMPlan, ProductInput, RoundRecord
from gtm_agent.ui_text import DIMENSIONS, t as _t

load_dotenv()
st.set_page_config(page_title="GTM Ads Agent", page_icon=":material/campaign:", layout="wide")

CSS = """
<style>
[data-testid="stToolbar"], [data-testid="stDecoration"], footer {display: none !important;}
.block-container {padding-top: 3.6rem; padding-bottom: 3rem; max-width: 1240px;}
h3 {font-size: 1.02rem !important; font-weight: 600 !important; letter-spacing: 0;
    padding-top: 1.1rem !important; color: #1c2b33;}
.ga-top {display: flex; align-items: center; gap: 12px; padding-bottom: 14px;
         border-bottom: 1px solid #dde1e6; margin-bottom: 6px;}
.ga-logo {width: 34px; height: 34px; border-radius: 8px; background: #1b4dd8; color: #fff;
          font-weight: 700; font-size: 15px; display: flex; align-items: center; justify-content: center;}
.ga-name {font-size: 1.12rem; font-weight: 650; color: #1c2b33; line-height: 1.2;}
.ga-sub {font-size: .8rem; color: #65737e;}
.ga-card {border: 1px solid #dde1e6; border-radius: 8px; padding: 12px 14px; background: #fff; height: 100%;}
.ga-card-title {font-size: .86rem; font-weight: 600; color: #1c2b33; margin-bottom: 8px;}
.ga-card-detail {font-size: .78rem; color: #65737e; margin-top: 8px; min-height: 1.2em;}
.ga-pill {display: inline-block; font-size: .7rem; font-weight: 600; padding: 2px 9px; border-radius: 999px;}
.ga-pill.idle {background: #eef0f3; color: #65737e;}
.ga-pill.running {background: #e3ecff; color: #1b4dd8;}
.ga-pill.done {background: #e2f4e8; color: #17723a;}
.ga-pill.blocked {background: #fde7e7; color: #b42318;}
.ga-pill.rewrite {background: #fdf0d9; color: #93590a;}
.ga-score {border: 1px solid #dde1e6; border-radius: 8px; padding: 12px 14px; background: #fff;}
.ga-score-label {font-size: .78rem; color: #65737e;}
.ga-score-val {font-size: 1.6rem; font-weight: 650; color: #1c2b33; line-height: 1.3;}
.ga-score-val small {font-size: .85rem; font-weight: 500; color: #8a96a0;}
.ga-delta {font-size: .76rem; font-weight: 600; margin-left: 8px;}
.ga-delta.up {color: #17723a;} .ga-delta.down {color: #b42318;} .ga-delta.flat {color: #8a96a0;}
.ga-bar {height: 5px; border-radius: 3px; background: #eef0f3; margin: 6px 0 7px; overflow: hidden;}
.ga-bar i {display: block; height: 100%; border-radius: 3px;}
.ga-score.ok .ga-bar i {background: #2f9e57;} .ga-score.bad .ga-bar i {background: #d9483b;}
.ga-score-state {font-size: .74rem; font-weight: 600;}
.ga-score.ok .ga-score-state {color: #17723a;} .ga-score.bad .ga-score-state {color: #b42318;}
.ga-ad {border: 1px solid #dde1e6; border-radius: 10px; background: #fff; margin-bottom: 14px; overflow: hidden;}
.ga-ad-head {display: flex; align-items: center; gap: 10px; padding: 12px 14px 8px;}
.ga-avatar {width: 36px; height: 36px; border-radius: 50%; background: #e3ecff; color: #1b4dd8;
            font-weight: 700; display: flex; align-items: center; justify-content: center; flex: none;}
.ga-brand {font-size: .86rem; font-weight: 600; color: #1c2b33; line-height: 1.25;}
.ga-sp {font-size: .72rem; color: #8a96a0;}
.ga-id {margin-left: auto; font-size: .7rem; color: #8a96a0; border: 1px solid #dde1e6;
        border-radius: 4px; padding: 1px 6px; font-family: ui-monospace, Consolas, monospace;}
.ga-ad-text {padding: 0 14px 10px; font-size: .88rem; color: #1c2b33; line-height: 1.5; white-space: pre-wrap;}
.ga-ad-media {height: 84px; background: repeating-linear-gradient(135deg, #f3f5f7, #f3f5f7 12px, #eceff2 12px, #eceff2 24px);
              color: #8a96a0; font-size: .74rem; display: flex; align-items: center; justify-content: center;}
.ga-ad-foot {display: flex; align-items: center; gap: 12px; padding: 10px 14px; background: #f7f8fa;
             border-top: 1px solid #dde1e6;}
.ga-ad-headline {font-size: .9rem; font-weight: 600; color: #1c2b33; line-height: 1.3;}
.ga-ad-desc {font-size: .78rem; color: #65737e;}
.ga-cta {margin-left: auto; flex: none; font-size: .78rem; font-weight: 600; color: #1c2b33;
         background: #e4e6eb; border-radius: 6px; padding: 7px 12px; white-space: nowrap;}
.ga-col-title {font-size: .76rem; font-weight: 600; color: #65737e; text-transform: uppercase;
               letter-spacing: .04em; margin: 2px 0 8px;}
.ga-mode {margin-left: auto; font-size: .72rem; font-weight: 600; padding: 4px 11px; border-radius: 999px;
          background: #e3ecff; color: #1b4dd8;}
.ga-mode.mock {background: #eef0f3; color: #65737e;}
.ga-steps {display: flex; background: #fff; border: 1px solid #dde1e6; border-radius: 10px; padding: 16px 8px;}
.ga-step {flex: 1; display: flex; gap: 10px; padding: 0 12px; position: relative; min-width: 0;}
.ga-step + .ga-step {border-left: 1px solid #eef0f3;}
.ga-num {width: 26px; height: 26px; border-radius: 50%; flex: none; font-size: .76rem; font-weight: 700;
         display: flex; align-items: center; justify-content: center; background: #eef0f3; color: #65737e;}
.ga-step.running .ga-num {background: #1b4dd8; color: #fff; box-shadow: 0 0 0 4px #e3ecff;}
.ga-step.done .ga-num {background: #2f9e57; color: #fff;}
.ga-step.blocked .ga-num {background: #d9483b; color: #fff;}
.ga-step.rewrite .ga-num {background: #e19a1c; color: #fff; box-shadow: 0 0 0 4px #fdf0d9;}
.ga-step-title {font-size: .84rem; font-weight: 600; color: #1c2b33; line-height: 1.3;}
.ga-step-detail {font-size: .76rem; color: #65737e; margin-top: 2px; min-height: 1.2em;}
.ga-step .ga-pill {margin-top: 6px;}
.ga-ev {display: flex; gap: 10px; align-items: flex-start; font-size: .86rem; color: #1c2b33;
        line-height: 1.5; padding: 2px 2px;}
.ga-dot {width: 8px; height: 8px; border-radius: 50%; margin-top: 7px; flex: none; background: #8a96a0;}
.ga-ev.ok .ga-dot {background: #2f9e57;} .ga-ev.warn .ga-dot {background: #e19a1c;}
.ga-ev.bad .ga-dot {background: #d9483b;} .ga-ev.info .ga-dot {background: #1b4dd8;}
.ga-ev ul {margin: 4px 0 0 0; padding-left: 18px; color: #4a5863; font-size: .82rem;}
.ga-ev pre {margin: 6px 0 0; font-size: .74rem; background: #f3f5f7; padding: 8px; border-radius: 6px; white-space: pre-wrap;}
.ga-ev code {font-size: .78rem; background: #f3f5f7; padding: 1px 4px; border-radius: 4px;}
.ga-rings {display: flex; gap: 12px;}
.ga-ringcard {flex: 1; display: flex; align-items: center; gap: 14px; border: 1px solid #dde1e6;
              border-radius: 10px; padding: 12px 14px; background: #fff; min-width: 0;}
.ga-ring {width: 52px; height: 52px; border-radius: 50%; flex: none; display: flex; align-items: center;
          justify-content: center;}
.ga-ring span {width: 40px; height: 40px; border-radius: 50%; background: #fff; display: flex;
               align-items: center; justify-content: center; font-size: 1.02rem; font-weight: 700; color: #1c2b33;}
.ga-ring-label {font-size: .8rem; font-weight: 600; color: #1c2b33; line-height: 1.3;}
.ga-ring-state {font-size: .74rem; font-weight: 600; margin-top: 2px;}
.ga-ring-state.ok {color: #17723a;} .ga-ring-state.bad {color: #b42318;}
[data-testid="stElementContainer"]:has(.ga-steps) {position: sticky; top: 3.4rem; z-index: 50;}
.ga-steps {box-shadow: 0 2px 10px rgba(28, 43, 51, .06);}
/* ---- ads-manager style workspace: grey canvas, white cards, sticky preview column ---- */
.stApp, [data-testid="stAppViewContainer"], [data-testid="stMain"] {background: #f0f2f5;}
[data-testid="stHeader"] {background: transparent;}
html, body, .stApp, .stApp * {font-family: "Segoe UI", Helvetica, Arial, "Microsoft JhengHei", sans-serif;}
[data-testid="stIconMaterial"], .stApp [class*="material"] {font-family: "Material Symbols Rounded" !important;}
.block-container {max-width: 1360px; padding-top: 3.2rem;}
[data-testid="stSidebar"] {background: #fff; border-right: 1px solid #dadde1;}
.ga-top {background: #fff; border: 1px solid #dadde1; border-radius: 10px; padding: 12px 16px; margin-bottom: 0;}
.ga-logo {background: #0866ff; border-radius: 50%;}
.ga-crumb {font-size: .78rem; color: #65676b;} .ga-crumb b {color: #1c1e21; font-weight: 600;}
.st-key-card_input, .st-key-card_run, .st-key-card_plan, .st-key-card_preview {
  background: #fff; border: 1px solid #dadde1 !important; border-radius: 10px; padding: 4px 2px;
  box-shadow: 0 1px 2px rgba(0, 0, 0, .04);}
.st-key-card_input, .st-key-card_run, .st-key-card_plan, .st-key-card_preview {padding: 14px 16px 16px !important;}
.ga-ringcard {padding: 10px 12px; gap: 10px;} .ga-ring-label {font-size: .76rem;}
h3 {padding-top: .2rem !important; font-size: 1rem !important; color: #1c1e21;}
.ga-card-h {font-size: 1rem; font-weight: 600; color: #1c1e21;}
.ga-card-sub {font-size: .76rem; color: #65676b; margin-top: 2px; line-height: 1.4;}
.stButton > button, .stDownloadButton > button {border-radius: 6px; font-weight: 600;}
.stButton > button[kind="primary"] {background: #0866ff; border-color: #0866ff; padding: .45rem 1.3rem;}
[data-testid="stColumn"]:has(.ga-preview-anchor) {position: sticky; top: 3.4rem; align-self: flex-start;}
.ga-pv-status {display: flex; align-items: center; gap: 8px; margin: 10px 0 10px; font-size: .78rem; color: #65676b;}
.ga-pv-empty {border: 1px dashed #ccd0d5; border-radius: 8px; padding: 34px 16px; text-align: center;
              color: #8a8d91; font-size: .82rem; margin-top: 10px;}
.ga-pv-lang {font-size: .7rem; font-weight: 600; color: #65676b; text-transform: uppercase; letter-spacing: .04em;
             margin: 10px 0 6px;}
.ga-ad {border-color: #dadde1; border-radius: 8px;}
.ga-avatar {background: #e7f0ff; color: #0866ff;}
.ga-ad-media {height: 120px;}
.ga-ad-foot {background: #f0f2f5; border-top: none;}
.ga-ad-domain {font-size: .66rem; color: #65676b; text-transform: uppercase; letter-spacing: .03em;}
.ga-cta {background: #e4e6eb; color: #050505; border-radius: 6px;}
.ga-ad-actions {display: flex; justify-content: space-around; padding: 7px 0; border-top: 1px solid #e4e6eb;
                font-size: .76rem; font-weight: 600; color: #65676b;}
.ga-pill.running, .ga-mode {background: #e7f0ff; color: #0866ff;}
.ga-step.running .ga-num {background: #0866ff; box-shadow: 0 0 0 4px #e7f0ff;}
.ga-ev.info .ga-dot {background: #0866ff;}
.ga-steps {border-color: #dadde1;}
</style>
"""


def lang() -> str:
    return st.session_state.get("ui_lang", "en")


def t(key: str, **kw) -> str:
    return _t(key, lang(), **kw)


def dim(name: str) -> str:
    return t("dim_" + name)


# ------------------------------------------------------------------ sidebar
def sidebar() -> tuple[str, PipelineConfig, bool]:
    has_key = bool(os.getenv("DEEPSEEK_API_KEY"))
    with st.sidebar:
        st.radio("Language / 介面語言", ["en", "zh-Hant"], key="ui_lang", horizontal=True,
                 format_func=lambda x: "English" if x == "en" else "繁體中文")
        en = lang() == "en"
        st.header(t("settings"))
        if has_key:
            mode = st.radio(t("mode"), ["deepseek", "mock"], format_func=lambda m: t("mode_" + m))
        else:
            mode = "mock"
            st.info(t("no_key"))
        threshold = st.slider(t("threshold"), 5, 9, 7, help=t("threshold_help"))
        max_rewrites = st.slider(t("max_rewrites"), 0, 3, 2, help=t("max_rewrites_help"))
        if mode == "deepseek":
            n = st.slider(t("variants"), 1, 3, 2)
            zh_variant = st.radio(t("zh_variant"), ["Traditional", "Simplified"],
                                  format_func=lambda x: "繁體" if x == "Traditional" else "简体",
                                  horizontal=True)
            # Keyed by UI language so the default follows the interface language.
            report_language = st.radio(t("report_language"), ["en", "zh-Hant"] if en else ["zh-Hant", "en"],
                                       format_func=lambda x: "繁體中文" if x == "zh-Hant" else "English",
                                       horizontal=True, key=f"report_language_{lang()}")
            use_cache = st.checkbox(t("cache"), value=True, help=t("cache_help"))
            stress = st.checkbox(t("stress"), value=False, help=t("stress_help"))
        else:
            # Offline demo responses are scripted in Traditional Chinese.
            n, zh_variant, report_language, use_cache, stress = 2, "Traditional", "zh-Hant", False, False

        book = default_rules()
        with st.expander(t("rule_table")):
            st.caption(t("rule_table_note"))
            st.dataframe(
                pd.DataFrame([{t("col_rule"): r.id, t("col_severity"): t("sev_" + r.severity),
                               t("col_note"): r.name if en else (r.name_zh or r.name)}
                              for r in book.rules]),
                hide_index=True, use_container_width=True)
    cfg = PipelineConfig(threshold=threshold, max_rewrites=max_rewrites, variants_per_language=n,
                         zh_variant=zh_variant, report_language=report_language, stress_test=stress)
    return mode, cfg, use_cache


# ------------------------------------------------------------------ input
def product_input() -> ProductInput | None:
    st.subheader(t("h_input"))
    source = st.radio(t("input_method"), ["sample", "paste", "url"], horizontal=True,
                      format_func=lambda s: t("src_" + s), label_visibility="collapsed")
    if source == "sample":
        labels = sample_labels(lang())
        sid = st.selectbox(t("pick_sample"), list(labels), format_func=labels.get)
        product = load_sample(sid)
        with st.expander(t("view_product"), expanded=False):
            st.text(product.raw_text)
        return product

    if source == "paste":
        c1, c2 = st.columns([2, 1])
        name = c1.text_input(t("product_name"), placeholder=t("product_name_ph"))
        hint = c2.text_input(t("market_hint"), placeholder=t("market_hint_ph"))
        text = st.text_area(t("product_data"), height=220, placeholder=t("product_data_ph"))
        if name.strip() and len(text.strip()) >= 10:
            return ProductInput(name=name.strip(), raw_text=text.strip(), market_hint=hint.strip() or None)
        st.caption(t("need_input"))
        return None

    # URL
    url = st.text_input(t("url"), placeholder="https://")
    if st.button(t("fetch"), disabled=not url.strip()):
        try:
            with st.spinner(t("fetching")):
                page = fetch_product_page(url)
            st.session_state["fetched"] = {"url": page.url, "title": page.title, "text": page.text}
            st.session_state.pop("fetch_error", None)
        except FetchError as err:
            st.session_state["fetch_error"] = str(err)
            st.session_state.pop("fetched", None)
    if st.session_state.get("fetch_error"):
        st.error(t("fetch_failed", err=st.session_state["fetch_error"]))
        return None
    fetched = st.session_state.get("fetched")
    if not fetched:
        st.caption(t("fetch_note"))
        return None
    st.success(t("fetched", n=len(fetched["text"])))
    c1, c2 = st.columns([2, 1])
    name = c1.text_input(t("product_name"), value=fetched["title"][:200])
    hint = c2.text_input(t("market_hint"))
    text = st.text_area(t("fetched_text"), value=fetched["text"], height=220)
    if name.strip() and len(text.strip()) >= 10:
        return ProductInput(name=name.strip(), raw_text=text.strip(), source_url=fetched["url"],
                            market_hint=hint.strip() or None)
    return None


# ------------------------------------------------------------------ rendering helpers
def esc(text: object) -> str:
    """Model output and product data are untrusted: always escape before putting them in HTML."""
    return html.escape(str(text), quote=True)


def ad_card(v, brand: str) -> str:
    """One feed-style ad mock-up. Every value is escaped: ad copy is model output."""
    latin = re.search(r"[A-Za-z]", brand)
    initial = latin.group(0).upper() if latin else (brand[:1] or "A")
    return f'''<div class="ga-ad">
<div class="ga-ad-head"><div class="ga-avatar">{esc(initial)}</div>
<div><div class="ga-brand">{esc(brand or "Brand")}</div><div class="ga-sp">{esc(t("sponsored"))}</div></div>
<span class="ga-id">{esc(v.id)}</span></div>
<div class="ga-ad-text">{esc(v.primary_text)}</div>
<div class="ga-ad-media">{esc(t("creative_slot"))}</div>
<div class="ga-ad-foot"><div><div class="ga-ad-domain">{esc(t("ad_domain"))}</div>
<div class="ga-ad-headline">{esc(v.headline)}</div><div class="ga-ad-desc">{esc(v.description)}</div></div>
<span class="ga-cta">{esc(v.cta.replace("_", " ").capitalize())}</span></div>
<div class="ga-ad-actions"><span>{esc(t("act_like"))}</span><span>{esc(t("act_comment"))}</span>
<span>{esc(t("act_share"))}</span></div></div>'''


def render_ads(ads: AdSet, brand: str = "") -> None:
    zh = [v for v in ads.variants if v.language == "zh"]
    en = [v for v in ads.variants if v.language == "en"]
    col_zh, col_en = st.columns(2)
    for col, title, variants in ((col_zh, t("ads_zh"), zh), (col_en, t("ads_en"), en)):
        cards = "".join(ad_card(v, brand) for v in variants)
        col.html(f'<div class="ga-col-title">{esc(title)}</div>{cards}')


def render_preview(slot, ads: AdSet | None, brand: str = "", label: str = "", kind: str = "idle") -> None:
    """Right-hand preview column: the first Chinese and first English variant of the latest draft."""
    if ads is None:
        slot.html(f'<div class="ga-pv-empty">{esc(t("pv_empty"))}</div>')
        return
    parts = [f'<div class="ga-pv-status"><span class="ga-pill {kind}">{esc(label)}</span></div>']
    for code, title in (("zh", t("ads_zh")), ("en", t("ads_en"))):
        first = next((v for v in ads.variants if v.language == code), None)
        if first is not None:
            parts.append(f'<div class="ga-pv-lang">{esc(title)}</div>{ad_card(first, brand)}')
    slot.html("".join(parts))


def violations_df(violations) -> pd.DataFrame:
    return pd.DataFrame([
        {t("col_ad"): v.variant_id, t("col_rule"): v.rule_id, t("col_severity"): t("sev_" + v.severity),
         t("col_source"): t("src_" + v.source), t("col_excerpt"): v.excerpt, t("col_note"): v.explanation,
         t("col_suggestion"): v.suggestion}
        for v in violations
    ])


def md_inline(text: object) -> str:
    """Escape, then allow only **bold** and `code` from our own interface strings."""
    out = esc(text)
    out = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", out)
    return re.sub(r"`(.+?)`", r"<code>\1</code>", out)


def event(slot, kind: str, text: str, items=None, pre: str | None = None) -> None:
    """One line in the activity log. kind: ok | warn | bad | info."""
    extra = ""
    if items:
        extra += "<ul>" + "".join(f"<li>{esc(i)}</li>" for i in items) + "</ul>"
    if pre:
        extra += f"<pre>{esc(pre)}</pre>"
    slot.html(f'<div class="ga-ev {kind}"><span class="ga-dot"></span><div>{md_inline(text)}{extra}</div></div>')


def render_scores(record: RoundRecord, threshold: int, previous: RoundRecord | None = None) -> None:
    cards = []
    for name, score in record.judge.as_dict().items():
        delta = ""
        if previous is not None:
            d = score - previous.judge.as_dict()[name]
            cls = "up" if d > 0 else "down" if d < 0 else "flat"
            delta = f'<span class="ga-delta {cls}">{d:+d}</span>'
        ok = score >= threshold
        colour = "#2f9e57" if ok else "#d9483b"
        cards.append(
            f'<div class="ga-ringcard"><div class="ga-ring" style="background:conic-gradient({colour} {score * 10}%, '
            f'#eef0f3 0)"><span>{score}</span></div><div><div class="ga-ring-label">{esc(dim(name))}</div>'
            f'<div class="ga-ring-state {"ok" if ok else "bad"}">'
            f'{esc(t("score_pass" if ok else "score_fail"))}{delta}</div></div></div>')
    st.html(f'<div class="ga-rings">{"".join(cards)}</div>')


def render_cards(slot, states: dict[str, tuple[str, str]]) -> None:
    steps = []
    for n, key in enumerate(("research", "copywriter", "guardrail", "judge"), 1):
        status, detail = states[key]
        steps.append(
            f'<div class="ga-step {status}"><div class="ga-num">{n}</div><div>'
            f'<div class="ga-step-title">{esc(t("card_" + key))}</div>'
            f'<div class="ga-step-detail">{esc(detail)}</div>'
            f'<span class="ga-pill {status}">{esc(t("st_" + status))}</span></div></div>')
    slot.html(f'<div class="ga-steps">{"".join(steps)}</div>')


def run(product: ProductInput, mode: str, cfg: PipelineConfig, use_cache: bool, preview) -> None:
    if mode == "deepseek":
        client = DeepSeekClient(cache=DiskCache() if use_cache else None)
    else:
        client = MockLLM(delay_s=0.8)

    st.subheader(t("h_run"))
    if mode == "mock":
        st.warning(t("mock_banner"))
    if cfg.stress_test:
        st.warning(t("stress_banner"))
    states = {k: ("idle", "") for k in ("research", "copywriter", "guardrail", "judge")}
    cards = st.empty()
    render_cards(cards, states)
    log = st.container()
    plan: GTMPlan | None = None
    prev_record: RoundRecord | None = None
    last_ads: AdSet | None = None

    for ev in run_pipeline(product, client, cfg):
        ev: Event
        if ev.stage == "input":
            event(log, "warn", t("injection"), ev.data)
        elif ev.status == "retry":
            event(log, "info", t("schema_retry", r=ev.round, stage=ev.stage), pre=str(ev.data))
        elif ev.stage == "research":
            states["research"] = ("running", t("research_running")) if ev.status == "start" else \
                ("done", t("research_done", m=len(ev.data.target_markets), a=len(ev.data.audiences)))
            if ev.status == "end":
                event(log, "ok", t("research_log", pos=ev.data.positioning))
        elif ev.stage in ("copywriter", "rewrite"):
            if ev.status == "start":
                states["copywriter"] = ("rewrite" if ev.stage == "rewrite" else "running",
                                        t("draft_running", r=ev.round))
                if ev.stage == "rewrite":
                    event(log, "warn", t("rewrite_log", r=ev.round), ev.data)
            else:
                states["copywriter"] = ("done", t("draft_done", r=ev.round, n=len(ev.data.variants)))
                with log.expander(t("draft_expander", r=ev.round), expanded=False):
                    render_ads(ev.data, product.name)
                last_ads = ev.data
                render_preview(preview, last_ads, product.name, t("pv_review", r=ev.round), "running")
        elif ev.stage == "guardrail":
            if ev.status == "start":
                states["guardrail"] = ("running", t("guard_running", r=ev.round))
                states["judge"] = ("idle", "")
            elif ev.data.blocked:
                states["guardrail"] = ("blocked", t("guard_blocked", r=ev.round, n=len(ev.data.blocking)))
                render_preview(preview, last_ads, product.name, t("pv_blocked", r=ev.round), "blocked")
                box = log.container(border=True)
                event(box, "bad", t("guard_blocked_log", r=ev.round, n=len(ev.data.blocking)))
                box.dataframe(violations_df(ev.data.violations),
                              hide_index=True, use_container_width=True)
            else:
                states["guardrail"] = ("done", t("guard_ok", r=ev.round))
                event(log, "ok", t("guard_ok_log", r=ev.round))
        elif ev.stage == "judge":
            if ev.status == "start":
                states["judge"] = ("running", t("judge_running", r=ev.round))
            else:
                rec: RoundRecord = ev.data
                states["judge"] = ("done" if rec.passed else "blocked",
                                   t("judge_pass" if rec.passed else "judge_fail", r=ev.round))
                box = log.container(border=True)
                box.markdown(t("judge_log", r=ev.round, th=cfg.threshold))
                with box:
                    render_scores(rec, cfg.threshold, prev_record)
                    if rec.judge.rewrite_feedback and not rec.passed:
                        st.caption(t("judge_feedback", fb=rec.judge.rewrite_feedback))
                prev_record = rec
                render_preview(preview, last_ads, product.name,
                               t("pv_passed" if rec.passed else "pv_failed", r=ev.round),
                               "done" if rec.passed else "blocked")
        elif ev.stage == "done":
            plan = ev.data
            event(log, "ok" if plan.final_passed else "bad", t("done_pass") if plan.final_passed else t("done_fail"))
        elif ev.stage == "error":
            log.error(t("run_failed", msg=ev.message))
        render_cards(cards, states)

    if plan is not None:
        st.session_state["plan"] = plan.model_dump_json()


# ------------------------------------------------------------------ results
def results(plan: GTMPlan) -> None:
    st.subheader(t("h_plan"))
    if plan.final_passed:
        st.success(t("plan_pass", name=plan.product.name, n=len(plan.rounds)))
    else:
        st.error(t("plan_fail", name=plan.product.name, n=len(plan.rounds)))
    t_ads, t_review, t_research, t_dl, t_metrics = st.tabs(
        [t("tab_ads"), t("tab_review"), t("tab_research"), t("tab_download"), t("tab_metrics")])

    with t_ads:
        render_ads(plan.final_ads, plan.product.name)

    with t_review:
        st.caption(t("score_note"))
        st.dataframe(pd.DataFrame([
            {t("col_round"): r.round, **{dim(k): v for k, v in r.judge.as_dict().items()},
             t("col_blocking"): len(r.guardrail.blocking),
             t("col_result"): t("passed") if r.passed else t("sent_back")}
            for r in plan.rounds]), hide_index=True, use_container_width=True)
        prev = None
        for r in plan.rounds:
            with st.expander(t("round_title", r=r.round, res=t("passed") if r.passed else t("sent_back")),
                             expanded=not r.passed):
                render_scores(r, plan.meta.threshold, prev)
                j = r.judge
                st.markdown(f"- **{t('dim_short_brand')}**{t('colon')}{j.brand_consistency_reason}\n"
                            f"- **{t('dim_short_conv')}**{t('colon')}{j.conversion_potential_reason}\n"
                            f"- **{t('dim_short_comp')}**{t('colon')}{j.compliance_reason}")
                if r.guardrail.violations:
                    st.markdown(t("guard_findings"))
                    st.dataframe(violations_df(r.guardrail.violations), hide_index=True, use_container_width=True)
                if not r.passed:
                    st.markdown(t("why_back") + "\n" + "\n".join(f"- {x}" for x in r.reasons))
                    if j.rewrite_feedback:
                        st.info(t("feedback_to_writer", fb=j.rewrite_feedback))
                st.markdown(t("round_copy"))
                render_ads(r.ads, plan.product.name)
            prev = r

    with t_research:
        res = plan.research
        if plan.meta.audience_warnings:
            st.warning(t("audience_warn") + "\n" + "\n".join(f"- {w}" for w in plan.meta.audience_warnings))
        st.write(res.product_summary)
        c1, c2 = st.columns(2)
        with c1:
            st.markdown(f"**{t('r_markets')}**")
            for tm in res.target_markets:
                st.markdown(f"- **{tm.market}**{t('colon')}{tm.rationale}")
            st.markdown(f"**{t('r_selling')}**\n" + "\n".join(f"- {s}" for s in res.selling_points))
            st.markdown(f"**{t('r_positioning')}**\n\n{res.positioning}")
            st.markdown(f"**{t('r_tone')}**\n\n{res.tone_of_voice}")
        with c2:
            sep = t("list_sep")
            st.markdown(f"**{t('r_audiences')}**")
            for a in res.audiences:
                st.markdown(f"- **{a.name}**{t('colon')}{a.description} "
                            f"({t('r_interests')}{t('colon')}{sep.join(a.interests)})")
            st.markdown(f"**{t('r_campaign')}**\n- {t('r_objective')}{t('colon')}{res.campaign.objective}\n"
                        f"- {t('r_placements')}{t('colon')}{sep.join(res.campaign.placements)}\n"
                        f"- {t('r_testing')}{t('colon')}{res.campaign.testing_plan}")
            st.markdown(f"**{t('r_steps')}**\n" + "\n".join(f"{i}. {s}" for i, s in enumerate(res.launch_steps, 1)))
        if res.assumptions:
            st.caption(t("r_assumptions") + t("colon") + "; ".join(res.assumptions))

    with t_dl:
        slug = re.sub(r"[^A-Za-z0-9]+", "-", plan.product.sample_id or "product").strip("-") or "product"
        md = to_markdown(plan)
        c1, c2, c3 = st.columns(3)
        c1.download_button(t("dl_md"), md, f"gtm-plan-{slug}.md", "text/markdown",
                           use_container_width=True, on_click="ignore",
                           icon=":material/download:")
        c2.download_button(t("dl_json"), to_json(plan), f"gtm-plan-{slug}.json",
                           "application/json", use_container_width=True, on_click="ignore",
                           icon=":material/download:")
        c3.download_button(t("dl_csv"), to_csv(plan).encode("utf-8"), f"gtm-ads-{slug}.csv",
                           "text/csv", use_container_width=True, on_click="ignore",
                           icon=":material/download:")
        with st.expander(t("preview_md")):
            st.markdown(md)

    with t_metrics:
        s = summarise_calls(plan)
        st.caption(t("metrics_note") + (t("metrics_mock") if plan.meta.mode == "mock" else ""))
        c = st.columns(4)
        c[0].metric(t("m_calls"), s["llm_calls"])
        c[1].metric(t("m_retries"), s["invalid_outputs_retried"])
        c[2].metric(t("m_tokens"), f"{s['prompt_tokens']} + {s['completion_tokens']}")
        c[3].metric(t("m_time"), s["wall_time_s"])
        st.dataframe(pd.DataFrame([c.model_dump() for c in plan.meta.calls]),
                     hide_index=True, use_container_width=True)
        st.caption(t("m_footer", mode=plan.meta.mode, model=plan.meta.model, n=s["cached_calls"]))


# ------------------------------------------------------------------ page
def main() -> None:
    mode, cfg, use_cache = sidebar()
    st.html(CSS)
    st.html(f'<div class="ga-top"><div class="ga-logo">G</div><div><div class="ga-name">GTM Ads Agent</div>'
            f'<div class="ga-crumb">{esc(t("crumb_root"))} &rsaquo; <b>{esc(t("crumb_new"))}</b></div></div>'
            f'<span class="ga-mode {mode}">{esc(t("chip_" + mode))}</span></div>')
    work, side = st.columns([1.9, 1], gap="medium")
    with side:
        with st.container(border=True, key="card_preview"):
            st.html(f'<div class="ga-preview-anchor"></div><div class="ga-card-h">{esc(t("pv_title"))}</div>'
                    f'<div class="ga-card-sub">{esc(t("pv_sub"))}</div>')
            preview = st.empty()
    with work:
        with st.container(border=True, key="card_input"):
            st.caption(t("tagline"))
            product = product_input()
            go = st.button(t("go"), type="primary", disabled=product is None)
        if go and product is not None:
            st.session_state.pop("plan", None)
            with st.container(border=True, key="card_run"):
                run(product, mode, cfg, use_cache, preview)
        plan = GTMPlan.model_validate_json(st.session_state["plan"]) if st.session_state.get("plan") else None
        if plan is not None:
            with st.container(border=True, key="card_plan"):
                results(plan)
        st.caption(t("footer"))
    if plan is not None:
        render_preview(preview, plan.final_ads, plan.product.name,
                       t("pv_final" if plan.final_passed else "pv_final_fail"),
                       "done" if plan.final_passed else "blocked")
    else:
        render_preview(preview, None)


main()
