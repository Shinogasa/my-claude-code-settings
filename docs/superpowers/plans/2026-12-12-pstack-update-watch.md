# pstack の更新の見張り Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `cursor-plugins` のプラグインに、コードを動かす部品のうち確かめ済みの記録に無いものが増えたら、`--accept` で印を付けるまでセッションの開始時に毎回警告する。

**Architecture:** SessionStart（`startup`）のフック `hooks/check-plugin-exec-parts.py` が、キャッシュの今入っている版（`.orphaned_at` の無い版）から部品の種類を集め、`~/.claude/state/plugin-exec-parts/accepted.json` と比べる。同じスクリプトの `--accept` が今の部品で記録を置き換える。見張るだけで、プラグインの動きは変えない。

**Tech Stack:** Python 3 の標準ライブラリだけ。テストは unittest（`bash tests/run.sh`）。

**Spec:** `docs/superpowers/specs/2026-12-11-pstack-update-watch-design.md`

## Global Constraints

- 見る場所: `~/.claude/plugins/cache/cursor-plugins/<プラグイン>/<版>/`。`.orphaned_at`（ファイル）がある版は飛ばす
- 記録: `~/.claude/state/plugin-exec-parts/accepted.json`。形は `{"accepted": {"<プラグイン>": ["<種類>", ...]}}`。単位はプラグインと部品の種類で、版は含めない
- 部品の種類の名前は `hooks`・`mcpServers`・`lspServers`・`monitors`・`bin`・`workflows` の6つに固定する
- 見張りの実行（引数なし）は、警告してもしなくても終了コード0。`source` が `startup` 以外なら何も出さない。標準入力が読めなくても確かめる
- `~/.claude/plugins/cache/` はあるのに、`cache/cursor-plugins/` と `~/.claude/plugins/marketplaces/cursor-plugins/` がどちらも無ければ、入っていないとみなして何も出さない（設計判断2-3）
- 確かめられなかったとき（`~/.claude/plugins/cache/` が無い、clone はあるのに `cache/cursor-plugins/` が無い、見る版が1つも無い、`plugin.json` や記録が読めない）は、問題なしに含めず「確かめられなかった」と警告する
- backlog の項目を消すことと、`--accept` を実行した時点の全部品で記録を置き換えることは、Shinogasa が計画の原則レビュー（2026-12-12）で了承した
- 警告の出力は rtk の見張りと同じ形: `{"systemMessage": msg, "hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": msg}}`
- テストは `HOME` を一時ディレクトリへ向けて動かす。本物の `~/.claude` を読まない・書かない
- `settings.json.template` の登録は既存の形（`if [ -f ~/.claude/hooks/<名前> ]; then python3 ...; else echo '{"systemMessage":...}'; fi`、`timeout` は10）

## Review Focus

1. 同じプラグインに、印の無い版が2つある（更新の途中）: 両方の部品を数え、どちらの版も警告に出る → Task 1 `test_counts_every_current_version`
2. キャッシュに版ではないファイルがある（`.DS_Store` など）: 飛ばして落ちない → Task 1 `test_ignores_stray_files`
3. 記録が JSON としては読めるが形が違う（配列など）: 「確かめられなかった」と警告する → Task 1 `test_unknown_on_broken_state`
4. `plugin.json` が壊れている: そのプラグインは「確かめられなかった」と警告し、ほかのプラグインは確かめる → Task 1 `test_unknown_on_broken_plugin_json`
5. 確かめられない状態で `--accept` を打つ: 空の記録を書いて黙らせず、0以外で終わる → Task 2 `test_accept_refuses_when_unverifiable`

---

### Task 1: 部品を集めて記録と比べ、警告する

**Files:**
- Create: `hooks/check-plugin-exec-parts.py`（実行可能にする）
- Test: `tests/test_check_plugin_exec_parts.py`

**Interfaces:**
- Produces（Task 2 が使う）:
  - `scan(plugins_dir: Path) -> tuple[dict[str, dict[str, set[str]]], list[str]]`: `plugins_dir` は `~/.claude/plugins`。`{プラグイン: {版のディレクトリのパス: 部品の種類の集合}}` と、確かめられなかった理由の一覧を返す。入っていないときは `({}, [])`
  - `PLUGINS_DIR`・`STATE_FILE`（どちらも `Path.home()` から作る）

- [ ] **Step 1: 失敗するテストを書く**

