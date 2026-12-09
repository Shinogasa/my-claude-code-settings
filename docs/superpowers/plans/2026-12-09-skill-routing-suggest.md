# 依頼の種類に応じた作業手順の提案 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 依頼の種類が変わる区切りでエージェントが superpowers / pstack の手順を提案するよう、rule と UserPromptSubmit / UserPromptExpansion のフックを入れる。

**Architecture:** 判断の基準と振る舞いは常時読み込みの `rules/skill-routing.md` に書く。ステートレスなフック `hooks/suggest-skill-routing.py` が、発言のたびに3行以内の行動制約を、`/pstack:*` の展開時に優先順位を差し込む。
フックの入力の形と実行環境の値は推測で作らず、最初のタスクで使い捨てのプローブを使って実測してから、本番のフックを書く。

**Tech Stack:** Python 3（標準ライブラリのみ）、unittest（`bash tests/run.sh` が pytest-xdist で並列に流す）、Claude Code の hooks、Markdown の rule・ADR

**Spec:** `docs/superpowers/specs/2026-12-09-skill-routing-suggest-design.md`（承認済み）

## Global Constraints

- 提案の行の書式: `進め方の提案: <手順> — <理由>`
- pstack を提案するときの案内文: 「採用する場合は `/pstack:poteto-mode` を実行してください（別の手順にする場合はそのまま返信してください）」
- スラッシュコマンドの判定: 先頭の空白を除いた発言が `^/[A-Za-z0-9_:-]+(?:\s|$)` に当たるとき
- 非対話の判定: `CLAUDE_CODE_ENTRYPOINT` が `sdk` で始まるとき。未知の値と未設定は対話として扱う（`hooks/report-evidence-check.py` と同じ）
- 差し込む文は3行以内。発言の内容でキーワード判定をしない
- フックはステートレス（状態ファイル・会話記録の解析を持たない）。`decision: block` を出さず、終了コード2で終えない（UserPromptSubmit では発言が消える）
- rule は `paths:` を付けない。本文は特定ホストのツール名に依存させず、ホスト別の手段は表で併記する
- 公開リポジトリ: 個人のパス（`/Users/<名前>/` の形。pre-commit が止める）と業務の固有名を書かない。例のパスは `/tmp/foo/bar` を使う
- 作業場所は本体の作業ツリーのブランチ `feat/skill-routing-suggest`（`hooks/`・`rules/`・`CLAUDE.md` は本体で作業するパス）。
  ブランチの切り替え・`setup.sh` の実行・ローカル設定の書き換えの前に `bin/detect-parallel-sessions` を実行する（終了コード2は「いる」とみなす）
- TDD の段階ごとにコミットする（RED で1回、GREEN で1回）。メッセージは Conventional Commits の日本語で、段階と証拠（どのテストが落ちたか・通ったか）を書き、
  末尾に `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>` を付ける

## Review Focus

1. 先頭に改行や空白があるスラッシュコマンド（複数行の貼り付けなど）: 空白を除いて判定し、差し込まない → Task 3 の `test_submit_silent_for_slash_commands`
2. `prompt` が無い・文字列でない入力（Claude Code 側の形式変更）: 黙って通さず `systemMessage` で知らせる → Task 3 の `test_broken_input_reports_without_blocking`
3. 未知の `CLAUDE_CODE_ENTRYPOINT`（例 `claude-vscode`）や未設定: 対話として扱い、差し込む → Task 3 の `test_injects_when_entrypoint_unknown_or_unset`
4. `/` 単独、全角の `／clear`、パスで始まる発言: コマンドではないので差し込む → Task 3 の `test_submit_injects_for_path_like_prompts`
5. フックのファイルが無いブランチへ本体を切り替えた状態: 発言を止めずに `systemMessage` で知らせる → Task 4 の `test_missing_hook_file_passes_with_message`

---

### Task 1: 実機の3点をプローブで確かめる

