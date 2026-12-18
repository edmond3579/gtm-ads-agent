"""Export a finished plan as Markdown, JSON and CSV."""
from __future__ import annotations

import csv
import io

from .rules import default_rules
from .schemas import AdSet, GTMPlan

SCORE_NOTE = (
    "Scores are an LLM judge's opinion on a 1-10 scale. \"Conversion potential\" is a judgement "
    "of the copy, not a prediction of real conversion rates."
)


def _ads_md(ads: AdSet) -> list[str]:
    out = []
    for v in ads.variants:
        out += [
            f"#### {v.id} ({'Chinese' if v.language == 'zh' else 'English'})",
            "",
            f"- **Primary text:** {v.primary_text}",
            f"- **Headline:** {v.headline}",
            f"- **Description:** {v.description}",
            f"- **CTA:** `{v.cta}`",
            "",
        ]
    return out


def summarise_calls(plan: GTMPlan) -> dict:
    calls = plan.meta.calls
    return {
        "llm_calls": len(calls),
        "invalid_outputs_retried": sum(1 for c in calls if not c.valid),
        "cached_calls": sum(1 for c in calls if c.cached),
        "prompt_tokens": sum(c.prompt_tokens for c in calls),
        "completion_tokens": sum(c.completion_tokens for c in calls),
        "llm_latency_s": round(sum(c.latency_s for c in calls), 2),
        "wall_time_s": plan.meta.wall_time_s,
    }


def to_markdown(plan: GTMPlan) -> str:
    r, m = plan.research, plan.meta
    status = ("PASSED automated checks (human review still required)" if plan.final_passed
              else "NEEDS HUMAN REVIEW (did not pass within the rewrite budget)")
    L: list[str] = [
        f"# GTM Launch Plan: {plan.product.name}",
        "",
        f"- **Status:** {status}",
        f"- **Mode:** {m.mode} · **Model:** {m.model}",
        f"- **Generated (UTC):** {m.started_at}",
        f"- **Review rounds:** {len(plan.rounds)} (threshold {m.threshold}/10, max rewrites {m.max_rewrites})",
    ]
    if plan.product.source_url:
        L.append(f"- **Source link:** {plan.product.source_url}")
    if m.mode == "mock":
        L += ["", "> **Offline demo mode.** The research, copy and scores below are pre-recorded "
                  "sample responses, not model output."]
    if m.stress_test:
        L += ["", "> **Guardrail stress test.** The first draft was deliberately written without the "
                  "copywriter's compliance rules, to check that the reviewers catch violations "
                  "independently. Rewrites used the normal rules."]
    L += ["", "> AI-generated draft. Review every ad against the advertising platform's current "
              "official policies before launch. The guardrail uses a simplified rule table, not "
              "Meta's official policy.", ""]

    if m.injection_flags:
        L += ["## Input warnings", "",
              "Instruction-like text was found in the product data and treated as data:", ""]
        L += [f"- `{f}`" for f in m.injection_flags] + [""]

    L += ["## 1. Market research", "", r.product_summary, "", "### Target markets", ""]
    L += [f"- **{t.market}**: {t.rationale}" for t in r.target_markets]
    L += ["", "### Audiences", ""]
    L += [f"- **{a.name}**: {a.description} (interests: {', '.join(a.interests)})" for a in r.audiences]
    if m.audience_warnings:
        L += ["", "**Audience warnings:**", ""] + [f"- {w}" for w in m.audience_warnings]
    L += ["", "### Selling points", ""] + [f"- {s}" for s in r.selling_points]
    L += ["", "### Positioning", "", r.positioning, "", "### Tone of voice", "", r.tone_of_voice,
          "", "### Campaign recommendation", "",
          f"- **Objective:** {r.campaign.objective}",
          f"- **Placements:** {', '.join(r.campaign.placements)}",
          f"- **Testing plan:** {r.campaign.testing_plan}",
          "", "### Launch steps", ""]
    L += [f"{i}. {s}" for i, s in enumerate(r.launch_steps, 1)]
    if r.assumptions:
        L += ["", "### Assumptions", ""] + [f"- {a}" for a in r.assumptions]

    L += ["", "## 2. Final ad copy", ""] + _ads_md(plan.final_ads)

    L += ["## 3. Review history", "", SCORE_NOTE, "",
          "| Round | Brand consistency | Conversion potential | Compliance | Blocking violations | Result |",
          "|---|---|---|---|---|---|"]
    for rd in plan.rounds:
        j = rd.judge
        L.append(f"| {rd.round} | {j.brand_consistency} | {j.conversion_potential} | {j.compliance} "
                 f"| {len(rd.guardrail.blocking)} | {'pass' if rd.passed else 'rewrite'} |")
    L.append("")
    for rd in plan.rounds:
        L += [f"### Round {rd.round}", ""]
        if rd.guardrail.violations:
            L += ["**Guardrail findings:**", ""]
            for v in rd.guardrail.violations:
                L.append(f"- `{v.rule_id}` ({v.severity}, {v.source}) in **{v.variant_id}**: "
                         f"“{v.excerpt}”. {v.explanation} *Suggestion:* {v.suggestion}")
            L.append("")
        else:
            L += ["Guardrail: no findings.", ""]
        j = rd.judge
        L += ["**Judge:**", "",
              f"- Brand consistency {j.brand_consistency}/10: {j.brand_consistency_reason}",
              f"- Conversion potential {j.conversion_potential}/10: {j.conversion_potential_reason}",
              f"- Compliance {j.compliance}/10: {j.compliance_reason}", ""]
        if not rd.passed:
            L += ["**Why it was sent back:**", ""] + [f"- {x}" for x in rd.reasons] + [""]
            if j.rewrite_feedback:
                L += [f"**Feedback given to the copywriter:** {j.rewrite_feedback}", ""]
            if rd.round < len(plan.rounds):
                L += ["<details><summary>Rejected draft</summary>", ""] + _ads_md(rd.ads) + ["</details>", ""]

    s = summarise_calls(plan)
    L += ["## 4. Run metrics (measured for this run only)", "",
          f"- LLM calls: {s['llm_calls']} (of which {s['invalid_outputs_retried']} failed validation "
          f"and were retried, {s['cached_calls']} served from cache)",
          f"- Tokens: {s['prompt_tokens']} prompt + {s['completion_tokens']} completion",
          f"- Time: {s['wall_time_s']} s wall clock, {s['llm_latency_s']} s inside LLM calls",
          "", f"*Rule table: {default_rules().disclaimer}*", ""]
    return "\n".join(L)


def to_json(plan: GTMPlan) -> str:
    return plan.model_dump_json(indent=2)


def to_csv(plan: GTMPlan) -> str:
    """Final ads, one row per variant. UTF-8 with BOM so Excel opens Chinese correctly."""
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["variant_id", "language", "primary_text", "headline", "description", "cta",
                "review_status", "rounds"])
    status = "passed_automated_checks" if plan.final_passed else "needs_human_review"
    for v in plan.final_ads.variants:
        w.writerow([v.id, v.language, v.primary_text, v.headline, v.description, v.cta,
                    status, len(plan.rounds)])
    return "\ufeff" + buf.getvalue()