テストの道具: `HOME` を一時ディレクトリにし、`setUp` で `~/.claude/plugins/cache/` と `~/.claude/plugins/marketplaces/cursor-plugins/` を作る（入っている環境の形）。`make_version(plugin, version, entries=(), plugin_json=None, claude_plugin_json=None, orphaned=False)` で版のディレクトリを作る（`entries` の `/` で終わるものはディレクトリ、ほかはファイル）。`run_hook(args=(), raw_input=STARTUP)` は `[sys.executable, HOOK, *args]` を `timeout=10` で動かす。`warning(result)` は終了コード0を確かめ、`systemMessage` を返す。

| テスト | 用意 | 確かめること |
|---|---|---|
| `test_silent_without_parts` | pstack/0.15.51 に `skills/`・`agents/`・`plugin.json`（`{"name": "pstack"}`） | 終了コード0、出力なし |
| `test_warns_on_new_part` | pstack/0.15.51 に `hooks/` | 警告に `pstack`・`0.15.51`・`hooks`・版のディレクトリのパス・`--accept` が入る |
| `test_detects_each_kind` | subTest で1つずつ: `hooks/`→hooks、`.mcp.json`→mcpServers、`.lsp.json`→lspServers、`monitors/`→monitors、`bin/`→bin、`workflows/`→workflows。`plugin.json` と `.claude-plugin/plugin.json` のそれぞれに、欄 `hooks`・`mcpServers`・`lspServers`・`monitors`・`experimental.monitors` | 警告に対応する種類の名前が入る |
| `test_skips_orphaned_versions` | 0.15.50 に `hooks/` と `.orphaned_at`、0.15.51 は部品なし | 出力なし |
| `test_skips_plugin_whose_versions_are_all_orphaned` | other/1.0 に `bin/` と `.orphaned_at`、pstack/0.15.51 は部品なし | 出力なし |
| `test_unknown_when_cache_missing` | clone はあり、`cache/cursor-plugins` を作らない | 警告に `確かめられなかった` |
| `test_unknown_when_plugin_cache_root_missing` | `~/.claude/plugins/cache/` を消す | 警告に `確かめられなかった` |
| `test_silent_when_marketplace_not_installed` | clone を消し、`cache/cursor-plugins` も作らない（`cache/` はある） | 出力なし |
| `test_unknown_when_no_current_version` | pstack の版がすべて `.orphaned_at` 付き | 警告に `確かめられなかった` |
| `test_unknown_on_broken_plugin_json` | pstack の `plugin.json` が `{`、other/1.0 に `bin/` | 警告に `確かめられなかった` と `pstack`、さらに `bin` |
| `test_unknown_on_broken_state` | subTest: 記録が `{`、`[]`、`{"accepted": ["pstack"]}` | 警告に `確かめられなかった` |
| `test_silent_for_accepted_kind` | 記録 `{"accepted": {"pstack": ["hooks"]}}`、pstack に `hooks/` | 出力なし |
| `test_warns_only_on_unaccepted_kind` | 同じ記録で、pstack に `hooks/` と `bin/` | 警告に `bin` が入り、`hooks` の行は無い |
| `test_counts_every_current_version` | pstack/0.15.51 に `hooks/`、pstack/0.15.52 に `bin/`（どちらも印なし） | 警告に両方の版と両方の種類 |
| `test_ignores_stray_files` | `cursor-plugins/.DS_Store` と `cursor-plugins/pstack/.DS_Store`（ファイル）、pstack/0.15.51 は部品なし | 出力なし |
| `test_silent_on_resume` | pstack に `hooks/`、入力の `source` が `resume` | 出力なし |
| `test_checks_even_when_stdin_unreadable` | pstack に `hooks/`、入力が `not json` | 警告が出る |

- [ ] **Step 2: RED を確かめる**

Run: `python3 -m unittest tests.test_check_plugin_exec_parts -v`
Expected: すべて FAIL か ERROR（フックのファイルが無い）

- [ ] **Step 3: `hooks/check-plugin-exec-parts.py` を書く**

- `scan(plugins_dir)`: 入っているかの見分けは Global Constraints の2つの行どおり。プラグインごとに、ディレクトリである版のうち `.orphaned_at` の無いものを見る。すべての版に印があるプラグインは飛ばす。マーケットプレイス全体で見た版が0なら理由を返す。部品の見分けは設計書の設計判断3の表どおりで、`plugin.json` が読めなければそのプラグインの理由を返す
- `load_accepted(state: Path) -> tuple[dict[str, set[str]], str]`: ファイルが無ければ空の記録。読めない・形が違えば理由を返す
- `main()`: rtk の見張りの `main()` と同じく、`source` と標準入力を扱う。記録に無い `(プラグイン, 種類)` と理由を1つの警告にまとめる。警告には版のディレクトリのパスと `python3 ~/.claude/hooks/check-plugin-exec-parts.py --accept` を入れる
- モジュールの docstring に、目的・止めないこと・設計書のパスを日本語で書く（rtk の見張りにそろえる）