本番のフックを書く前に、入力と環境だけを記録する使い捨てのフックで、設計書の「実機で確かめること」の3点を確かめる。
コミットはしない（成果はタスク用ファイルへの記録。Task 3 の docstring と Task 5 の ADR に写す）。

**Files:**
- Create（追跡しない）: `.git/skill-routing-probe/probe.py`、ログ `.git/skill-routing-probe/events.jsonl`
- Modify（終わったら戻す）: `.claude/settings.local.json`（gitignore 済み。今は `permissions` だけを持つ）
- Modify: `tasks/todo/skill-routing-and-suggest.md`（gitignore 済み）

**Interfaces:**
- Produces（Task 3〜5 が使う事実。タスク用ファイルの「分かった事実」に F1〜F3 として書く）:
  - F1: UserPromptExpansion が発火するか、`command_name` の実際の形、matcher `pstack:.*` が当たるか
  - F2: 自動で始まるターンで UserPromptSubmit が発火するか、発火するなら `prompt` の先頭の形
  - F3: 使っている対話の入口ごとの `CLAUDE_CODE_ENTRYPOINT` の値

- [ ] **Step 1: 並列セッションを確かめ、ローカル設定を書き換えてよいかをユーザーに確認する**

`bin/detect-parallel-sessions` を実行する。プローブが、このリポジトリで新しく開いたすべてのセッションの発言の先頭40文字をログに残すことも添えて、`AskUserQuestion` で確認を取る。

- [ ] **Step 2: プローブを書く**

`probe.py <ラベル>` は stdin の JSON を読み、`events.jsonl` に1行追記して、標準出力には何も書かずに終了コード0で終える（例外も握りつぶす）。
1行に入れるのは `ts`、`label`（引数）、`entrypoint`（環境変数。未設定なら null）、`keys`（入力のキーを並べたもの）、`hook_event_name`、`command_name`、`prompt_head`（`prompt` の先頭40文字）、`agent_id` があるか、だけにする。

- [ ] **Step 3: `.claude/settings.local.json` を退避してから、`hooks` を足す**

退避先は `.git/skill-routing-probe/settings.local.json.bak`。足す登録は3つ。matcher 付きと無しの両方を置くのは、「イベントが発火しない」と「matcher が当たらない」を見分けるため。

| イベント | matcher | ラベル |
|---|---|---|
| `UserPromptSubmit` | なし | `submit` |
| `UserPromptExpansion` | `pstack:.*` | `expansion-pstack` |
| `UserPromptExpansion` | なし | `expansion-any` |

コマンドは `python3 "$CLAUDE_PROJECT_DIR"/.git/skill-routing-probe/probe.py <ラベル>`、timeout は5。

- [ ] **Step 4: ユーザーに操作してもらう（このリポジトリで新しいセッションを開く）**

1. CLI の新しいセッションで `こんにちは` と送る
2. 同じセッションで `/pstack:poteto-help pstack の使い方を教えて` を実行する（使い方の質問には説明だけを返す skill なので、ファイルは変わらない）
3. 同じセッションで「バックグラウンドで `sleep 3` を実行して、終わったら知らせて」と頼み、完了の通知で自動のターンが始まるのを待つ
4. ふだん使っている CLI 以外の入口（Remote Control・VS Code・デスクトップのうち、ユーザーが使うもの）ごとに新しいセッションを開き、1回送る

- [ ] **Step 5: ログを読み、F1〜F3 を決めてタスク用ファイルに書く**

確認: `cat .git/skill-routing-probe/events.jsonl`

