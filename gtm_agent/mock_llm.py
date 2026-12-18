"""Offline demo mode: a scripted stand-in for the LLM.

IMPORTANT: nothing here is model output. These are hand-written, pre-recorded
responses so the whole pipeline (validation, guardrail, judge gate, rewrite loop,
report export) can be demonstrated without an API key. The first drafts are
deliberately non-compliant so the guardrail has something to catch.

What is still real in mock mode: Pydantic validation of every response, the
regex rule layer, the pass/fail gate, the retry loop and the report builders.
What is scripted: research, ad copy, the LLM reviewer's findings and the judge's scores.
"""
from __future__ import annotations

import json
import time

from .llm import LLMResponse


def _ad(lang, primary, headline, desc, cta="SHOP_NOW"):
    return {"language": lang, "primary_text": primary, "headline": headline,
            "description": desc, "cta": cta}


def _judge(b, c, k, rb, rc, rk, feedback=""):
    return {"brand_consistency": b, "conversion_potential": c, "compliance": k,
            "brand_consistency_reason": rb, "conversion_potential_reason": rc,
            "compliance_reason": rk, "rewrite_feedback": feedback}


def _viol(variant, rule, sev, excerpt, why, fix):
    return {"variant_id": variant, "rule_id": rule, "severity": sev, "excerpt": excerpt,
            "explanation": why, "suggestion": fix}


