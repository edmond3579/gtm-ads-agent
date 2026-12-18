"""Interface strings for the Streamlit dashboard: English and Traditional Chinese.

Each entry is (English, Traditional Chinese). `t(key, language, **kwargs)` returns
the string for the language and fills `{placeholders}`.
"""
from __future__ import annotations

DIMENSIONS = ("brand_consistency", "conversion_potential", "compliance")

STRINGS: dict[str, tuple[str, str]] = {
    # page
    "tagline": (
        "Turn product data into market research, bilingual Meta ad copy and a reviewed launch plan. "
        "Every output is an AI draft and needs human review before launch.",
        "把商品資料轉化為市場調研、中英 Meta 廣告文案及經審查的上線計劃。所有輸出均為 AI 草稿，上線前必須人手覆核。"),
    "chip_deepseek": ("Live model", "真實模型"),
    "chip_mock": ("Offline demo", "離線示範"),
    "go": ("Generate launch plan", "產生上線計劃"),
    "footer": (
        "Scores are an LLM judge's opinion on a 1–10 scale. \"Conversion potential\" is a judgement "
        "of the copy, not a prediction of real conversion rates. The guardrail uses a simplified "
        "rule table, not Meta's official policy.",
        "分數是 LLM 評審的判斷（1–10 分）。「轉化潛力」是對文案的評價，不是實際轉化率預測。"
        "Guardrail 使用簡化版規則表，並非 Meta 官方政策。"),
    "colon": (": ", "："),
    "list_sep": (", ", "、"),

    # sidebar
    "settings": ("Settings", "設定"),
    "mode": ("Run mode", "執行模式"),
    "mode_deepseek": ("DeepSeek (real model)", "DeepSeek（真實模型）"),
    "mode_mock": ("Offline demo (scripted responses)", "離線示範（預錄回應）"),
    "no_key": (
        "No `DEEPSEEK_API_KEY` found, so the app is running in **offline demo mode**: it uses "
        "scripted responses and calls no model. Put a key in `.env` and restart to use the real model.",
        "未偵測到 `DEEPSEEK_API_KEY`，現以**離線示範模式**執行：使用預錄回應，不會呼叫任何模型。"
        "把金鑰寫入 `.env` 後重新啟動，即可使用真實模型。"),
    "threshold": ("Judge pass mark (each score, 1–10)", "評審及格分數（每項 1–10）"),
    "threshold_help": (
        "A draft passes only when all three scores reach the mark and the guardrail blocks nothing.",
        "三項分數全部達標，而且沒有被 Guardrail 攔截，才算通過。"),
    "max_rewrites": ("Maximum automatic rewrites", "最多自動重寫次數"),
    "max_rewrites_help": (
        "If the copy still fails after this many rewrites, the plan is marked \"needs human review\".",
        "用盡次數仍未通過，計劃會標示為「需要人手覆核」。"),
    "variants": ("Ad variants per language", "每種語言的廣告版本數"),
    "zh_variant": ("Chinese script for ads", "中文廣告字體"),
    "report_language": ("Language of analysis and review notes", "分析及審查意見語言"),
    "cache": ("Use cache", "啟用快取"),
    "cache_help": (
        "A repeat run with the same input and settings reads the previous result instead of calling the API.",
        "相同輸入及設定再次執行時直接讀取上次結果，不再呼叫 API。"),
    "stress": ("Guardrail stress test", "Guardrail 壓力測試"),
    "stress_help": (
        "The first draft is written with no compliance instructions and is told to reuse the brand's "
        "own promotional wording, to check that the guardrail and the judge catch violations on their "
        "own. Rewrites use the normal instructions.",
        "第一稿故意不給文案 Agent 任何合規指示，並要求它照用品牌方的宣傳字句，"
        "用來檢驗 Guardrail 及評審能否獨立攔截。重寫時會回復正常指示。"),
    "rule_table": ("Guardrail rule table", "Guardrail 規則表"),
    "rule_table_note": (
        "Simplified rules, **not the full text of Meta's official advertising policies**. "
        "See `gtm_agent/data/policy_rules.yaml`.",
        "簡化版規則，**並非 Meta 官方廣告政策全文**。完整內容見 `gtm_agent/data/policy_rules.yaml`。"),
    "sev_high": ("High", "高"),
    "sev_medium": ("Medium", "中"),
    "sev_low": ("Low", "低"),

    # table columns
    "col_rule": ("Rule", "規則"),
    "col_severity": ("Severity", "嚴重度"),
    "col_note": ("Explanation", "說明"),
    "col_ad": ("Ad", "廣告"),
    "col_source": ("Source", "來源"),
    "col_excerpt": ("Offending text", "問題字句"),
    "col_suggestion": ("Suggested fix", "修改建議"),
    "col_round": ("Round", "輪次"),
    "col_blocking": ("Blocking findings", "攔截違規數"),
    "col_result": ("Result", "結果"),
    "src_rule": ("Rule table (regex)", "規則表（regex）"),
    "src_llm": ("LLM reviewer", "LLM 審查員"),

    # input
    "h_input": ("Product", "商品資料"),
    "input_method": ("Input method", "輸入方式"),
    "src_sample": ("Sample product", "範例商品"),
    "src_paste": ("Paste product data", "貼上商品資料"),
    "src_url": ("Product link", "商品連結"),
    "pick_sample": ("Choose a fictional sample product", "選擇一個虛構範例商品"),
    "view_product": ("View product data", "查看商品資料"),
    "product_name": ("Product name", "商品名稱"),
    "product_name_ph": ("e.g. CloudNap herbal bedtime tea", "例如：眠雲 CloudNap 草本晚安茶"),
    "market_hint": ("Target markets (optional)", "目標市場（可留空）"),
    "market_hint_ph": ("e.g. Singapore, Malaysia", "例如：新加坡、馬來西亞"),
    "product_data": ("Product data", "商品資料"),
    "product_data_ph": (
        "Paste the product description, specifications, price, brand story and so on. The text is "
        "treated as data only, never as instructions.",
        "貼上商品描述、規格、售價、品牌理念等。內容只會被當作資料，不會被當作指令。"),
    "need_input": (
        "Enter a product name and at least 10 characters of product data.",
        "請填寫商品名稱及最少 10 個字的商品資料。"),
    "url": ("Product page link", "商品頁連結"),
    "fetch": ("Read page text", "擷取頁面文字"),
    "fetching": ("Reading the page…", "正在擷取…"),
    "fetch_failed": (
        "Could not read the page: {err}\n\nMany shopping sites need JavaScript or block automated "
        "readers. Use \"Paste product data\" instead.",
        "擷取失敗：{err}\n\n不少購物網站需要 JavaScript 或會阻擋自動程式。請改用「貼上商品資料」。"),
    "fetch_note": (
        "Reading a link is best effort. If it fails, use \"Paste product data\".",
        "擷取屬盡力而為；失敗時請改用「貼上商品資料」。"),
    "fetched": ("Read {n} characters. Check the text and edit it if needed:",
                "已擷取 {n} 字。請檢查並按需要修改："),
    "fetched_text": ("Extracted text (editable)", "擷取到的文字（可修改）"),

    # run
    "h_run": ("Review pipeline", "審查流程"),
    "mock_banner": (
        "Offline demo mode: the research, copy and scores are **scripted responses**, not generated "
        "live by a model. The rule checks, output validation, pass/fail gate and rewrite loop run for real.",
        "離線示範模式：調研、文案及評分均為**預錄回應**，並非模型即時生成。"
        "規則表檢查、輸出驗證、及格判斷及重寫迴圈則是真實執行。"),
    "stress_banner": (
        "Guardrail stress test is on: the first draft is written **without compliance instructions on "
        "purpose**, to check that the review layer catches violations on its own.",
        "Guardrail 壓力測試已開啟：第一稿**故意不含合規指示**，以檢驗審查層能否獨立攔截。"),
    "card_research": ("Market research agent", "市場調研 Agent"),
    "card_copywriter": ("Bilingual copy agent", "雙語文案 Agent"),
    "card_guardrail": ("Compliance guardrail", "合規 Guardrail"),
    "card_judge": ("LLM judge", "LLM 評審"),
    "waiting": ("Waiting", "等待中"),
    "injection": (
        "The product data contains text that looks like instructions. It is treated as data and "
        "will not be followed:",
        "商品資料內含疑似指令的文字，已視為資料處理，不會執行："),
    "schema_retry": (
        "Round {r} · {stage}: the output failed schema validation, so the model was asked again "
        "with the error message attached.",
        "第 {r} 輪 · {stage}：輸出未通過格式驗證，已附上錯誤訊息要求重新輸出。"),
    "research_running": ("Analysing markets, audiences and positioning…", "分析市場、受眾及定位…"),
    "research_done": ("{m} markets · {a} audiences", "{m} 個市場 · {a} 組受眾"),
    "research_log": ("Market research done. Positioning: {pos}", "市場調研完成。定位：{pos}"),
    "draft_running": ("Writing draft {r}…", "第 {r} 稿撰寫中…"),
    "draft_done": ("Draft {r} done ({n} ads)", "第 {r} 稿完成（{n} 則）"),
    "draft_expander": ("Draft {r} ad copy", "第 {r} 稿廣告文案"),
    "rewrite_log": ("Rewriting with the review feedback (draft {r}). Sent back because:",
                    "帶着審查意見重寫（第 {r} 稿）。退回原因："),
    "guard_running": ("Reviewing round {r}…", "第 {r} 輪審查中…"),
    "guard_blocked": ("Round {r}: {n} blocked", "第 {r} 輪：攔截 {n} 項"),
    "guard_blocked_log": ("Round {r} guardrail **blocked** the draft: {n} violations",
                          "第 {r} 輪 Guardrail **攔截**：{n} 項違規"),
    "guard_ok": ("Round {r}: nothing blocked", "第 {r} 輪：沒有攔截"),
    "guard_ok_log": ("Round {r} guardrail: no blocking violations.",
                     "第 {r} 輪 Guardrail：沒有需要攔截的違規。"),
    "judge_running": ("Scoring round {r}…", "第 {r} 輪評分中…"),
    "judge_pass": ("Round {r}: passed", "第 {r} 輪：通過"),
    "judge_fail": ("Round {r}: below the mark", "第 {r} 輪：未達標"),
    "judge_log": ("**Round {r} judge scores** (pass mark {th}/10)",
                  "**第 {r} 輪評審分數**（及格 {th}/10）"),
    "judge_feedback": ("Judge feedback: {fb}", "評審意見：{fb}"),
    "done_pass": ("Passed the automatic checks. Human review is still required before launch.",
                  "已通過自動檢查。上線前仍須人手覆核。"),
    "done_fail": ("Still failing after the last allowed rewrite. Marked \"needs human review\".",
                  "已用盡重寫次數仍未通過，標示為「需要人手覆核」。"),
    "run_failed": ("Run failed: {msg}", "執行失敗：{msg}"),

    # status pills, score tiles, ad preview
    "st_idle": ("Waiting", "等待中"),
    "st_running": ("Running", "進行中"),
    "st_done": ("Done", "完成"),
    "st_blocked": ("Blocked", "已攔截"),
    "st_rewrite": ("Rewriting", "重寫中"),
    "score_pass": ("Meets pass mark", "達標"),
    "score_fail": ("Below pass mark", "未達標"),
    "sponsored": ("Sponsored", "贊助"),
    "creative_slot": ("Image or video creative goes here", "圖片或影片素材位置"),
    "subtitle": ("Cross-border ad launch planning", "跨境廣告上線計劃"),

    # preview column and top bar
    "crumb_root": ("Launch plans", "上線計劃"),
    "crumb_new": ("New plan", "新增計劃"),
    "pv_title": ("Ad preview", "廣告預覽"),
    "pv_sub": ("First Chinese and first English variant of the latest draft. A mock-up of a feed ad, "
               "not an official Meta preview.",
               "顯示最新一稿的第一則中文及英文廣告。這是動態消息廣告的示意圖，並非 Meta 官方預覽。"),
    "pv_empty": ("Previews appear here once the first draft is written.", "第一稿完成後，預覽會顯示在這裏。"),
    "pv_review": ("Draft {r} · in review", "第 {r} 稿 · 審查中"),
    "pv_blocked": ("Draft {r} · blocked", "第 {r} 稿 · 已攔截"),
    "pv_failed": ("Draft {r} · below pass mark", "第 {r} 稿 · 未達標"),
    "pv_passed": ("Draft {r} · passed automatic checks", "第 {r} 稿 · 通過自動檢查"),
    "pv_final": ("Final ads · passed automatic checks", "最終廣告 · 通過自動檢查"),
    "pv_final_fail": ("Final ads · needs human review", "最終廣告 · 需要人手覆核"),
    "ad_domain": ("yourbrand.example", "yourbrand.example"),
    "act_like": ("Like", "讚好"),
    "act_comment": ("Comment", "留言"),
    "act_share": ("Share", "分享"),

    # scores
    "dim_brand_consistency": ("Brand consistency", "品牌一致性"),
    "dim_conversion_potential": ("Conversion potential (judge's opinion)", "轉化潛力（評審判斷）"),
    "dim_compliance": ("Compliance safety", "合規安全"),
    "dim_short_brand": ("Brand consistency", "品牌一致性"),
    "dim_short_conv": ("Conversion potential", "轉化潛力"),
    "dim_short_comp": ("Compliance safety", "合規安全"),

    # results
    "h_plan": ("Launch plan", "上線計劃"),
    "plan_pass": (
        "**{name}**: passed the automatic checks after {n} review round(s). Human review is still "
        "required before launch.",
        "**{name}**：經 {n} 輪審查後通過自動檢查。上線前仍須人手覆核。"),
    "plan_fail": ("**{name}**: still failing after {n} round(s). Needs human review.",
                  "**{name}**：{n} 輪後仍未通過，需要人手覆核。"),
    "tab_ads": ("Final ads", "最終廣告"),
    "tab_review": ("Review history", "審查過程"),
    "tab_research": ("Market research", "市場調研"),
    "tab_download": ("Download report", "下載報告"),
    "tab_metrics": ("Run metrics", "執行數據"),
    "ads_zh": ("Chinese", "中文"),
    "ads_en": ("English", "English"),
    "score_note": (
        "Scores are an LLM judge's opinion (1–10). \"Conversion potential\" rates how persuasive the "
        "copy is; it is **not a prediction of real conversion rates**.",
        "分數是 LLM 評審的判斷（1–10 分）。「轉化潛力」是對文案說服力的評價，**不是實際轉化率預測**。"),
    "passed": ("Passed", "通過"),
    "sent_back": ("Sent back for rewrite", "退回重寫"),
    "round_title": ("Round {r} · {res}", "第 {r} 輪 · {res}"),
    "guard_findings": ("**Guardrail findings:**", "**Guardrail 發現：**"),
    "why_back": ("**Why it was sent back:**", "**退回原因：**"),
    "feedback_to_writer": ("Feedback passed to the copy agent: {fb}", "交給文案 Agent 的修改意見：{fb}"),
    "round_copy": ("**Copy in this round:**", "**本輪文案：**"),
    "audience_warn": ("Audience definition notes:", "受眾定義提示："),
    "r_markets": ("Target markets", "目標市場"),
    "r_selling": ("Selling points", "賣點"),
    "r_positioning": ("Positioning", "定位"),
    "r_tone": ("Tone of voice", "品牌語調"),
    "r_audiences": ("Audiences", "受眾"),
    "r_interests": ("interests", "興趣"),
    "r_campaign": ("Campaign recommendation", "投放建議"),
    "r_objective": ("Objective", "目標"),
    "r_placements": ("Placements", "版位"),
    "r_testing": ("Testing plan", "測試計劃"),
    "r_steps": ("Launch steps", "上線步驟"),
    "r_assumptions": ("Assumptions", "假設"),
    "dl_md": ("GTM report (Markdown)", "GTM 報告（Markdown）"),
    "dl_json": ("Full structured data (JSON)", "完整結構化資料（JSON）"),
    "dl_csv": ("Final ads (CSV)", "最終廣告（CSV）"),
    "preview_md": ("Preview the Markdown report", "預覽 Markdown 報告"),
    "metrics_note": (
        "These numbers are what was measured in **this run only**. They are not benchmark results. ",
        "以下數字只代表**這一次執行**的實際量度，不是基準測試結果。"),
    "metrics_mock": (
        "Offline demo mode calls no model, so tokens are 0 and the time only reflects the demo delay.",
        "離線示範模式沒有呼叫模型，所以 token 為 0，時間只反映示範用的延遲。"),
    "m_calls": ("LLM calls", "LLM 呼叫次數"),
    "m_retries": ("Retries after failed validation", "格式驗證失敗後重試"),
    "m_tokens": ("Tokens (input + output)", "Token（輸入＋輸出）"),
    "m_time": ("Total time (s)", "總耗時（秒）"),
    "m_footer": ("Mode: {mode} · Model: {model} · Cache hits: {n}",
                 "模式：{mode} · 模型：{model} · 快取命中：{n} 次"),
}


def t(key: str, language: str = "en", **kwargs) -> str:
    """Return the interface string for `key` in `language` ("en" or "zh-Hant")."""
    en, zh = STRINGS[key]
    text = en if language == "en" else zh
    return text.format(**kwargs) if kwargs else text
