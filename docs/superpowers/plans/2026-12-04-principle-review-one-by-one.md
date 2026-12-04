# 原則レビューの問いを1問ずつ聞く 実装計画

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 原則レビューの問いを最大3問にし、原則の短い名前つきで `AskUserQuestion` の1回の呼び出しで聞く（画面には1問ずつ出る）。ユーザーが答えるまで親のAIは案を出さない。

**Architecture:** 非公開の `sakurai-transcripts` で原則に `name` 欄を足して書き出し、設定リポジトリの `principles.json` に反映する。
設定リポジトリでは、レビュワー（`agents/principle-reviewer.md`）の返す形と、フック（`hooks/principle-review.py`）が親に渡す指示文を変える。

**Tech Stack:** Python 3（pytest / unittest）、uv、Markdown のエージェント定義

**Spec:** `docs/superpowers/specs/2026-12-04-principle-review-one-by-one-design.md`

## Global Constraints

- 2つのリポジトリ: `~/garage/sakurai-transcripts`（以下 ST）と `~/garage/my-claude-code-settings`（以下 CS）。CS のブランチは `feat/principle-review-one-by-one`（作成済み）
- ST は作業前に `git switch main && git pull --ff-only` し、`feat/principle-name` を切る（今いる `docs/runbook-sync-principles` は PR #4 でマージ済み）
- `name`: `status: confirmed` の原則で必須、文字列、20字以内（`len()` で数える）
- 問いは最大3問。4件目以降は `- ほかに引っかかった原則: <ID> <名前>、…` の1行。3はユーザーが自分で考えて答えられる上限（ユーザーの判断）。4件目以降を選べる形にしないのは、答える数が増えると惰性で選ぶようになるのをユーザーが心配したため。気になればユーザーが会話で聞けばよい
- 会話で決着済みの問いは、親が聞かずに外し、聞き終えたあとに `決着済みとして外した問い:` として並べる（実物での確認でユーザーが選んだ。当初は各問いに `会話で決着済み（経緯を成果物に足す）` の選択肢を足す案だった）
- 「1問ずつ」は、1回の呼び出しの画面に1問ずつ出ることを指す。問いごとに呼び出しを分けない（計画への原則レビューの問いP17aへのユーザーの答え）
- レビュワーの選択肢は2〜3個（`AskUserQuestion` の上限4個に収まる）。推奨も判断基準も書かない
- `AskUserQuestion` の見出しは `Q<番号> <原則ID>`（12字以内に収まる）
- Task 3〜5 の手順にある「会話で決着済み（経緯を成果物に足す）」の選択肢に関わる記述は、当初の案の記録として残す。今の決定は上の行と設計書に従う
- `agents/` と `hooks/` は CS の本体で作業するパス（`rules/parallel-worktree.md`）。worktree を使わない
- TDD の段階ごとにコミットする（RED・GREEN）

## Review Focus

- 指摘が0件のとき: 問いを出さず、最後の2行（照らした原則・外した原則）だけになる。親が空の `AskUserQuestion` を呼ばないこと → Task 4 の指示文に「問いが無ければ `AskUserQuestion` を呼ばない」を入れ、テストで固定する
- `AskUserQuestion` が使えないホスト（Codex、サブエージェント内）: 今の「要約せずに出す」に戻ること → Task 4 のテストで固定する
- レビュワーが原則集を読めなかったとき: 「原則集を読めないのでレビューできなかった」で止まる今の動きが、新しい形の指示で消えないこと → Task 3 の既存マーカーで固定する
- 名前の欄が無い古い `principles.json` を読んだとき: レビュワーは ID だけで出す → Task 3 の指示文に1文入れる（テストは既存の data テストが欄の存在を保証するので足さない）
- 原則の名前が20字を超えたとき: 書き出しが止まる → Task 1 のテストで固定する

---

### Task 1: ST に `name` 欄の検査と書き出しを足す

**Files:**
- Modify: `~/garage/sakurai-transcripts/src/transcripts/principle_schema.py`（`field_problems`）
- Modify: `~/garage/sakurai-transcripts/src/transcripts/export.py:17`（`PUBLIC_FIELDS`）
- Test: `~/garage/sakurai-transcripts/tests/test_principle_schema.py`、`tests/test_export.py`

**Interfaces:**
- Produces: 定数 `MAX_NAME_LENGTH = 20`（`principle_schema.py`）。書き出した各原則に `"name": str` が入る（`id` の次、`principle` の前）

- [ ] **Step 1: 失敗するテストを書く**

`test_principle_schema.py` の `valid()` に `"name": "自作の名前"` を足し、次を追加する。

