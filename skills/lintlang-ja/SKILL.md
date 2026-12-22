---
name: lintlang-ja
description: AGENTS.mdやSKILL.mdなどAIエージェントへの指示文を静的検査するときに使う。境界・優先順位・未信頼入力・曖昧表現の欠けを機械的に洗い出す日本語対応linter（lintlang非公式日本語対応版）。
---

# lintlang-ja（指示文の静的検査）

AGENTS.md、SKILL.mdなど、AIエージェントへの指示文を監査するときに使う。
語句信号による機械検査専用で、文書の筋や内容の正しさは見ない。

出典: lintlang 0.10.0（Hermes Labs、Apache-2.0）へ日本語信号を追加した
非公式版。本体はこのリポジトリのルート（`lintlang/` パッケージ）、
使い方はルートの README.md。ライセンス全文は LICENSE、帰属は NOTICE。

## 使い方

リポジトリのルートで実行する。

```bash
PYTHONPATH=. python3 -m lintlang scan AGENTS.md SKILL.md --format json
PYTHONPATH=. python3 -m lintlang scan <files...> --orchestration --format json
```

## 約束

- 読み取り専用で使う。`--fix` と `init` は使わない。監査対象は書き換えない。
- 合否ゲートにしない。スコアは目安で、指摘は候補として出し、採否は人が判断する。
- スコアは coverage 上限で頭打ちになる（入力面への言及が無い文書は92点上限）。
  点数の細かい比較や順位付けに使わない。
- 日本語の矛盾検出（O1）は `--orchestration` で見る。サ変動詞と一部の一般動詞の
  明示的な指示形だけが対象で、て形や文中の「必ず」は拾わない。目視も併用する。
- 道具を直したら `python3 tests/run_tests.py` を通す。
