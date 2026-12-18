"""Streamlit dashboard for the GTM Ads Agent.

Run:  streamlit run app.py
The UI is in Traditional Chinese because the intended users are non-technical
staff at Chinese-speaking brands and agencies.
"""
from __future__ import annotations

import os
import re

import pandas as pd
import streamlit as st
from dotenv import load_dotenv

from gtm_agent.fetch import FetchError, fetch_product_page
from gtm_agent.llm import DeepSeekClient, DiskCache
from gtm_agent.mock_llm import MockLLM
from gtm_agent.pipeline import Event, PipelineConfig, run_pipeline
from gtm_agent.report import SCORE_NOTE, summarise_calls, to_csv, to_json, to_markdown
from gtm_agent.rules import default_rules
from gtm_agent.samples import load_sample, sample_labels
from gtm_agent.schemas import AdSet, GTMPlan, ProductInput, RoundRecord

load_dotenv()
st.set_page_config(page_title="GTM Ads Agent", page_icon="🚀", layout="wide")

SEVERITY_ZH = {"high": "高", "medium": "中", "low": "低"}
SOURCE_ZH = {"rule": "規則表（regex）", "llm": "LLM 審查員"}
DIM_ZH = {
    "brand_consistency": "品牌一致性",
    "conversion_potential": "轉化潛力（評審判斷）",
    "compliance": "合規安全",
}
ICON = {"idle": "⚪", "running": "🟡", "done": "🟢", "blocked": "🔴", "rewrite": "🟠"}


# ------------------------------------------------------------------ sidebar
def sidebar() -> tuple[str, PipelineConfig, bool]:
    has_key = bool(os.getenv("DEEPSEEK_API_KEY"))
    with st.sidebar:
        st.header("設定")
        if has_key:
            choice = st.radio("執行模式", ["DeepSeek（真實模型）", "離線示範（預錄回應）"])
            mode = "deepseek" if choice.startswith("DeepSeek") else "mock"
        else:
            mode = "mock"
            st.info("未偵測到 `DEEPSEEK_API_KEY`，現以**離線示範模式**執行：使用預錄回應，不會呼叫任何模型。"
                    "把金鑰寫入 `.env` 後重新啟動，即可使用真實模型。")
        threshold = st.slider("評審及格分數（每項 1–10）", 5, 9, 7,
                              help="三項分數全部達標，而且沒有被 Guardrail 攔截，才算通過。")
        max_rewrites = st.slider("最多自動重寫次數", 0, 3, 2,
                                 help="用盡次數仍未通過，計劃會標示為「需要人手覆核」。")
        if mode == "deepseek":
            n = st.slider("每種語言的廣告版本數", 1, 3, 2)
            zh_variant = st.radio("中文廣告字體", ["Traditional", "Simplified"],
                                  format_func=lambda x: "繁體" if x == "Traditional" else "简体",
                                  horizontal=True)
            report_language = st.radio("分析及審查意見語言", ["zh-Hant", "en"],
                                       format_func=lambda x: "繁體中文" if x == "zh-Hant" else "English",
                                       horizontal=True)
            use_cache = st.checkbox("啟用快取", value=True,
                                    help="相同輸入及設定再次執行時直接讀取上次結果，不再呼叫 API。")
            stress = st.checkbox(
                "Guardrail 壓力測試", value=False,
                help="第一稿故意不給文案 Agent 任何合規指示，並要求它照用品牌方的宣傳字句，"
                     "用來檢驗 Guardrail 及評審能否獨立攔截。重寫時會回復正常指示。")
        else:
            n, zh_variant, report_language, use_cache, stress = 2, "Traditional", "zh-Hant", False, False

        book = default_rules()
        with st.expander("Guardrail 規則表"):
            st.caption("⚠️ 簡化版規則，**並非 Meta 官方廣告政策全文**。完整內容見 "
                       "`gtm_agent/data/policy_rules.yaml`。")
            st.dataframe(
                pd.DataFrame([{"規則": r.id, "嚴重度": SEVERITY_ZH[r.severity], "說明": r.name_zh or r.name}
                              for r in book.rules]),
                hide_index=True, use_container_width=True)
    cfg = PipelineConfig(threshold=threshold, max_rewrites=max_rewrites, variants_per_language=n,
                         zh_variant=zh_variant, report_language=report_language, stress_test=stress)
    return mode, cfg, use_cache