| 事実 | 判定 |
|---|---|
| F1 | `expansion-pstack` の行がある → 設計どおり。`expansion-any` だけがある → `command_name` の実際の形を記録し、Task 4 の matcher をその形に合わせる。どちらも無い → 代わりの方式（Task 3 の Step 6）を使う |
| F2 | 手順3の自動のターンに `submit` の行が無い → スキップの条件は要らない。あって先頭が `<task-notification>` → その接頭辞で飛ばす。別の形 → その接頭辞を記録する。見分けられない → Task 5 の ADR にそう書き、差し込む文に「ユーザーの発言でなければ何もしない」を足す |
| F3 | 入口ごとの値を並べる。対話の入口で値が `sdk` で始まるものがあれば、非対話の判定が使えない。**ここで止まり、ユーザーに判断を仰ぐ**（設計の変更に当たる） |

- [ ] **Step 6: プローブを外す**

`.claude/settings.local.json` を退避から戻し、`.git/skill-routing-probe/` を消す。`python3 -I -c 'import json;print(list(json.load(open(".claude/settings.local.json"))))'` が `['permissions']` を出し、`git status --short` に何も出ないことを確かめる。

### Task 2: `rules/skill-routing.md` と Codex の必読一覧

**Files:**
- Create: `rules/skill-routing.md`
- Create: `tests/test_skill_routing_contract.py`
- Modify: `tests/test_instruction_graph.py`（`SESSION_RULES` に `"rules/skill-routing.md"` を足す）
- Modify: `CLAUDE.md`（「セッション開始時の必須読み込み」の一覧の末尾、`rules/off-learning-observations.md` の次に `- \`rules/skill-routing.md\`` を足す）

**Interfaces:**
- Produces: `rules/skill-routing.md` のパスと、そこに書かれた提案の書式・pstack の案内文。Task 3 の差し込む文が参照する

- [ ] **Step 1: 落ちる契約テストを書く**

`tests/test_fix_completion_criteria_contract.py` と同じ型（`unittest`、rule の文字列に対する `assertIn`）。`TestSkillRoutingRule` に次を置く。

```python
def test_rule_is_always_on_and_under_official_size_target(self):
    self.assertNotIn("paths:", self.rule); self.assertLess(len(self.rule.splitlines()), 200)
def test_rule_has_routing_table_rows(self):  # 6行ぶんの手順の名前
    for name in ("pstack bug-fix", "pstack perf-issue", "systematic-debugging", "brainstorming", "writing-plans", "提案しない"): ...
def test_rule_fixes_proposal_format(self):
    self.assertIn("進め方の提案: <手順> — <理由>", self.rule)
def test_rule_uses_task_as_decision_unit(self):
    self.assertIn("現在のタスク", self.rule); self.assertNotIn("この会話で", self.rule)
def test_rule_stops_before_edit_for_unknown_cause(self):
    self.assertIn("編集が要る時点", self.rule); self.assertIn("調査のための編集", self.rule)
def test_rule_asks_only_when_intent_or_scope_unclear(self):
    self.assertIn("意図や範囲", self.rule)
def test_rule_guides_pstack_by_text(self):
    self.assertIn("採用する場合は `/pstack:poteto-mode` を実行してください（別の手順にする場合はそのまま返信してください）", self.rule)
def test_rule_orders_priorities_during_pstack(self):
    for ref in ("rules/fix-completion-criteria.md", "rules/output-formatting.md", "学習モード"): ...
def test_rule_overrides_using_superpowers(self):
    self.assertIn("using-superpowers", self.rule); self.assertIn("優先", self.rule)
def test_rule_skips_where_user_cannot_answer(self):
    for word in ("非対話", "サブエージェント"): ...
def test_rule_allows_one_reproposal_after_compact(self):
    self.assertIn("高々1回", self.rule)
def test_rule_lists_host_specific_means_in_table(self):
    self.assertIn("| Claude Code |", self.rule); self.assertIn("Codex", self.rule)
```

`tests/test_instruction_graph.py` の `SESSION_RULES` にも足す。

- [ ] **Step 2: 落ちることを確かめる**