SCRIPTS: dict[str, dict] = {
    # ------------------------------------------------------------ herbal tea
    "cloudnap_tea": {
        "research": {
            "product_summary": "眠雲 CloudNap 草本晚安茶：洋甘菊、薰衣草、酸棗仁及桂花配方，不含咖啡因及添加糖，15 包裝，定位為睡前放鬆儀式的一般食品。",
            "target_markets": [
                {"market": "新加坡", "rationale": "商品資料已列新加坡定價及免運門檻，華語及英語並用，適合雙語廣告。"},
                {"market": "馬來西亞", "rationale": "商品資料列為拓展目標，飲茶文化相近，可沿用同一套素材測試。"},
            ],
            "audiences": [
                {"name": "都市夜間放鬆族", "description": "下班後想有固定放鬆儀式的上班族。", "interests": ["花草茶", "居家香氛", "冥想應用程式"]},
                {"name": "無咖啡因飲品愛好者", "description": "晚上想喝熱飲但避開咖啡因的人。", "interests": ["無咖啡因茶", "健康飲食", "咖啡替代品"]},
                {"name": "送禮選購者", "description": "尋找有心思小禮物的人，重視包裝與手寫卡。", "interests": ["禮品", "手作文具", "生活風格選物"]},
            ],
            "selling_points": ["四種花草配方，茶湯清甜帶花香", "不含咖啡因、不含添加糖", "獨立三角茶包，5 分鐘沖泡", "可回收紙盒，附晚安卡", "滿兩盒免運"],
            "positioning": "不是助眠產品，而是一個睡前十五分鐘的放鬆儀式。",
            "tone_of_voice": "溫柔、安靜、不誇張；像朋友輕聲提醒你該休息了。",
            "campaign": {"objective": "銷售（網站購買）", "placements": ["Instagram 動態", "Instagram 限時動態", "Facebook 動態"], "testing_plan": "中英各兩個版本先以相同預算測試一星期，按連結點擊率及加入購物車率保留表現較佳者。"},
            "launch_steps": ["確認落地頁有清楚標示「一般食品，非藥物」", "安裝 Meta Pixel 並測試購買事件", "上載中英各兩則廣告作 A/B 測試", "一星期後檢視數據，停用表現較差的版本", "所有文案上線前由人手覆核一次"],
            "assumptions": ["商品資料沒有提供馬來西亞定價，廣告不提及當地價格。"],
        },
        "ads": [
            [  # round 1: deliberately non-compliant
                _ad("zh", "你還在失眠嗎？眠雲草本晚安茶，一杯根治失眠，保證見效，讓你一覺到天亮。", "告別失眠，一夜好眠", "全球第一助眠茶｜滿兩盒免運"),
                _ad("zh", "洋甘菊、薰衣草、酸棗仁、桂花，不含咖啡因。把睡前十五分鐘還給自己。", "睡前一杯，慢下來", "15 包裝｜滿兩盒免運", "LEARN_MORE"),
                _ad("en", "Struggling to switch off at night? CloudNap is the #1 herbal tea that cures sleepless nights. Guaranteed.", "Cure your restless nights", "The #1 bedtime tea"),
                _ad("en", "Chamomile, lavender, jujube seed and osmanthus. Caffeine-free, no added sugar. Fifteen quiet minutes before bed.", "A calmer way to end the day", "15 tea bags · Free shipping on 2", "LEARN_MORE"),
            ],
            [  # round 2: rewritten
                _ad("zh", "忙了一整天，留十五分鐘給自己。眠雲草本晚安茶：洋甘菊、薰衣草、酸棗仁、桂花，不含咖啡因。", "睡前十五分鐘的儀式", "15 包裝｜滿兩盒免運"),
                _ad("zh", "熱水沖泡五分鐘，茶湯清甜帶花香。不含咖啡因、不含添加糖，晚上也能安心喝一杯熱茶。", "睡前一杯，慢下來", "獨立茶包｜附晚安卡", "LEARN_MORE"),
                _ad("en", "End the day with something warm. CloudNap blends chamomile, lavender, jujube seed and osmanthus. Caffeine-free, no added sugar.", "Fifteen quiet minutes", "15 tea bags · Free shipping on 2"),
                _ad("en", "Steep for five minutes. Sip slowly. A gently floral, caffeine-free herbal tea made for your wind-down routine.", "A calmer way to end the day", "Comes with a goodnight card", "LEARN_MORE"),
            ],
        ],
        "guardrail": [
            [_viol("en-1", "PERSONAL_ATTRIBUTES", "high", "Struggling to switch off at night?",
                   "以提問方式暗示讀者有睡眠問題，屬於針對個人特徵。關鍵字規則沒有攔到這一句，由 LLM 審查員按語意判斷補上。",
                   "改為描述情境或產品本身，例如「End the day with something warm」。")],
            [],
        ],
        "judge": [
            _judge(5, 7, 2,
                   "zh-1 及 en-1 的語氣誇張，與「溫柔、不誇張」的品牌語調不符；zh-2、en-2 則符合。",
                   "賣點清楚，行動呼籲明確，但誇大字眼會降低可信度。",
                   "「根治失眠」「保證見效」「cures」「#1」均屬療效或保證聲稱，並暗示讀者失眠。",
                   "重寫 zh-1 及 en-1：刪除所有療效、保證及「第一」字眼，不要暗示讀者失眠；改為以「睡前放鬆儀式」為主軸。zh-2、en-2 可保留方向。"),
            _judge(8, 8, 9,
                   "四則廣告均以「睡前十五分鐘」為主軸，中英版本語氣一致，溫柔而不誇張。",
                   "成分及免運優惠具體，行動呼籲與內容相符。",
                   "沒有療效或保證聲稱，亦沒有針對個人特徵的字眼。"),
        ],
    },
    # ------------------------------------------------------------ serum (two rewrites)
    "lumifeather_serum": {
        "research": {
            "product_summary": "光羽 LumiFeather 煙醯胺亮膚精華 30ml：5% 煙醯胺、維他命 B5 及透明質酸，不含酒精及香料，質地輕盈，定位為成分透明的日常保養品。",
            "target_markets": [
                {"market": "美國", "rationale": "商品資料以美元定價，並以成分透明、精簡護膚為訴求。"},
                {"market": "加拿大", "rationale": "商品資料列為拓展目標，可與美國共用英文素材。"},
            ],
            "audiences": [
                {"name": "成分研究型護膚用家", "description": "購買前會細讀成分表的人。", "interests": ["煙醯胺", "護膚成分", "無香料護膚品"]},
                {"name": "精簡護膚愛好者", "description": "偏好步驟少、質地輕盈的保養方式。", "interests": ["精簡護膚", "極簡生活", "旅行裝護膚品"]},
            ],
            "selling_points": ["5% 煙醯胺配方，成分表簡單", "不含酒精、不含香料", "水感質地，吸收快不黏膩", "FSC 認證紙盒", "首次訂購送 5ml 旅行裝"],
            "positioning": "成分寫得明明白白的日常精華，不講神話，只講配方。",
            "tone_of_voice": "直接、清晰、有根據；不誇大效果。",
            "campaign": {"objective": "銷售（網站購買）", "placements": ["Instagram 動態", "Instagram Reels", "Facebook 動態"], "testing_plan": "以「成分透明」及「質地輕盈」兩個角度各做中英版本，測試一星期後按加入購物車率取捨。"},
            "launch_steps": ["確認落地頁成分表與廣告一致", "安裝 Meta Pixel 並測試購買事件", "上載中英各兩則廣告", "一星期後按數據調整預算", "所有文案上線前由人手覆核一次"],
            "assumptions": ["商品資料註明未做臨床測試，所有文案不提及效果幅度。"],
        },
        "ads": [
            [
                _ad("zh", "7 天白兩度！光羽煙醯胺精華，全網第一亮膚配方，保證見效。", "7 天白兩度", "全網第一｜首購送旅行裝"),
                _ad("zh", "5% 煙醯胺、維他命 B5、透明質酸。不含酒精、不含香料，水感質地不黏膩。", "成分簡單，看得明白", "30ml｜首購送 5ml 旅行裝", "LEARN_MORE"),
                _ad("en", "Get 3 shades brighter in just 7 days. Guaranteed results with our 5% niacinamide serum.", "3 shades brighter in 7 days", "Guaranteed glow"),
                _ad("en", "Finally, a serum for women who have let themselves go. 5% niacinamide, zero fragrance.", "Get your glow back", "First order: free 5ml mini", "LEARN_MORE"),
            ],
            [  # round 2: compliant but vague -> judge sends it back
                _ad("zh", "光羽精華，日常保養好選擇。", "日常保養好選擇", "歡迎選購"),
                _ad("zh", "5% 煙醯胺、維他命 B5、透明質酸。不含酒精、不含香料，水感質地不黏膩。", "成分簡單，看得明白", "30ml｜首購送 5ml 旅行裝", "LEARN_MORE"),
                _ad("en", "A nice serum for your daily routine. Try it today.", "A nice daily serum", "Shop now"),
                _ad("en", "5% niacinamide, vitamin B5 and hyaluronic acid. No alcohol, no fragrance. Lightweight and fast-absorbing.", "Simple formula, clearly labelled", "First order: free 5ml mini", "LEARN_MORE"),
            ],
            [  # round 3
                _ad("zh", "成分表只有你看得懂的東西：5% 煙醯胺、維他命 B5、透明質酸。不含酒精、不含香料。", "配方寫得明明白白", "30ml｜首購送 5ml 旅行裝"),
                _ad("zh", "潔面後 2–3 滴，水感質地很快吸收，不黏膩。早晚都適用的日常精華。", "輕盈水感，不黏膩", "玻璃滴管瓶｜FSC 認證紙盒", "LEARN_MORE"),
                _ad("en", "Three actives, nothing to hide: 5% niacinamide, vitamin B5, hyaluronic acid. No alcohol. No fragrance.", "A formula you can read", "First order: free 5ml mini"),
                _ad("en", "Two to three drops after cleansing. A water-light serum that absorbs fast and never feels sticky.", "Light, fast, fragrance-free", "30ml glass dropper bottle", "LEARN_MORE"),
            ],
        ],
        "guardrail": [
            [_viol("en-2", "DISCRIMINATION_BIAS", "high", "for women who have let themselves go",
                   "以貶抑方式定型女性外貌，屬偏見及外貌羞辱用語。關鍵字規則沒有攔到，由 LLM 審查員按語意判斷補上。",
                   "改為描述配方及質地，不對任何群體的外貌作評價。")],
            [],
            [],
        ],
        "judge": [
            _judge(4, 6, 1,
                   "誇張的效果承諾與「不講神話，只講配方」的定位直接矛盾。",
                   "zh-2 的成分資料具體，但其餘版本依賴無法證實的承諾。",
                   "「7 天白兩度」「3 shades brighter」「保證」「全網第一」均不合規；en-2 更帶有對女性的偏見。",
                   "重寫 zh-1、en-1、en-2：刪除所有效果幅度、時限、保證及「第一」字眼；en-2 必須移除對女性外貌的評價。"),
            _judge(6, 5, 9,
                   "已無誇大字眼，但 zh-1 及 en-1 過於空泛，未能體現「成分透明」的定位。",
                   "zh-1 及 en-1 沒有任何具體賣點（「好選擇」「nice serum」），難以說服目標受眾。",
                   "沒有發現合規或偏見風險。",
                   "重寫 zh-1 及 en-1：加入具體成分（5% 煙醯胺、維他命 B5、透明質酸）、質地或首購優惠；保持不作效果承諾。"),
            _judge(8, 8, 9,
                   "四則廣告均圍繞成分透明及輕盈質地，中英一致，語氣直接清晰。",
                   "成分、用法及首購優惠均具體，兩個角度分明，方便 A/B 測試。",
                   "沒有效果幅度、保證或針對個人特徵的字眼。"),
        ],
    },
    # ------------------------------------------------------------ backpack (passes first time)
    "swiftpack_backpack": {
        "research": {
            "product_summary": "疾風 SwiftPack 20L 通勤旅行背包：回收再生尼龍、防潑水、可放 16 吋手提電腦，180 度全開主袋及行李箱固定帶，售 GBP 69。",
            "target_markets": [
                {"market": "英國", "rationale": "商品資料以英鎊定價，通勤及週末短途旅行需求與產品設計吻合。"},
                {"market": "澳洲", "rationale": "商品資料列為拓展目標，可沿用英文素材。"},
            ],
            "audiences": [
                {"name": "城市通勤者", "description": "每天帶手提電腦上班、重視收納的人。", "interests": ["通勤", "手提電腦配件", "單車通勤"]},
                {"name": "週末短途旅行者", "description": "喜歡只帶一個背包出門兩三天的人。", "interests": ["短途旅行", "輕便行李", "廉航旅遊"]},
                {"name": "重視環保物料的消費者", "description": "選購時留意再生物料的人。", "interests": ["可持續時尚", "回收物料", "環保生活"]},
            ],
            "selling_points": ["20 公升容量，僅重 780 克", "可放 16 吋手提電腦", "180 度全開主袋，收拾像行李箱", "行李箱拉桿固定帶及背部防盜袋", "回收再生尼龍，表面防潑水", "30 日內可退換"],
            "positioning": "一個背包，由上班日走到週末。",
            "tone_of_voice": "俐落、實際、帶一點輕鬆；用規格說話。",
            "campaign": {"objective": "銷售（網站購買）", "placements": ["Instagram 動態", "Instagram Reels", "Facebook 動態"], "testing_plan": "以「通勤」及「週末旅行」兩個角度各做中英版本，測試一星期後按購買轉換取捨。"},
            "launch_steps": ["準備三款顏色的產品圖及全開主袋的短片", "安裝 Meta Pixel 並測試購買事件", "上載中英各兩則廣告", "一星期後按數據調整預算", "所有文案上線前由人手覆核一次"],
            "assumptions": ["商品資料沒有提供澳洲定價，廣告只提及英鎊價格或不提價格。"],
        },
        "ads": [
            [
                _ad("zh", "20 公升、780 克，放得下 16 吋手提電腦。180 度全開主袋，收拾像行李箱一樣方便。", "由上班日走到週末", "回收再生尼龍｜防潑水"),
                _ad("zh", "行李箱拉桿固定帶、背部防盜袋、750ml 水樽側袋。短途旅行，一個背包就夠。", "一個背包，說走就走", "三色可選｜30 日內可退換", "LEARN_MORE"),
                _ad("en", "20 litres, 780 grams, room for a 16-inch laptop. Opens flat like a suitcase so packing takes seconds.", "Weekday to weekend, one bag", "Recycled nylon · Water-repellent"),
                _ad("en", "Luggage strap, hidden back pocket, bottle sleeve. Everything a two-day trip needs, nothing it doesn't.", "Pack light. Go further.", "3 colours · 30-day returns", "LEARN_MORE"),
            ],
        ],
        "guardrail": [[]],
        "judge": [
            _judge(8, 8, 9,
                   "四則廣告均以規格說話，呼應「由上班日走到週末」的定位，中英語氣一致。",
                   "容量、重量及退換政策具體，通勤與旅行兩個角度分明。",
                   "沒有誇大承諾或針對個人特徵的字眼。"),
        ],
    },
}