- [ ] **Step 4: GREEN を確かめる**

Run: `python3 -m unittest tests.test_check_plugin_exec_parts -v`
Expected: すべて OK

- [ ] **Step 5: コミットする**（RED と GREEN で1回ずつ。メッセージに段階と、失敗した・通ったテストを書く）

---

### Task 2: `--accept` で確かめた印を付ける

**Files:**
- Modify: `hooks/check-plugin-exec-parts.py`
- Test: `tests/test_check_plugin_exec_parts.py`

**Interfaces:**
- Consumes: Task 1 の `scan`・`PLUGINS_DIR`・`STATE_FILE`
- Produces: `accept() -> int`。今の部品で記録を置き換え、記録した内容を標準出力に1行ずつ出して0を返す。`scan` が理由を返したら、記録を書かずに理由を標準エラーへ出して1を返す

- [ ] **Step 1: 失敗するテストを書く**

| テスト | 用意 | 確かめること |
|---|---|---|
| `test_accept_records_current_parts` | pstack に `hooks/` | `--accept` の終了コード0、記録が `{"accepted": {"pstack": ["hooks"]}}`。その後の見張りは出力なし |
| `test_new_kind_after_accept_warns` | 上の後で pstack に `bin/` を足す | 警告に `bin` |
| `test_accept_replaces_record` | 記録 `{"accepted": {"other": ["bin"]}}`、pstack に `hooks/` | `--accept` 後の記録が `{"accepted": {"pstack": ["hooks"]}}` |
| `test_accept_refuses_when_unverifiable` | clone はあり、`cache/cursor-plugins` を作らない | `--accept` の終了コードが0以外、記録のファイルができていない |

- [ ] **Step 2: RED を確かめる**

Run: `python3 -m unittest tests.test_check_plugin_exec_parts -v`
Expected: 新しい4件が FAIL（`--accept` が見張りとして動き、記録ができない）。Task 1 の17件は OK

- [ ] **Step 3: `accept()` を足し、`sys.argv[1:] == ["--accept"]` のときに呼ぶ**。記録の親ディレクトリは作る。種類は並べ替えて書く

- [ ] **Step 4: GREEN を確かめる**

Run: `python3 -m unittest tests.test_check_plugin_exec_parts -v`
Expected: 21件すべて OK

- [ ] **Step 5: コミットする**（RED と GREEN で1回ずつ）

---

### Task 3: SessionStart に登録し、backlog を片付ける

**Files:**
- Modify: `settings.json.template`（SessionStart の `matcher: "startup"` のグループの `hooks` に、rtk の見張りの後ろへ足す）
- Modify: `tests/test_jp_doc_review_wiring.py`（`test_session_start_is_kept` の一覧の末尾に `guarded("check-plugin-exec-parts.py")` と、設計書の名前を書いたコメント）
- Modify: `tasks/backlog.md`（「### P3: autoUpdate で上流の変更が審査なしに入る」の項目を消す。節「pstack プラグインの導入（2026-12-09）の残り」はほかの項目が残るので消さない）
- Test: `tests/test_check_plugin_exec_parts.py`

- [ ] **Step 1: 失敗するテストを書く**: `test_registered_on_startup`（rtk の見張りのテストと同じ形で、`check-plugin-exec-parts.py` を含むグループの matcher が `["startup"]`）と、`test_session_start_is_kept` の一覧の更新

- [ ] **Step 2: RED を確かめる**

Run: `python3 -m unittest tests.test_check_plugin_exec_parts tests.test_jp_doc_review_wiring -v`
Expected: `test_registered_on_startup` と `test_session_start_is_kept` が FAIL

- [ ] **Step 3: `settings.json.template` に登録し、backlog の項目を消す**

- [ ] **Step 4: GREEN と本物の状態を確かめる**

Run: `python3 -m unittest tests.test_check_plugin_exec_parts tests.test_jp_doc_review_wiring -v`
Expected: OK

Run: `echo '{"source":"startup"}' | python3 hooks/check-plugin-exec-parts.py; echo "rc=$?"`
Expected: 出力なし、`rc=0`（今の pstack 0.15.51 は部品を持たず、記録も無い）

- [ ] **Step 5: 全件テスト**

Run: `bash tests/run.sh --all`
Expected: 失敗なし

- [ ] **Step 6: コミットする**（RED と GREEN で1回ずつ）