```python
def test_name_required_when_confirmed():
    issues = check_record(valid(status="confirmed", name=None), 0)
    assert any("name" in m for m in messages(issues))
    assert check_record(valid(status="candidate", name=None), 0) == []

def test_name_must_be_at_most_20_chars():
    assert any("name" in m for m in messages(check_record(valid(name="あ" * 21), 0)))
    assert check_record(valid(name="あ" * 20), 0) == []
```

`test_export.py` の `test_private_fields_are_dropped_and_theme_is_attached` の期待する欄に `name` を足す（入力の原則にも `name` を持たせる）。

- [ ] **Step 2: RED を確かめる**

Run: `cd ~/garage/sakurai-transcripts && uv run pytest tests/test_principle_schema.py tests/test_export.py -q`
Expected: 上の2テストと export のテストが FAIL

- [ ] **Step 3: コミット（RED）**

- [ ] **Step 4: 実装する**

`field_problems` に、`status == "confirmed"` なら `name` が `is_text` であること、`name` があれば文字列で `MAX_NAME_LENGTH` 以下であることの検査を足す。
メッセージ例: `"status が confirmed のときは name が必須です"`、`f"name は {MAX_NAME_LENGTH} 字以内にしてください"`。
`PUBLIC_FIELDS` の先頭に `"name"` を足す。

- [ ] **Step 5: GREEN を確かめる**

Run: `uv run pytest -q`
Expected: 全件 PASS。ただし `uv run transcripts-principles` は、まだ名前が無いので confirmed 25件で失敗する（Task 2 で埋める）

- [ ] **Step 6: コミット（GREEN）**

### Task 2: 25個の原則に名前を付ける（ユーザー確認つき）

**Files:**
- Modify: `~/garage/sakurai-transcripts/principles/principles.yaml`（confirmed の25件。各 `id:` の次の行に `name:`）

**Interfaces:**
- Consumes: Task 1 の検査
- Produces: 全 confirmed 原則の `name`

- [ ] **Step 1: 名前の案を表にしてユーザーに見せる**

`ID | 名前案 | 本文` の表を会話に出す。名前は原則の中身が分かる言い方で20字以内。分類（theme）の言い回しをそのまま使わない。
ユーザーの直しを受けてから次へ進む。

- [ ] **Step 2: yaml に書き込み、検査を通す**

Run: `uv run transcripts-principles`
Expected: 「完了」・終了コード0

- [ ] **Step 3: コミットし、push して PR を作る**

### Task 3: CS の `principles.json` を更新し、レビュワーの返す形を変える

**Files:**
- Modify: `skills/work-principles/principles.json`（書き出しで生成）
- Modify: `agents/principle-reviewer.md`（`## 返す形`）
- Test: `tests/test_work_principles_data.py`、`tests/test_principle_review_wiring.py`（`ReviewerAgentTests`）

**Interfaces:**
- Consumes: Task 2 の書き出し
- Produces: レビュワーの出力の形（Task 4 の指示文が前提にする）

```
### Q1
- 原則: <ID> <名前>
- 決めること: <選ぶ対象を1文で>
- 箇所: <行番号>行「<1行の引用>」
- 選択肢: <ラベル>: <選んだら何をするか> ／ <ラベル>: <…>
```

- [ ] **Step 1: 失敗するテストを書く**

`test_work_principles_data.py`: `REQUIRED` に `"name"` を足し、`test_name_is_short` で全原則の `len(item["name"]) <= 20` を確かめる。
`ReviewerAgentTests`:
- `test_body_points_to_data_and_reading_rules` の `assertIn("会話で決着済みなら", ...)` を `assertNotIn` に変える
- `test_body_pins_the_key_instructions` のマーカーから `"最大5件"` と `"ユーザーに確かめる疑問文"` を外し、`"最大3問"`、`"### Q1"`、`"決めること:"`、`"選択肢:"`、`"推奨も判断基準も書かない"`、`"ほかに引っかかった原則:"` を足す

- [ ] **Step 2: RED を確かめる**

Run: `python3 -m unittest tests.test_work_principles_data tests.test_principle_review_wiring`
Expected: `name` 関連と ReviewerAgentTests が FAIL

- [ ] **Step 3: コミット（RED）**

- [ ] **Step 4: 実装する**

`cd ~/garage/sakurai-transcripts && uv run transcripts-export --dest ~/garage/my-claude-code-settings/skills/work-principles/principles.json`
`agents/principle-reviewer.md` の `## 返す形` を、設計書「レビュワーが返す形」のとおりに書き直す（`writing-for-agents` skill を読んでから）。
- 冒頭の「会話で決着済みなら…」の1行を消す
- 上の形で重い順に最大3問。決めることは疑問文ではなく選ぶ対象。選択肢は2〜3個、推奨も判断基準も書かない、選んだら何をするかだけ添える。「会話で決着済み」の選択肢は書かない（親が足す）
- 4件目以降は `- ほかに引っかかった原則: <ID> <名前>、…`
- `name` が無い原則は ID だけで書く
- 該当箇所の1行引用、2行以上引用しない決まり、最後の2行、読めないときに止まる決まりは残す