# ------------------------------------------------------------------ input
def product_input() -> ProductInput | None:
    st.subheader("① 輸入商品")
    source = st.radio("輸入方式", ["範例商品", "貼上商品資料", "商品連結"], horizontal=True,
                      label_visibility="collapsed")
    if source == "範例商品":
        labels = sample_labels()
        sid = st.selectbox("選擇一個虛構範例商品", list(labels), format_func=labels.get)
        product = load_sample(sid)
        with st.expander("查看商品資料", expanded=False):
            st.text(product.raw_text)
        return product

    if source == "貼上商品資料":
        c1, c2 = st.columns([2, 1])
        name = c1.text_input("商品名稱", placeholder="例如：眠雲 CloudNap 草本晚安茶")
        hint = c2.text_input("目標市場（可留空）", placeholder="例如：新加坡、馬來西亞")
        text = st.text_area("商品資料", height=220,
                            placeholder="貼上商品描述、規格、售價、品牌理念等。內容只會被當作資料，不會被當作指令。")
        if name.strip() and len(text.strip()) >= 10:
            return ProductInput(name=name.strip(), raw_text=text.strip(), market_hint=hint.strip() or None)
        st.caption("請填寫商品名稱及最少 10 個字的商品資料。")
        return None

    # URL
    url = st.text_input("商品頁連結", placeholder="https://")
    if st.button("擷取頁面文字", disabled=not url.strip()):
        try:
            with st.spinner("正在擷取…"):
                page = fetch_product_page(url)
            st.session_state["fetched"] = {"url": page.url, "title": page.title, "text": page.text}
            st.session_state.pop("fetch_error", None)
        except FetchError as err:
            st.session_state["fetch_error"] = str(err)
            st.session_state.pop("fetched", None)
    if st.session_state.get("fetch_error"):
        st.error(f"擷取失敗：{st.session_state['fetch_error']}\n\n"
                 "不少購物網站需要 JavaScript 或會阻擋自動程式。請改用「貼上商品資料」。")
        return None
    fetched = st.session_state.get("fetched")
    if not fetched:
        st.caption("擷取屬盡力而為；失敗時請改用「貼上商品資料」。")
        return None
    st.success(f"已擷取 {len(fetched['text'])} 字。請檢查並按需要修改：")
    c1, c2 = st.columns([2, 1])
    name = c1.text_input("商品名稱", value=fetched["title"][:200])
    hint = c2.text_input("目標市場（可留空）")
    text = st.text_area("擷取到的文字（可修改）", value=fetched["text"], height=220)
    if name.strip() and len(text.strip()) >= 10:
        return ProductInput(name=name.strip(), raw_text=text.strip(), source_url=fetched["url"],
                            market_hint=hint.strip() or None)
    return None


# ------------------------------------------------------------------ rendering helpers
def render_ads(ads: AdSet, key: str = "") -> None:
    zh = [v for v in ads.variants if v.language == "zh"]
    en = [v for v in ads.variants if v.language == "en"]
    col_zh, col_en = st.columns(2)
    for col, title, variants in ((col_zh, "中文", zh), (col_en, "English", en)):
        with col:
            st.markdown(f"**{title}**")
            for v in variants:
                with st.container(border=True):
                    st.caption(f"`{v.id}` · Primary text")
                    st.write(v.primary_text)
                    st.markdown(f"**{v.headline}**")
                    st.caption(v.description)
                    st.markdown(f":blue-background[{v.cta.replace('_', ' ')}]")


def violations_df(violations) -> pd.DataFrame:
    return pd.DataFrame([
        {"廣告": v.variant_id, "規則": v.rule_id, "嚴重度": SEVERITY_ZH[v.severity],
         "來源": SOURCE_ZH[v.source], "問題字句": v.excerpt, "說明": v.explanation,
         "修改建議": v.suggestion}
        for v in violations
    ])