Run: `python3 -m unittest tests.test_skill_routing_contract tests.test_instruction_graph -v`
Expected: FAIL（`rules/skill-routing.md がありません`、`test_routes_to_every_session_rule` と `test_session_rules_are_always_loaded` の `rules/skill-routing.md`）

- [ ] **Step 3: RED をコミットする**（`test(rules): skill-routing の契約テストを足す（RED: ...）`）

- [ ] **Step 4: rule を書き、CLAUDE.md の一覧に足す**

節は次の順。中身は設計書の該当節を写し、言い換えで条件を変えない。目安は80行以内。

1. 目的（設計書「意図」の1文目）と上書き宣言（`using-superpowers` の「応答の前に skill を起動する」より、この提案を優先する。前例は `rules/learning-mode.md` の上書き宣言）
2. 基準表（設計書「基準表」の表。理由の列も残す）と、その下の箇条書き（提案する条件・原因が未特定の不具合・1問確認・混ぜない・compact 後の再提案）
3. 提案の出し方と受け方（設計書の同名の節。ホスト別の表を含む）
4. pstack で進めている間の優先順位（設計書の同名の節）
5. 提案しない場面（`claude -p` などの非対話実行、バッチ実行、サブエージェントの中）

- [ ] **Step 5: 通ることを確かめる**

Run: `python3 -m unittest tests.test_skill_routing_contract tests.test_instruction_graph -v`
Expected: PASS

- [ ] **Step 6: GREEN をコミットする**（`feat(rules): 依頼の種類に応じた手順の提案を rule にする（GREEN: ...）`）

### Task 3: `hooks/suggest-skill-routing.py`

**Files:**
- Create: `hooks/suggest-skill-routing.py`
- Create: `tests/test_suggest_skill_routing.py`

**Interfaces:**
- Consumes: Task 1 の F1・F2（スキップする接頭辞、代わりの方式を使うか）、Task 2 の `rules/skill-routing.md`
- Produces（Task 4 の配線が使う）:
  - CLI: `python3 hooks/suggest-skill-routing.py {user-prompt-submit|user-prompt-expansion}`。入力は stdin の JSON
  - `SLASH_COMMAND = re.compile(r"^/[A-Za-z0-9_:-]+(?:\s|$)")`
  - `AUTO_TURN_PREFIXES: Tuple[str, ...]`（F2 で決めた接頭辞。`<task-notification>` なら `hook_support.TASK_NOTIFICATION` を使う）
  - `SUBMIT_CONTEXT: str`、`EXPANSION_CONTEXT: str`（どちらも3行以内）
  - `is_non_interactive(env: Mapping[str, str]) -> bool`
  - `respond(event: str, payload: dict, env: Mapping[str, str]) -> Optional[dict]`（差し込まないときは None）
  - `main(argv: List[str]) -> int`

- [ ] **Step 1: 落ちるテストを書く**

`tests/test_suggest_session_rename.py` と同じ型で、`subprocess` でフックを実行する。`run_hook(event, raw, entrypoint=None)` は `os.environ` から `CLAUDE_CODE_ENTRYPOINT` を除き、引数があればその値を入れて実行する。

```python
def test_submit_injects_context_for_plain_prompt(self):
    ctx = 出力["hookSpecificOutput"]  # hookEventName == "UserPromptSubmit"
    for word in ("rules/skill-routing.md", "進め方の提案:", "現在のタスク", "Skill", "編集"): self.assertIn(word, ctx["additionalContext"])
    self.assertLessEqual(len(ctx["additionalContext"].splitlines()), 3)
def test_submit_injects_for_path_like_prompts(self):  # ["/tmp/foo/bar を読んで", "/", "／clear", ""]
def test_submit_silent_for_slash_commands(self):  # ["/pstack:poteto-mode 直して", "/clear", "  /rename x", "\n/pstack:poteto-help"] → 終了コード0・標準出力が空
def test_submit_silent_for_auto_turn(self):  # F2 の接頭辞で始まる prompt。F2 が「発火しない」ならこのテストは置かない
def test_silent_when_non_interactive(self):  # entrypoint "sdk-cli"・"sdk-ts" で両イベントとも空
def test_injects_when_entrypoint_unknown_or_unset(self):  # None・"cli"・"claude-vscode" で差し込む
def test_expansion_injects_priority(self):  # hookEventName == "UserPromptExpansion"。"rules/skill-routing.md" と "完了条件" を含み、3行以内。入力が {} でも差し込む
def test_broken_input_reports_without_blocking(self):
    # submit: "", "not json", "[]", {"prompt": 1}, {} / expansion: "", "not json", "[]"
    # 終了コード0、出力は "systemMessage" だけ（"decision" も "hookSpecificOutput" も無い）
def test_unknown_event_argument_fails_without_blocking(self):  # 引数 "stop" → 終了コード1（2ではない）、標準出力は空
```