- [ ] **Step 5: GREEN を確かめる**

Run: `python3 -m unittest tests.test_work_principles_data tests.test_principle_review_wiring`
Expected: PASS

- [ ] **Step 6: コミット（GREEN）**

### Task 4: フックの指示文を変える

**Files:**
- Modify: `hooks/principle-review.py`（`review_request`）
- Test: `tests/test_principle_review_hook.py`（`test_spec_commit_is_denied_once_with_reviewer_instruction`）

**Interfaces:**
- Consumes: Task 3 の出力の形

- [ ] **Step 1: 失敗するテストを書く**

`test_spec_commit_is_denied_once_with_reviewer_instruction` に次を足す（既存の `要約せず`、`丸ごと実行し直す`、`&&`、`Agent ツールが使えないとき` のマーカーは残す）。

```python
self.assertIn("AskUserQuestion", reason)
self.assertIn("見出しは Q<番号> <原則ID>", reason)
self.assertIn("会話で決着済み（経緯を成果物に足す）", reason)
self.assertIn("ユーザーが答えるまで、自分の案・推奨・解説を出さない", reason)
self.assertIn("問いが無ければ AskUserQuestion を呼ばない", reason)
self.assertIn("AskUserQuestion が使えないときは、返ってきた問いを要約せずにユーザーへ出す", reason)
```

- [ ] **Step 2: RED を確かめる**

Run: `python3 -m unittest tests.test_principle_review_hook -k test_spec_commit_is_denied_once`
Expected: FAIL

- [ ] **Step 3: コミット（RED）**

- [ ] **Step 4: 実装する**

`review_request` の「返ってきた問いは要約せずにユーザーへ出す。…」の行を、次の内容の行に置き換える。
- 返ってきた問い（`### Q<番号>`）を、AskUserQuestion の1回の呼び出しにまとめて聞く。見出しは Q<番号> <原則ID>、問いの欄は原則の名前・空行・決めること・箇所、選択肢はレビュワーのものを言い換えずに載せ、最後に「会話で決着済み（経緯を成果物に足す）」を足す
- ユーザーが答えるまで、自分の案・推奨・解説を出さない。問いが無ければ AskUserQuestion を呼ばない
- 「ほかに引っかかった原則」と最後の2行は、聞き終えたあとでそのまま見せる。直すかどうかはユーザーが決める
- AskUserQuestion が使えないときは、返ってきた問いを要約せずにユーザーへ出す

- [ ] **Step 5: GREEN を確かめる**

Run: `python3 -m unittest tests.test_principle_review_hook tests.test_principle_review_wiring`
Expected: PASS

- [ ] **Step 6: コミット（GREEN）**

### Task 5: ADR 0028 への追記、backlog の整理、実物での確認

**Files:**
- Modify: `docs/adr/0028-work-principles-delivery.md`（末尾に `## 追記（2026-12-04）`）
- Modify: `tasks/backlog.md`（「原則レビューで、何に引っかかったのかが一目で分からない」を消す）

- [ ] **Step 1: ADR 0028 に追記する**

「会話で決着済みなら…」の1行を、各問いの決まった選択肢へ移したこと、理由（毎回同じ文で読み飛ばされていた）、設計書へのリンク。

- [ ] **Step 2: backlog から解決した項目を消す**

- [ ] **Step 3: 全件テスト**

Run: `python3 -m unittest discover -s tests -q`
Expected: PASS（`codex/hooks.json` に Orca の未コミットの変更があると `test_codex_model_switch_runtime` の1件が落ちる。その場合はそれと分かる形で報告する）

- [ ] **Step 4: 実物で確かめる**

親のAI（このセッション）が、フックの指示文どおりに次の3つを実際に行い、ユーザーに見てもらう（原則レビューの問いP07aへのユーザーの答え）。
- `plan`: この計画ファイルで `principle-reviewer` を起動し、`AskUserQuestion` で聞く。読みやすさをユーザーに確かめる
- `spec`: 設計書で同じことをする
- 指摘0件: 問いの無いレビュワーの出力（最後の2行だけ）を受けたとして、`AskUserQuestion` を呼ばずに2行を見せる

- 新しいセッション: このセッションのレビュワーは起動時の定義のまま動くので、新しく始めたセッションで spec か plan を1回コミットし、フックから `AskUserQuestion` までの流れを見る（計画への原則レビューの問いP07aへのユーザーの答え）

- [ ] **Step 5: コミットし、push して PR を作る**（ST の PR へのリンクを本文に書く）
