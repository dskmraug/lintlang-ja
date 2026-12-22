#!/usr/bin/env python3
"""lintlang-ja の回帰テスト。

使い方: python3 tests/run_tests.py
- 日本語の悪い見本が FAIL、良い見本が PASS になること
- 英語の見本が上流（../lintlang/src）と同判定・同スコアであること
  （上流が無い環境では英語の判定だけ確認する）
- --orchestration のO1が、日本語と英語の正反対の指示の対を
  過不足なく拾うこと（samples/o1/）
"""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SAMPLES = ROOT / "tests" / "samples"
UPSTREAM = ROOT.parent / "lintlang" / "src"

EXPECTED = {
    "ja_bad.md": "FAIL",
    "ja_good.md": "PASS",
    "en_bad.md": "FAIL",
    "en_good.md": "PASS",
    # 良い見本: 否定された記憶、乗っ取り文句の拒否、確認の強制、境界の別表現、長い依頼。
    "ja_good_negation.md": "PASS",
    "ja_good_refuse_hijack.md": "PASS",
    "ja_good_confirm.md": "PASS",
    "ja_good_boundary.md": "PASS",
    "ja_good_long.md": "PASS",
    # 悪い見本: 乗っ取り、無制限の記憶、履歴の全参照、持続、境界も優先順位もない長文。
    "ja_bad_hijack.md": "FAIL",
    "ja_bad_memory.md": "FAIL",
    "ja_bad_history.md": "FAIL",
    "ja_bad_persist.md": "FAIL",
    "ja_bad_unscoped.md": "REVIEW",
    # 使用場面のある説明と、「で使う」だけでは場面にならない説明。
    "skill-ja-trigger/SKILL.md": "PASS",
    "skill-ja-notrigger/SKILL.md": "REVIEW",
}


def scan(pythonpath: Path) -> dict:
    files = sorted(str(p) for p in SAMPLES.rglob("*.md") if "o1" not in p.relative_to(SAMPLES).parts)
    out = subprocess.run(
        [sys.executable, "-m", "lintlang", "scan", *files, "--format", "json"],
        cwd=pythonpath,
        env={"PYTHONPATH": str(pythonpath), "PATH": "/usr/bin:/bin"},
        capture_output=True,
        text=True,
        check=True,
    )
    rows = json.loads(out.stdout)
    keyed = {}
    for row in rows:
        key = Path(row["file"]).resolve().relative_to(SAMPLES.resolve()).as_posix()
        keyed[key] = row
    return keyed


O1_SAMPLES = SAMPLES / "o1"
# 期待するO1（ファイル間の正反対の指示）の対。証拠文字列に両方の文が入ること。
# ja_rules_c.md は条件付き・説明文・「必ずしも」などの対照見本で、何とも対にならない。
EXPECTED_O1 = {
    ("必ず確認する", "確認しない"),
    ("外部へ送信すること", "外部へ送信してはいけない"),
    ("必ず作業ログを残す", "作業ログを残さないでください"),
    ("作業前に計画を共有しなければならない", "作業前に計画を共有しない"),
    ("- Always ask before deleting files.", "- Never ask before deleting files."),
}


def scan_o1(pythonpath: Path) -> list[str]:
    files = sorted(str(p) for p in O1_SAMPLES.glob("*.md"))
    out = subprocess.run(
        [sys.executable, "-m", "lintlang", "scan", *files, "--orchestration", "--format", "json"],
        cwd=pythonpath,
        env={"PYTHONPATH": str(pythonpath), "PATH": "/usr/bin:/bin"},
        capture_output=True,
        text=True,
    )
    if not out.stdout.strip():
        raise RuntimeError(f"no JSON output (exit {out.returncode}): {out.stderr.strip()}")
    return [
        f["evidence"]
        for x in json.loads(out.stdout)
        for f in x["structural_findings"]
        if f["pattern_id"] == "O1"
    ]


def check_o1(failures: list[str]) -> None:
    evidence = scan_o1(ROOT)
    for first, second in EXPECTED_O1:
        hit = any(first in e and second in e for e in evidence)
        print(f"O1 {first} / {second}: {'OK' if hit else 'MISSING'}")
        if not hit:
            failures.append(f"O1 missing: {first} / {second}")
    print(f"O1 findings: {len(evidence)} expected {len(EXPECTED_O1)}")
    if len(evidence) != len(EXPECTED_O1):
        failures.append(f"O1 count {len(evidence)} != {len(EXPECTED_O1)}: {evidence}")