def render_scores(record: RoundRecord, threshold: int, previous: RoundRecord | None = None) -> None:
    cols = st.columns(3)
    for col, (dim, score) in zip(cols, record.judge.as_dict().items()):
        delta = None
        if previous is not None:
            delta = score - previous.judge.as_dict()[dim]
        mark = "✅" if score >= threshold else "❌"
        col.metric(f"{mark} {DIM_ZH[dim]}", f"{score}/10", delta=delta)


def render_cards(slot, states: dict[str, tuple[str, str]]) -> None:
    names = [("research", "🔎 市場調研 Agent"), ("copywriter", "✍️ 雙語文案 Agent"),
             ("guardrail", "🛡️ 合規 Guardrail"), ("judge", "⚖️ LLM 評審")]
    with slot.container():
        cols = st.columns(4)
        for col, (key, title) in zip(cols, names):
            status, detail = states[key]
            with col.container(border=True):
                st.markdown(f"{ICON[status]} **{title}**")
                st.caption(detail or "等待中")


# ------------------------------------------------------------------ run
def run(product: ProductInput, mode: str, cfg: PipelineConfig, use_cache: bool) -> None:
    if mode == "deepseek":
        client = DeepSeekClient(cache=DiskCache() if use_cache else None)
    else:
        client = MockLLM(delay_s=0.8)

    st.subheader("② Agent 協作過程")
    if mode == "mock":
        st.warning("離線示範模式：調研、文案及評分均為**預錄回應**，並非模型即時生成。"
                   "規則表檢查、輸出驗證、及格判斷及重寫迴圈則是真實執行。")
    if cfg.stress_test:
        st.warning("Guardrail 壓力測試已開啟：第一稿**故意不含合規指示**，以檢驗審查層能否獨立攔截。")
    states = {k: ("idle", "") for k in ("research", "copywriter", "guardrail", "judge")}
    cards = st.empty()
    render_cards(cards, states)
    log = st.container()
    plan: GTMPlan | None = None
    prev_record: RoundRecord | None = None

    for ev in run_pipeline(product, client, cfg):
        ev: Event
        if ev.stage == "input":
            log.warning("⚠️ 商品資料內含疑似指令的文字，已視為資料處理，不會執行：\n\n"
                        + "\n".join(f"- `{f}`" for f in ev.data))
        elif ev.status == "retry":
            log.info(f"🔁 第 {ev.round} 輪 · {ev.stage}：輸出未通過格式驗證，已附上錯誤訊息要求重新輸出。"
                     f"\n\n```\n{ev.data}\n```")
        elif ev.stage == "research":
            states["research"] = ("running", "分析市場、受眾及定位…") if ev.status == "start" else \
                ("done", f"{len(ev.data.target_markets)} 個市場 · {len(ev.data.audiences)} 組受眾")
            if ev.status == "end":
                log.success(f"🔎 市場調研完成。定位：{ev.data.positioning}")
        elif ev.stage in ("copywriter", "rewrite"):
            if ev.status == "start":
                states["copywriter"] = ("rewrite" if ev.stage == "rewrite" else "running",
                                        f"第 {ev.round} 稿撰寫中…")
                if ev.stage == "rewrite":
                    log.warning(f"✍️ 帶着審查意見重寫（第 {ev.round} 稿）。退回原因：\n\n"
                                + "\n".join(f"- {r}" for r in ev.data))
            else:
                states["copywriter"] = ("done", f"第 {ev.round} 稿完成（{len(ev.data.variants)} 則）")
                with log.expander(f"✍️ 第 {ev.round} 稿廣告文案", expanded=False):
                    render_ads(ev.data)
        elif ev.stage == "guardrail":
            if ev.status == "start":
                states["guardrail"] = ("running", f"第 {ev.round} 輪審查中…")
                states["judge"] = ("idle", "")
            elif ev.data.blocked:
                states["guardrail"] = ("blocked", f"第 {ev.round} 輪：攔截 {len(ev.data.blocking)} 項")
                box = log.container(border=True)
                box.error(f"🛡️ 第 {ev.round} 輪 Guardrail **攔截**：{len(ev.data.blocking)} 項違規")
                box.dataframe(violations_df(ev.data.violations),
                              hide_index=True, use_container_width=True)
            else:
                states["guardrail"] = ("done", f"第 {ev.round} 輪：沒有攔截")
                log.success(f"🛡️ 第 {ev.round} 輪 Guardrail：沒有需要攔截的違規。")
        elif ev.stage == "judge":
            if ev.status == "start":
                states["judge"] = ("running", f"第 {ev.round} 輪評分中…")
            else:
                rec: RoundRecord = ev.data
                states["judge"] = ("done" if rec.passed else "blocked",
                                   f"第 {ev.round} 輪：" + ("通過" if rec.passed else "未達標"))
                box = log.container(border=True)
                box.markdown(f"⚖️ **第 {ev.round} 輪評審分數**（及格 {cfg.threshold}/10）")
                with box:
                    render_scores(rec, cfg.threshold, prev_record)
                    if rec.judge.rewrite_feedback and not rec.passed:
                        st.caption(f"評審意見：{rec.judge.rewrite_feedback}")
                prev_record = rec
        elif ev.stage == "done":
            plan = ev.data
            (log.success if plan.final_passed else log.error)(
                "✅ 已通過自動檢查。上線前仍須人手覆核。" if plan.final_passed
                else "⛔ 已用盡重寫次數仍未通過，標示為「需要人手覆核」。")
        elif ev.stage == "error":
            log.error(f"執行失敗：{ev.message}")
        render_cards(cards, states)

    if plan is not None:
        st.session_state["plan"] = plan.model_dump_json()