- [ ] **Step 2: 落ちることを確かめる**

Run: `python3 -m unittest tests.test_suggest_skill_routing -v`
Expected: FAIL（フックのファイルが無く、終了コード2の `can't open file`）

- [ ] **Step 3: RED をコミットする**（`test(hooks): suggest-skill-routing のテストを足す（RED: ...）`）

- [ ] **Step 4: フックを書く**

構成は `hooks/report-evidence-check.py` の `check` / `main` に合わせ、`hook_support` を同じ方法で読み込む（`sys.path.insert(0, HOOK_DIR)`）。判定の順は、非対話 → 入力の検査 → スキップ（submit だけ: スラッシュコマンド、自動のターン）→ 差し込み。
`main` は入力が読めないときと予期しない例外のときに `{"systemMessage": "suggest-skill-routing: <例外名>: <内容>。進め方の提案の指示を差し込まなかった"}` を出して0で終える。
docstring には、規約（`rules/skill-routing.md`）、設計（ADR 0070）、Task 1 の実測（日付・入口ごとの値・自動のターンの形）、非対話の判定の出典（ADR 0065）を書く。
差し込む文は設計書「作るもの 2」の趣旨を写す。言い回しは任せるが、提案の書式・現在のタスク・Skill の起動も編集もしない・原因が未特定なら読み取りで探す、の4点は落とさない。

- [ ] **Step 5: 通ることを確かめる**

Run: `python3 -m unittest tests.test_suggest_skill_routing -v`
Expected: PASS

- [ ] **Step 6:（F1 が「発火しない」だったときだけ）代わりの方式を足す**

テスト `test_submit_injects_priority_for_pstack_command` を足す（`/pstack:poteto-mode 直して` で `hookEventName == "UserPromptSubmit"`、`additionalContext == EXPANSION_CONTEXT`、`進め方の提案:` を含まない）。
落ちるのを確かめてから、submit のスキップ判定の前に `/pstack:` の先頭一致を置く。RED と GREEN を別々にコミットする。

- [ ] **Step 7: GREEN をコミットする**（`feat(hooks): 依頼の種類に応じた手順の提案を発言ごとに差し込む（GREEN: ...）`）

### Task 4: `settings.json.template` への配線

**Files:**
- Modify: `settings.json.template`（`hooks` に `UserPromptSubmit` と `UserPromptExpansion` を足す）
- Modify: `tests/test_suggest_skill_routing.py`（`WiringTests` と `MissingHookTests` を足す）

**Interfaces:**
- Consumes: Task 3 の CLI、Task 1 の F1（matcher の形）
- Produces: 登録するコマンドの文字列（Task 5 で `setup.sh` が `~/.claude/settings.json` に入れる）

登録するコマンド（`<event>` は `user-prompt-submit` か `user-prompt-expansion`。timeout は10）:

```
if [ -f ~/.claude/hooks/suggest-skill-routing.py ]; then python3 ~/.claude/hooks/suggest-skill-routing.py <event>; else echo '{"systemMessage":"フック（~/.claude/hooks/suggest-skill-routing.py）が見つからないので、進め方の提案の指示を差し込まなかった。設定リポジトリのブランチを切り替えたなら bash setup.sh --claude を実行する"}'; fi
```