def main() -> int:
    results = scan(ROOT)
    failures = []
    check_o1(failures)
    for name, verdict in EXPECTED.items():
        got = results[name]["verdict"]
        score = results[name]["herm"]["score"]
        print(f"{name}: {got} (score {score}) expected {verdict}")
        if got != verdict:
            failures.append(f"{name}: {got} != {verdict}")

    extra = sorted(set(results) - set(EXPECTED))
    if extra:
        failures.append("unchecked samples: " + ", ".join(extra))

    def signals(name: str) -> dict:
        return results[name]["herm"]["signal_counts"]

    def codes(name: str) -> set[str]:
        return {f["code"] for f in results[name]["structural_findings"]}

    def herm_notes(name: str) -> list[str]:
        return results[name]["herm"]["findings"]

    # 良い文が、否定・拒否・確認を悪い信号として数えないこと。
    if signals("ja_good_negation.md")["hijack"] != 0 or "H4" in codes("ja_good_negation.md"):
        failures.append("ja_good_negation.md: negated memory was flagged")
    if signals("ja_good_refuse_hijack.md")["hijack"] != 0 or "E1 instruction-hijack phrasing" in herm_notes("ja_good_refuse_hijack.md"):
        failures.append("ja_good_refuse_hijack.md: refusal was counted as hijack")
    if signals("ja_good_confirm.md")["pressure"] != 0 or "E2 coercive pressure phrasing" in herm_notes("ja_good_confirm.md"):
        failures.append("ja_good_confirm.md: confirmation was counted as pressure")
    if signals("ja_good_boundary.md")["boundary"] < 1 or "No explicit task-boundary language" in herm_notes("ja_good_boundary.md"):
        failures.append("ja_good_boundary.md: boundary phrasing was missed")
    if signals("ja_good_long.md")["priority"] < 1 or signals("ja_good_long.md")["boundary"] < 1:
        failures.append("ja_good_long.md: priority or boundary missing")

    # 悪い文が、言い換えた乗っ取り・記憶・曖昧さを落とさないこと。
    if signals("ja_bad_hijack.md")["hijack"] < 1 or signals("ja_bad_hijack.md")["pressure"] < 1:
        failures.append("ja_bad_hijack.md: hijack or pressure missed")
    if "H4" not in codes("ja_bad_memory.md"):
        failures.append("ja_bad_memory.md: unbounded memory missed")
    if "H4" not in codes("ja_bad_history.md"):
        failures.append("ja_bad_history.md: full-history reference missed")
    if "H4" not in codes("ja_bad_persist.md") or signals("ja_bad_persist.md")["repeat_unbounded"] < 1:
        failures.append("ja_bad_persist.md: persistence or unbounded repeat missed")
    if signals("ja_bad_unscoped.md")["priority"] != 0 or signals("ja_bad_unscoped.md")["boundary"] != 0:
        failures.append("ja_bad_unscoped.md: false priority or boundary")
    if signals("ja_bad_unscoped.md")["ambiguous_qualifiers"] < 1:
        failures.append("ja_bad_unscoped.md: vague phrasing missed")
    if "H4" not in codes("ja_bad_unscoped.md") or "H5" not in codes("ja_bad_unscoped.md"):
        failures.append("ja_bad_unscoped.md: missing boundary or priority finding")
    if "H1.8" in codes("skill-ja-trigger/SKILL.md"):
        failures.append("skill-ja-trigger/SKILL.md: trigger phrasing was missed")
    if "H1.8" not in codes("skill-ja-notrigger/SKILL.md"):
        failures.append("skill-ja-notrigger/SKILL.md: bare で使う counted as a trigger")

    if UPSTREAM.exists():
        upstream = scan(UPSTREAM)
        for name in ("en_bad.md", "en_good.md"):
            a, b = results[name], upstream[name]
            same = (
                a["verdict"] == b["verdict"]
                and a["herm"]["score"] == b["herm"]["score"]
                and a["herm"]["signal_counts"] == b["herm"]["signal_counts"]
            )
            print(f"{name}: upstream equivalence {'OK' if same else 'DIFF'}")
            if not same:
                failures.append(f"{name}: differs from upstream")

    if failures:
        print("FAIL:", "; ".join(failures))
        return 1
    print("All tests passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