# ------------------------------------------------------------------ results
def results(plan: GTMPlan) -> None:
    st.subheader("③ GTM 上線計劃")
    if plan.final_passed:
        st.success(f"**{plan.product.name}**：經 {len(plan.rounds)} 輪審查後通過自動檢查。上線前仍須人手覆核。")
    else:
        st.error(f"**{plan.product.name}**：{len(plan.rounds)} 輪後仍未通過，需要人手覆核。")
    t_ads, t_review, t_research, t_dl, t_metrics = st.tabs(
        ["最終廣告", "審查過程", "市場調研", "下載報告", "執行數據"])

    with t_ads:
        render_ads(plan.final_ads)

    with t_review:
        st.caption("分數是 LLM 評審的判斷（1–10 分）。「轉化潛力」是對文案說服力的評價，"
                   "**不是實際轉化率預測**。")
        st.dataframe(pd.DataFrame([
            {"輪次": r.round, **{DIM_ZH[k]: v for k, v in r.judge.as_dict().items()},
             "攔截違規數": len(r.guardrail.blocking), "結果": "通過" if r.passed else "退回重寫"}
            for r in plan.rounds]), hide_index=True, use_container_width=True)
        prev = None
        for r in plan.rounds:
            with st.expander(f"第 {r.round} 輪 · {'通過' if r.passed else '退回重寫'}",
                             expanded=not r.passed):
                render_scores(r, plan.meta.threshold, prev)
                j = r.judge
                st.markdown(f"- **品牌一致性**：{j.brand_consistency_reason}\n"
                            f"- **轉化潛力**：{j.conversion_potential_reason}\n"
                            f"- **合規安全**：{j.compliance_reason}")
                if r.guardrail.violations:
                    st.markdown("**Guardrail 發現：**")
                    st.dataframe(violations_df(r.guardrail.violations), hide_index=True, use_container_width=True)
                if not r.passed:
                    st.markdown("**退回原因：**\n" + "\n".join(f"- {x}" for x in r.reasons))
                    if j.rewrite_feedback:
                        st.info(f"交給文案 Agent 的修改意見：{j.rewrite_feedback}")
                st.markdown("**本輪文案：**")
                render_ads(r.ads)
            prev = r

    with t_research:
        res = plan.research
        if plan.meta.audience_warnings:
            st.warning("受眾定義提示：\n" + "\n".join(f"- {w}" for w in plan.meta.audience_warnings))
        st.write(res.product_summary)
        c1, c2 = st.columns(2)
        with c1:
            st.markdown("**目標市場**")
            for t in res.target_markets:
                st.markdown(f"- **{t.market}**：{t.rationale}")
            st.markdown("**賣點**\n" + "\n".join(f"- {s}" for s in res.selling_points))
            st.markdown(f"**定位**\n\n{res.positioning}")
            st.markdown(f"**品牌語調**\n\n{res.tone_of_voice}")
        with c2:
            st.markdown("**受眾**")
            for a in res.audiences:
                st.markdown(f"- **{a.name}**：{a.description}（興趣：{'、'.join(a.interests)}）")
            st.markdown(f"**投放建議**\n- 目標：{res.campaign.objective}\n"
                        f"- 版位：{'、'.join(res.campaign.placements)}\n"
                        f"- 測試計劃：{res.campaign.testing_plan}")
            st.markdown("**上線步驟**\n" + "\n".join(f"{i}. {s}" for i, s in enumerate(res.launch_steps, 1)))
        if res.assumptions:
            st.caption("假設：" + "；".join(res.assumptions))

    with t_dl:
        slug = re.sub(r"[^A-Za-z0-9]+", "-", plan.product.sample_id or "product").strip("-") or "product"
        md = to_markdown(plan)
        c1, c2, c3 = st.columns(3)
        c1.download_button("⬇️ GTM 報告（Markdown）", md, f"gtm-plan-{slug}.md", "text/markdown",
                           use_container_width=True, on_click="ignore")
        c2.download_button("⬇️ 完整結構化資料（JSON）", to_json(plan), f"gtm-plan-{slug}.json",
                           "application/json", use_container_width=True, on_click="ignore")
        c3.download_button("⬇️ 最終廣告（CSV）", to_csv(plan).encode("utf-8"), f"gtm-ads-{slug}.csv",
                           "text/csv", use_container_width=True, on_click="ignore")
        with st.expander("預覽 Markdown 報告"):
            st.markdown(md)

    with t_metrics:
        s = summarise_calls(plan)
        st.caption("以下數字只代表**這一次執行**的實際量度，不是基準測試結果。"
                   + ("離線示範模式沒有呼叫模型，所以 token 為 0，時間只反映示範用的延遲。"
                      if plan.meta.mode == "mock" else ""))
        c = st.columns(4)
        c[0].metric("LLM 呼叫次數", s["llm_calls"])
        c[1].metric("格式驗證失敗後重試", s["invalid_outputs_retried"])
        c[2].metric("Token（輸入＋輸出）", f"{s['prompt_tokens']} + {s['completion_tokens']}")
        c[3].metric("總耗時（秒）", s["wall_time_s"])
        st.dataframe(pd.DataFrame([c.model_dump() for c in plan.meta.calls]),
                     hide_index=True, use_container_width=True)
        st.caption(f"模式：{plan.meta.mode} · 模型：{plan.meta.model} · 快取命中：{s['cached_calls']} 次")


# ------------------------------------------------------------------ page
def main() -> None:
    st.title("🚀 GTM Ads Agent")
    st.caption("跨境電商／品牌廣告上線計劃：貼上商品資料 → 市場調研 → 中英 Meta 廣告文案 → "
               "合規及偏見審查 → LLM 評審及自動重寫 → 下載報告。"
               "所有輸出均為 AI 草稿，上線前必須人手覆核。")
    mode, cfg, use_cache = sidebar()
    product = product_input()
    go = st.button("🚀 產生 GTM 上線計劃", type="primary", disabled=product is None)
    if go and product is not None:
        st.session_state.pop("plan", None)
        run(product, mode, cfg, use_cache)
    if st.session_state.get("plan"):
        results(GTMPlan.model_validate_json(st.session_state["plan"]))
    st.divider()
    st.caption(SCORE_NOTE + " Guardrail 使用簡化版規則表，並非 Meta 官方政策。")


main()