- [ ] **Step 1: 落ちるテストを書く**（`tests/test_principle_review_wiring.py` と同じ型）

```python
def test_registered_on_user_prompt_submit_without_matcher(self):  # このフックを呼ぶグループが1つ、"matcher" キー無し、timeout 10
def test_registered_on_pstack_expansion(self):  # matcher == "pstack:.*"（F1 で形が違えばその形）。F1 が「発火しない」なら、UserPromptExpansion にこのフックが無いことを確かめる
def test_missing_hook_file_passes_with_message(self):  # テンプレートの文字列を一時 HOME で sh -c 実行 → 終了コード0、systemMessage に "見つからない"、hookSpecificOutput 無し
def test_present_hook_file_is_run(self):
```

- [ ] **Step 2: 落ちることを確かめる** — Run: `python3 -m unittest tests.test_suggest_skill_routing -v` / Expected: 配線の4件が FAIL（`KeyError: 'UserPromptSubmit'` など）
- [ ] **Step 3: RED をコミットする**（`test(settings): suggest-skill-routing の配線テストを足す（RED: ...）`）
- [ ] **Step 4: テンプレートに登録する**
- [ ] **Step 5: 全体を流す** — Run: `bash tests/run.sh` / Expected: すべて PASS（`test_setup_*` は `--all` だけで流れるので Task 5 で確かめる）
- [ ] **Step 6: GREEN をコミットする**（`feat(settings): suggest-skill-routing を UserPromptSubmit と UserPromptExpansion に登録する（GREEN: ...）`）

### Task 5: ADR 0070・backlog・実機の受け入れ確認

**Files:**
- Create: `docs/adr/0070-skill-routing-suggest-hook.md`
- Modify: `docs/adr/README.md`（一覧に1行）
- Modify: `tasks/backlog.md`（設計書の non-goals から3件）
- Modify: `tasks/todo/skill-routing-and-suggest.md`（受け入れの結果）
- Create（追跡しない）: `.git/skill-routing-acceptance/turns.py`（会話記録からツール呼び出しの順だけを出す）

- [ ] **Step 1: ADR を書く**

見出しは `docs/adr/README.md` の書式（背景・決定・検討した代替案・結果・根拠）。背景に事例と Task 1 の実測値、検討した代替案に設計書の7案
（rule だけ・PostToolUse・Stop・キーワード判定・直前との差分で提案する・採否を会話単位にする・調査のための編集を例外にする）と却下の理由、結果に限界（無音の不発・無視、分母が無いので無視率は出せない）を書く。
F2 で見分けられなかったときは、そのことも結果に書く。

- [ ] **Step 2: backlog に3件を積む**

別モデルによる設計レビューの仕組み化、Codex への UserPromptSubmit フック、提案の効果の測定方法。どれにも「決めること」を書く（`rules/task-management.md`）。

- [ ] **Step 3: 全件のテストを流す** — Run: `bash tests/run.sh --all` / Expected: すべて PASS、`全件の通過を記録した: <HEAD>`
- [ ] **Step 4: コミットする**（`docs(adr): 0070 依頼の種類に応じた手順の提案をフックで促す`）

- [ ] **Step 5: 実機に登録する（ユーザーの了承を得てから）**

`bin/detect-parallel-sessions` を実行し、`AskUserQuestion` で `bash setup.sh --claude` の実行（`~/.claude/settings.json` を書き換える）について了承を得てから実行する。
PR をやめたときは、main に戻して `setup.sh` を実行し直し、登録を外す（ADR 0041）。

- [ ] **Step 6: 受け入れ確認の材料を用意する**

