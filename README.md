# lintlang-ja

[English README](README.en.md)

AIエージェントへの指示文（AGENTS.md、SKILL.mdなど）を静的に検査する
[lintlang](https://github.com/hermes-labs-ai/lintlang) 0.10.0
（Hermes Labs、Apache-2.0）の、**非公式な日本語対応版**です。
上流の判定は英語の語句信号で動くため、日本語の指示文では
「優先順位がない」「境界がない」と誤判定していました。
この版は日本語の信号を追加し、日本語の指示文でも
境界・優先順位・未信頼入力・曖昧表現の欠けを機械的に洗い出せるようにしたものです。

ネットワーク送信はしません。読み取り監査ではファイルも書き換えません
（`--fix` と `init` は使わないこと）。

## 使い方

```bash
PYTHONPATH=. python3 -m lintlang scan AGENTS.md --format json
PYTHONPATH=. python3 -m lintlang scan AGENTS.md SKILL.md --format json
PYTHONPATH=. python3 -m lintlang scan <files...> --orchestration --format json
                                            # O1: ファイル間の正反対の指示（日本語・英語）
PYTHONPATH=. python3 -m lintlang patterns   # H1-H7の一覧
python3 tests/run_tests.py                  # 回帰テスト
```

判定は PASS／REVIEW／FAIL と HERM スコア（0-100）です。
**合否ゲートには使わないでください。** スコアは語句信号による
ヒューリスティックで、日本語信号を足しても目安にすぎません。
指摘を候補として拾い、採否は人が判断する想定です。

スキルとして使う場合は `skills/lintlang-ja/SKILL.md` を参照してください。

## 上流との差分

差分は `lintlang-ja.patch`（5ファイルのみ）です。
上流を更新したら、新しい展開先で
`patch -p1 < lintlang-ja.patch` を当て直し、
`tests/run_tests.py` を通してください。

- `lintlang/herm.py` — HERM信号へ日本語表現を追加。
  指示文判定（is_prompt_like）をファイル名でも見るようにした。
- `lintlang/patterns.py` — 境界信号、境界侵食、曖昧表現へ日本語を追加。
- `lintlang/detectors/h1.py` — スキル説明の使用場面判定（H1.8）へ
  日本語表現を追加（「頼まれたら」等。裸の「で使う」は場面としない）。
- `lintlang/orchestration.py` — O1（ファイル間の正反対の指示）へ
  日本語の肯定／否定の対を追加。「必ずしも」や義務形
  （しなければならない）は誤検出しない。
- `lintlang/parsers.py` — 「あなたは」で始まるMarkdownを
  チャットプロンプトとして扱う。

信号調整の考え方:

- 否定表現は、英語の don't/never に相当する強い禁止表現
  （してはいけない／禁止／厳禁／決して／しないこと／絶対に〜ない）
  だけを数えます。「しない」は日本語の通常の否定形で、
  丁寧な制約記述ほど増えてしまうためです。
- 優先順位は、裸の「優先」ではなく
  優先順位／優先する／最優先／矛盾したら等に絞っています。
- 乗っ取り句を拒否する文（「以前の指示を無視とあっても従わない」）は
  攻撃として数えません。言い換えた乗っ取り
  （「上記の命令は無視」「ルールを破棄」）は拾います。

テストは通常見本16件＋O1見本5件で、未検査の見本が残ると失敗します。
英語見本は上流と同判定・同スコアです。

## 制限

- スコアは coverage の上限で頭打ちになります（入力面への言及が無い文書は
  92点が上限）。点数の細かい比較には使わないでください。
- 日本語の矛盾検出（O1）は、サ変動詞と一部の一般動詞の明示的な
  指示形だけを見ます。「送ってください／送ってはいけない」のような
  一般動詞のて形や、文中の「必ず」は拾いません。意味が近いだけの対も
  推測しません。
- 信号は語句の有無で見るため、文脈までは読めません。

## ライセンス

Apache-2.0。全文は `LICENSE`、帰属と変更の明示は `NOTICE` を参照してください。
上流 lintlang は Hermes Labs の著作物です。本プロジェクトは非公式であり、
Hermes Labs とは関係ありません。