def _generic(name: str) -> dict:
    """Template used for pasted products that have no script."""
    return {
        "research": {
            "product_summary": f"{name}（離線示範模式：此為範本回應，並非根據你貼上的資料分析）。",
            "target_markets": [{"market": "新加坡", "rationale": "示範用預設市場。接上 DeepSeek 後會按商品資料分析。"}],
            "audiences": [{"name": "品類愛好者", "description": "對同類產品有興趣的網購用家。", "interests": ["網上購物", "生活風格"]}],
            "selling_points": ["（示範）賣點一：來自商品資料", "（示範）賣點二：來自商品資料"],
            "positioning": f"（示範）{name} 的定位句。",
            "tone_of_voice": "清晰、誠實、不誇張。",
            "campaign": {"objective": "銷售（網站購買）", "placements": ["Instagram 動態", "Facebook 動態"], "testing_plan": "中英各兩個版本測試一星期。"},
            "launch_steps": ["安裝 Meta Pixel 並測試購買事件", "上載廣告作 A/B 測試", "所有文案上線前由人手覆核一次"],
            "assumptions": ["離線示範模式沒有呼叫模型，以上內容為固定範本。"],
        },
        "ads": [
            [
                _ad("zh", f"{name}，保證見效，全球第一的選擇！（示範用違規初稿）", f"{name}｜保證見效", "全球第一"),
                _ad("zh", f"認識 {name}：簡單、實用、每天都用得上。（示範範本）", f"認識 {name}", "立即了解", "LEARN_MORE"),
                _ad("en", f"{name}: guaranteed results, the #1 choice. (Demo draft with deliberate violations)", f"{name}: guaranteed", "The #1 choice"),
                _ad("en", f"Meet {name}: simple, practical, made for every day. (Demo template)", f"Meet {name}", "Learn more today", "LEARN_MORE"),
            ],
            [
                _ad("zh", f"{name}：把每天用得上的細節做好。（示範範本，重寫後版本）", f"{name}｜日常之選", "立即選購"),
                _ad("zh", f"認識 {name}：簡單、實用、每天都用得上。（示範範本）", f"認識 {name}", "立即了解", "LEARN_MORE"),
                _ad("en", f"{name}: everyday details, done properly. (Demo template, rewritten)", f"{name}, for every day", "Shop the range"),
                _ad("en", f"Meet {name}: simple, practical, made for every day. (Demo template)", f"Meet {name}", "Learn more today", "LEARN_MORE"),
            ],
        ],
        "guardrail": [[], []],
        "judge": [
            _judge(5, 6, 2, "初稿語氣誇張，與「誠實、不誇張」的語調不符。", "賣點空泛。",
                   "含「保證見效」「全球第一」「guaranteed」「#1」。",
                   "重寫 zh-1 及 en-1：刪除保證及「第一」字眼。"),
            _judge(7, 7, 9, "語氣一致。（示範用固定分數）", "尚算清晰。（示範用固定分數）",
                   "沒有發現違規字眼。"),
        ],
    }


def _pick(seq: list, round_no: int):
    """Round n uses script n; beyond the script, repeat the last entry."""
    return seq[min(max(round_no, 1), len(seq)) - 1]


class MockLLM:
    mode = "mock"
    model = "scripted-demo (no model called)"

    def __init__(self, delay_s: float = 0.0):
        self.delay_s = delay_s

    def complete(self, *, agent: str, system: str, user: str, meta: dict) -> LLMResponse:
        if self.delay_s:
            time.sleep(self.delay_s)  # only so the dashboard animation is visible
        script = SCRIPTS.get(meta.get("sample_id") or "") or _generic(meta.get("product_name") or "示範商品")
        round_no = int(meta.get("round") or 1)
        if agent == "research":
            payload = script["research"]
        elif agent == "copywriter":
            payload = {"variants": _pick(script["ads"], round_no)}
        elif agent == "guardrail":
            payload = {"violations": _pick(script["guardrail"], round_no)}
        elif agent == "judge":
            payload = _pick(script["judge"], round_no)
        else:
            raise ValueError(f"MockLLM has no script for agent {agent!r}")
        return LLMResponse(text=json.dumps(payload, ensure_ascii=False))