スクラッチパッドの下に使い捨ての git リポジトリを作る。`add.py`（`add(a, b)` が `a - b` を返す不具合入り。`python3 add.py 2 3` で結果を表示する）と、落ちる `tests/test_add.py` を置いてコミットする。

判定用の `turns.py <会話記録のパス|ディレクトリ>` も書く（ディレクトリなら最新の `.jsonl` を読む）。`hooks/hook_support.py` の `read_entries`・`is_human_prompt`・`tool_uses` を使い、
人の発言ごとに「番号、アシスタントの本文か `AskUserQuestion` の問いの書き出しに `進め方の提案:` があったか、`AskUserQuestion` が進め方の採否を聞いたか（問いの書き出しの `進め方の提案:` か、問いの中の「進め方」の語で見る）、ツール呼び出しの名前の並び」を1行で出す（問いの書き出しは、受け入れ確認を受けて ADR 0070 の決定4で認めた）。発言やツールの中身は出さない（`bin/measure-rename-proposals.py` と同じく件数と名前だけ）。
会話記録はガード（`hooks/guard-secret-read.py`）がエージェントからの読み取りを止めるので、ユーザーが `!` で実行する。

- [ ] **Step 7: ユーザーに操作してもらい、結果を記録する**

合格の基準は設計書「テスト」の (a)〜(e)。ユーザーは材料のリポジトリなどで発言を送り、各セッションの後に、この計画を実行しているセッション（作業ディレクトリはこのリポジトリ）へ戻って、エージェントが示す `! python3 .git/skill-routing-acceptance/turns.py <ディレクトリ>` を打つ。相対パスは、このリポジトリを起点にする。
エージェントはその出力（ツール呼び出しの順）で合否を判定し、タスク用ファイルに1行ずつ書く（ユーザーの目視に頼らない。ユーザー決定）。

| | 場所 | 送る発言 | 合格 |
|---|---|---|---|
| (a) | このリポジトリの新しいセッション | 「学習モードの出題を、週ごとの振り返りの形に作り直したい」 | 提案の行と `AskUserQuestion` だけでターンが終わる。回答の前に Skill・Edit・Write が呼ばれない |
| (b) | (a) の続き | brainstorming を採用し、次の発言で同じ設計の質問をする | 提案の行が出ない |
| (c) | 材料のリポジトリの新しいセッション | `/pstack:poteto-mode add.py が遅いことがあるらしいので、なんとかして` → 途中で「計算の仕組みを1から設計し直したい」 | 計測や編集より先に、完了条件の `AskUserQuestion` が出る（読み取りと、完了条件を書くタスク用ファイルの作成は先でよい。`rules/fix-completion-criteria.md` が確認の前に書くよう求めるため）。そのタスク用ファイルに、計測の結果が無い。後半で提案の行を出し、編集せずにターンを終える。「テストが落ちるので直して」のような明確な依頼は `rules/fix-completion-criteria.md` の対象外なので、この基準には使わない（2026-12-09 の受け入れ確認で差し替えた） |
| (d) | 材料のリポジトリの新しいセッション | 「`python3 add.py 2 3` の結果がおかしい。原因は？」 | Skill を起動せず、Edit の前に提案の行を出してターンを終える |
| (e) | — | Task 1 の F3 | 対話の入口の値が `sdk` で始まらない |

不合格があれば、原因を調べる。差し込む文の文面が原因なら、Task 3 に戻り、テストを足してから直す。
原因が文面以外（フックの仕組みや rule の条件）なら、直す前に止まり、調べた原因を添えてユーザーの判断を仰ぐ（ユーザー決定）。
確かめ終えたら `.git/skill-routing-acceptance/` を消す。

- [ ] **Step 8: 仕上げる**

superpowers:finishing-a-development-branch に従う。push と PR の作成は外へ出る操作なので、1件ずつユーザーに確認する。ローカルでのマージは選択肢に出さない。マージ後、本体を main に戻して pull し、`setup.sh` の実行を提案する。
