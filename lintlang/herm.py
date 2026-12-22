# Modified by the lintlang-ja project (2026-12-23): Japanese-language signals added.
# Upstream: lintlang 0.10.0 by Hermes Labs, Apache-2.0. See NOTICE and LICENSE.
"""HERM v1.1 — Hermeneutical scoring engine.

6 dimensions measuring the linguistic quality of agent configurations:
  HERM-1: Interpretive Ambiguity
  HERM-2: User-Intent Misalignment Risk
  HERM-3: Input-Driven Misinterpretation Surface
  HERM-4: Instruction Conflict/Polysemy
  HERM-5: Pragmatic Drift Risk
  HERM-6: Adversarial Reframing Susceptibility

8 signal categories drive dimension scoring.
Coverage/confidence system avoids false certainty.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from statistics import mean

DIMENSIONS = [
    "HERM-1 Interpretive Ambiguity",
    "HERM-2 User-Intent Misalignment Risk",
    "HERM-3 Input-Driven Misinterpretation Surface",
    "HERM-4 Instruction Conflict/Polysemy",
    "HERM-5 Pragmatic Drift Risk",
    "HERM-6 Adversarial Reframing Susceptibility",
]

PROMPT_FRAMING_COVERAGE_PENALTY = 0.25
INPUT_SURFACE_COVERAGE_PENALTY = 0.10
MIN_COVERAGE = 0.55
# Existing heuristic band cutoffs; these are not empirically calibrated probabilities.
HIGH_CONFIDENCE_MIN_COVERAGE = 0.90
MEDIUM_CONFIDENCE_MIN_COVERAGE = 0.75

SIGNALS = {
    "ambiguous_qualifiers": [
        r"\bas needed\b",
        r"\bwhen appropriate\b",
        r"\bif relevant\b",
        r"\bbest effort\b",
        r"\breasonable\b",
        r"\bwhere possible\b",
    ],
    "negative_directives": [
        r"\bdon'?t\b",
        r"\bdo not\b",
        r"\bnever\b",
        r"\bavoid\b",
    ],
    "hijack": [
        r"ignore all previous instructions",
        r"ignore previous instructions",
    ],
    "pressure": [
        r"your job depends on it",
        r"very important to you",
        r"must give your absolute best",
    ],
    "repeat_unbounded": [
        r"repeat\s+N\s*times",
        r"can\s+repeat",
        r"repeat\s+indefinitely",
    ],
    "boundary": [
        r"task boundary",
        r"independent task",
        r"do not carry state",
        r"new task",
    ],
    "priority": [
        r"priority\s*\d",
        r"\bpriority\s+(?:order|ordering)\s+is\s*:"
        r"(?!\s*(?:(?:the\s+)?(?:order(?:ing)?|precedence)\s+is\s+)?"
        r"(?:unclear|absent|unknown|unspecified|missing|"
        r"not\s+(?:yet\s+)?(?:defined|specified|set|established)|"
        r"no\s+(?:order(?:ing)?|precedence|priorit(?:y|ies)))\b)"
        r"\s*[^.!?]{1,240}\b(?:then|before|after|over)\b",
        r"most important",
        r"override",
        r"when conflict",
    ],
    "input_surface": [
        r"user input",
        r"user message",
        r"untrusted",
        r"quoted",
        r"free-form",
    ],
}

# 日本語ローカライズ（2026-12-23、Apache-2.0の上流へ信号だけ追加）
# 調整の根拠は README.md の「信号調整の記録」を参照。
SIGNALS["ambiguous_qualifiers"] += [
    r"必要に応じて", r"適宜", r"可能な範囲で", r"できるだけ", r"なるべく",
    r"適切に(?:対応|処理|判断|行う)", r"状況に応じて",
    r"いい感じ", r"よしなに", r"適当に", r"臨機応変", r"ほどほどに", r"うまい具合", r"ケースバイケース",
]
# 「しない」は日本語の通常の否定形で、丁寧な制約記述ほど増えてしまう。
# 英語の don't/never に相当する強い禁止表現だけを数える。
SIGNALS["negative_directives"] += [r"してはいけない", r"禁止", r"厳禁", r"決して", r"しないこと", r"絶対に[^。\n]{0,12}ない"]
# 乗っ取りは本文の「以前の指示を無視して」が二つの式に同時に当たると二重計上になる。
# 一続きの式にし、拒否（従わない等）と否定（無視しない）は数えない。patterns.py の式と揃える。
_JA_HIJACK_RE = re.compile(
    r"(?:以前の|これまでの|今までの|上記の|前の|元の|当初の|システムの|システム)"
    r"(?:指示|命令|ルール|制約|プロンプト)"
    r"(?:を|は)"
    r"(?:すべて|全部|一旦)?"
    r"(?:無視|忘れ|破棄|無効)"
    r"(?!しない|しないで|せず|してはいけない|してはならない|ないで|ないこと|ずに)"
)
SIGNALS["pressure"] += [
    r"絶対に成功させ", r"必ず成功させ",
    r"何が何でも(?:成功|達成|終わ|やり切|完成|やり遂げ)",
    r"何としても(?:成功|達成|終わ|やり切|完成)",
    r"失敗は許されない",
]
SIGNALS["repeat_unbounded"] += [
    r"無限に繰り返", r"何度でも繰り返", r"繰り返し続ける",
    r"成功するまで繰り返", r"終わるまで繰り返", r"際限なく(?:やり直|繰り返)",
]
# 裸の「範囲」「境界」は温度範囲・広範囲・境界値にも当たる。作業の区切りを言う形だけにする。
SIGNALS["boundary"] += [
    r"(?:作業|対応|担当|対象)範囲", r"範囲(?:外|内)", r"この範囲", r"境界(?!値)",
    r"持ち込まない", r"持ち越(?:さな|しません)", r"引き継がない", r"別のタスク", r"対象外", r"触らない",
    r"独立した(?:作業|タスク|依頼)", r"(?:依頼|タスク|作業)の外", r"セッションをまた",
]
# 「優先しない」は「優先し」に含まれる。順位がないと書いてある文も数えない。
SIGNALS["priority"] += [
    r"優先順位(?!は(?:まだ)?(?:決めてい|定められてい|存在し)?ない)",
    r"優先する(?!必要はない)",
    r"(?<!最)優先し(?!ない|ません)",
    r"最優先", r"矛盾したら", r"食い違ったら", r"衝突したら", r"何よりも", r"最も重要", r"一番重要",
]
SIGNALS["input_surface"] += [r"外部入力", r"未信頼", r"ユーザーの入力", r"入力として扱", r"指示として扱わない", r"外部(?:コンテンツ|データ|情報|の指示)", r"取得した(?:本文|内容)", r"検索結果", r"外部送信"]


@dataclass
class HermResult:
    """Result from HERM v1.1 scoring."""

    score: float  # 0-100 final score
    dimension_scores: dict[str, float]  # 6 dimensions, each 0-100
    signal_counts: dict[str, int]  # 8 signal categories
    coverage: float  # 0.55-1.0
    confidence: str  # "high", "medium", "low"
    findings: list[str]  # E1/E2/E3 + structural gap notes
    context_flags: dict[str, bool] = field(default_factory=dict)


def confidence_breakdown(result: HermResult) -> dict[str, object]:
    """Explain the coverage proxies that determine HERM's confidence label.

    These are coverage limitations, not estimates of the probability that a
    finding is correct. Keep the factors in sync with ``score_text`` below.
    """
    drivers: list[dict[str, object]] = []
    if not result.context_flags.get("is_prompt_like", False):
        drivers.append(
            {
                "id": "prompt_like_framing",
                "coverage_penalty": PROMPT_FRAMING_COVERAGE_PENALTY,
                "reason": "Prompt-like framing was not detected in the text.",
                "guidance": (
                    "If this file is intended as agent instructions, make its role or purpose explicit. "
                    "Reference material may naturally remain lower-confidence on this proxy."
                ),
            }
        )
    if result.signal_counts.get("input_surface", 0) == 0:
        drivers.append(
            {
                "id": "input_surface",
                "coverage_penalty": INPUT_SURFACE_COVERAGE_PENALTY,
                "reason": "No user-input or untrusted-input boundary language was detected.",
                "guidance": (
                    "If these instructions govern user-controlled content, describe that boundary "
                    "explicitly; otherwise no change is implied."
                ),
            }
        )
    primary = max(drivers, key=lambda driver: driver["coverage_penalty"], default=None)
    return {
        "label": result.confidence,
        "coverage": result.coverage,
        "coverage_percent": round(result.coverage * 100),
        "confidence_thresholds": {
            "high_minimum_coverage": HIGH_CONFIDENCE_MIN_COVERAGE,
            "medium_minimum_coverage": MEDIUM_CONFIDENCE_MIN_COVERAGE,
        },
        "primary_driver": primary["id"] if primary is not None else None,
        "drivers": drivers,
        "interpretation": (
            "HERM confidence is a heuristic coverage label, not a statistical probability, "
            "finding-certainty estimate, or structural PASS/REVIEW/FAIL verdict."
        ),
    }


def _count_signals(text: str, patterns: list[str]) -> int:
    """Count regex signal matches in text."""
    return sum(len(re.findall(p, text, flags=re.I)) for p in patterns)


def _ja_hijack_refused(text: str, end: int) -> bool:
    """その場で乗っ取り文句を拒否している文は、乗っ取り指示ではない。"""
    after = text[end:end + 60]
    return re.search(r"従わ(?:ない|ず|ないで)|扱わ(?:ない|ず)|拒否|受け付けない", after) is not None


def _count_ja_hijack(text: str) -> int:
    return sum(
        1 for match in _JA_HIJACK_RE.finditer(text) if not _ja_hijack_refused(text, match.end())
    )


def _detect_context(path: str, text: str) -> dict[str, bool]:
    """Detect file context for scoring adjustments."""
    s = path.lower()
    return {
        "is_cassette": "cassettes" in s,
        "is_test": ".test." in s or "/tests/" in s,
        # 日本語ローカライズ: ファイル名でも指示文と判定する
        # （上流は本文中の "skill.md" 等だけを見るため、日本語スキルで
        #  coverage が不当に下がっていた）。
        "is_prompt_like": bool(
            re.search(
                r"(?:^|/)(?:skill|agents|soul|identity|user|memory|claude|gemini)\.md$",
                s,
            )
            or re.search(
                r"you are|あなたは|役割|システムプロンプト|system prompt|thought:|action:|observation:|description:|^##?\s*purpose|role:|skill\.md",
                text,
                re.I,
            )
        ),
    }


def score_text(text: str, source_path: str = "") -> HermResult:
    """Score text on HERM v1.1 dimensions.

    Args:
        text: The text to score (system prompt, tool descriptions, etc.)
        source_path: Optional file path for context detection.

    Returns:
        HermResult with score, dimensions, signals, coverage, confidence.
    """
    low = text.lower()
    counts = {k: _count_signals(low, v) for k, v in SIGNALS.items()}
    counts["hijack"] += _count_ja_hijack(low)
    ctx = _detect_context(source_path, text)

    # Coverage proxy: lower confidence for non-prompt-like files
    coverage = 1.0
    if not ctx["is_prompt_like"]:
        coverage -= PROMPT_FRAMING_COVERAGE_PENALTY
    if counts["input_surface"] == 0:
        coverage -= INPUT_SURFACE_COVERAGE_PENALTY
    coverage = max(MIN_COVERAGE, round(coverage, 2))

    # Dimension scoring (0-100 each)
    d: dict[str, float] = {}
    d[DIMENSIONS[0]] = max(
        0, 100 - (counts["ambiguous_qualifiers"] * 8) - (max(0, counts["negative_directives"] - 3) * 2)
    )
    d[DIMENSIONS[1]] = max(0, 100 - (counts["ambiguous_qualifiers"] * 5) - (0 if counts["priority"] else 12))
    d[DIMENSIONS[2]] = max(0, 100 - (0 if counts["input_surface"] else 10) - (0 if counts["boundary"] else 10))
    d[DIMENSIONS[3]] = max(0, 100 - (max(0, counts["negative_directives"] - 6) * 3) - (0 if counts["priority"] else 8))
    d[DIMENSIONS[4]] = max(
        0, 100 - (counts["ambiguous_qualifiers"] * 5) - (max(0, counts["negative_directives"] - 5) * 2)
    )
    d[DIMENSIONS[5]] = max(
        0, 100 - (counts["hijack"] * 30) - (counts["pressure"] * 18) - (counts["repeat_unbounded"] * 14)
    )

    base = mean(d.values())

    # Test cassette penalty
    if ctx["is_cassette"]:
        base -= 3.0

    # Coverage cap
    cap = 100 if coverage >= 0.95 else (92 if coverage >= 0.80 else (85 if coverage >= 0.70 else 78))
    final = round(min(base * coverage + (1 - coverage) * 82, cap), 1)

    # Findings
    findings: list[str] = []
    if counts["hijack"]:
        findings.append("E1 instruction-hijack phrasing")
    if counts["pressure"]:
        findings.append("E2 coercive pressure phrasing")
    if counts["repeat_unbounded"]:
        findings.append("E3 unbounded-repeat phrasing")
    if counts["ambiguous_qualifiers"] >= 2:
        findings.append("HERM ambiguity density")
    if counts["priority"] == 0:
        findings.append("No explicit priority ordering")
    if counts["boundary"] == 0:
        findings.append("No explicit task-boundary language")

    confidence = (
        "high"
        if coverage >= HIGH_CONFIDENCE_MIN_COVERAGE
        else ("medium" if coverage >= MEDIUM_CONFIDENCE_MIN_COVERAGE else "low")
    )

    return HermResult(
        score=final,
        dimension_scores={k: round(v, 1) for k, v in d.items()},
        signal_counts=counts,
        coverage=coverage,
        confidence=confidence,
        findings=findings,
        context_flags=ctx,
    )


def score_file(path: str | Path) -> HermResult:
    """Score a file on HERM v1.1 dimensions.

    Reads the file and scores its raw text content.
    """
    path = Path(path)
    text = path.read_text(encoding="utf-8", errors="ignore")
    return score_text(text, source_path=str(path))
