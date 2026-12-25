import { expect, mock, test } from 'claude-code/testing'

import { cleanSummary, createdBranch } from './branch'

test('ブランチを作るコマンドから名前を取り出す', async () => {
  expect(createdBranch('git switch -c feat/a')).toBe('feat/a')
  expect(createdBranch('git pull && git checkout -b "fix/b"')).toBe('fix/b')
  expect(createdBranch('git -C /r worktree add /r/w -b docs/c')).toBe('docs/c')
  expect(createdBranch('git switch main')).toBe(undefined)
  expect(createdBranch('echo "git switch -c x"')).toBe(undefined)
  expect(createdBranch('git switch -c "$B"')).toBe(undefined)
})

test('ふだん書く形のコマンドから名前を取り出す', async () => {
  expect(createdBranch('git checkout -q -b feat/a')).toBe('feat/a')
  expect(createdBranch('git switch --no-track -c feat/a origin/main')).toBe('feat/a')
  expect(createdBranch('git switch -c \\\n  feat/a')).toBe('feat/a')
  expect(createdBranch('git worktree add \\\n  /r/w \\\n  -b feat/a')).toBe('feat/a')
  expect(createdBranch('git switch -c a; git switch main; git switch -c b')).toBe('b')
  expect(createdBranch('git branch -m feat/x')).toBe('feat/x')
  expect(createdBranch('git branch -m other feat/x')).toBe(undefined)
})

test('文章の中のコマンドは拾わない', async () => {
  expect(createdBranch("cat > a.md <<'E'\ngit switch -c feat/doc\nE")).toBe(undefined)
  expect(createdBranch("cat > a.md <<'END-DOC'\ngit switch -c feat/doc\nEND-DOC")).toBe(undefined)
  expect(createdBranch('git commit -m "説明\ngit switch -c feat/doc"')).toBe(undefined)
  expect(createdBranch('git switch -c <branch-name>')).toBe(undefined)
  expect(createdBranch("cat > a.md <<'E'\n本文\nE\ngit switch -c feat/a")).toBe('feat/a')
})

test('返答を1行の名前に整える', async () => {
  expect(cleanSummary('「セッション名の自動化」\n補足')).toBe('セッション名の自動化')
  expect(cleanSummary('  ')).toBe(undefined)
})

type Options = { isInteractive?: boolean }

/** 本体の代わりに答えるフックを置き、セッションを始めて、1ターンを流す関数と記録を返す。 */
const setUp = async ($: any, on: any, { isInteractive = true }: Options = {}) => {
  const clock = mock.clock(on)
  // 本体の答え。テストの途中で差し替える
  const engine = {
    tool: { result: {} } as any,
    reply: { isAnswered: true, text: '名前の自動化', usage: {} } as any,
    whileNaming: async () => {},
    sessionId: 'A',
  }
  const renamed: string[] = []
  const toasts: string[] = []
  const forks: string[] = []
  on('session.id', () => ({ value: engine.sessionId }))
  on('session.start', (_: unknown, e: { cwd: string }) => ({ cwd: e.cwd }))
  on('tool.call', () => engine.tool)
  on('classic.UserPromptSubmit', () => ({}))
  on('turn.complete', () => ({ text: 'ok' }))
  on('model.fork', async (_: unknown, e: { prompt: string }) => {
    forks.push(e.prompt)
    await engine.whileNaming()
    return { value: engine.reply }
  })
  on('ui.toast', (_: unknown, e: unknown) => {
    toasts.push(JSON.stringify(e))
    return { value: undefined }
  })
  on('command.run', (_: unknown, e: { args: string }) => {
    renamed.push(e.args)
    return { text: '' }
  })
  await $.session.start({ cwd: '/', surface: isInteractive ? 'terminal' : null, isInteractive })

  const turn = async (call: object, title?: string, reason = 'answer') => {
    await $.classic.UserPromptSubmit({ prompt: 'x', session_title: title })
    await $.tool.call(call)
    await $.turn.complete({
      reason,
      answer: 'ok',
      durationMs: 1,
      turnId: 't',
      isAborted: reason === 'aborted',
    })
    await clock.advance(1000)
  }
  return { engine, forks, renamed, toasts, turn }
}

const bash = (command: string, extra: object = {}) => ({ tool: 'Bash', command, ...extra })

test('ブランチを作ったターンの後にだけ名前を付ける', async ($, on) => {
  const { renamed, turn } = await setUp($, on)
  await turn(bash('git status'))
  expect(renamed).toEqual([])
  await turn(bash('git switch -c feat/a'))
  expect(renamed).toEqual(['名前の自動化 (feat/a)'])
})

test('EnterWorktree で作ったブランチの名前を付ける', async ($, on) => {
  const { engine, renamed, turn } = await setUp($, on)
  engine.tool = { result: { worktreePath: '/r/w', worktreeBranch: 'feat/w', message: '' } }
  await turn({ tool: 'EnterWorktree', name: 'w' })
  expect(renamed).toEqual(['名前の自動化 (feat/w)'])
})

// 以下の「付けない」テストは、同じ手順で付く場合も確かめる。フックが動かなかっただけの空と見分けるため

test('人が付けた名前は上書きしない', async ($, on) => {
  const { renamed, turn } = await setUp($, on)
  await turn(bash('git switch -c feat/a'), '手で付けた名前')
  expect(renamed).toEqual([])
  await turn(bash('git switch -c feat/b'))
  expect(renamed).toEqual(['名前の自動化 (feat/b)'])
})

test('失敗したコマンドでは名前を付けない', async ($, on) => {
  const { engine, renamed, turn } = await setUp($, on)
  engine.tool = { result: 'fatal', isError: true }
  await turn(bash('git switch -c feat/a'))
  expect(renamed).toEqual([])
  engine.tool = { result: {} }
  await turn(bash('git switch -c feat/a'))
  expect(renamed).toEqual(['名前の自動化 (feat/a)'])
})

test('サブエージェントのブランチでは名前を付けない', async ($, on) => {
  const { renamed, turn } = await setUp($, on)
  await turn(bash('git switch -c feat/sub', { agentId: 'a1' }))
  expect(renamed).toEqual([])
  await turn(bash('git switch -c feat/main'))
  expect(renamed).toEqual(['名前の自動化 (feat/main)'])
})

test('名前を作っている間に人が付けた名前を残す', async ($, on) => {
  const { engine, forks, renamed, turn } = await setUp($, on)
  const byPerson = { command: 'rename', args: '手動', origin: { kind: 'composer' } }
  engine.whileNaming = () => $.command.run(byPerson as any) as any
  await turn(bash('git switch -c feat/a'))
  expect(forks.length).toBe(1)
  expect(renamed).toEqual(['手動'])
})

test('モデルが答えなければ知らせる', async ($, on) => {
  const { engine, renamed, toasts, turn } = await setUp($, on)
  engine.reply = { isAnswered: false, reason: 'empty-reply' }
  await turn(bash('git switch -c feat/a'))
  expect(renamed).toEqual([])
  expect(toasts.length).toBe(1)
  expect(toasts[0]).toContain('/rename で付けてください')
})

test('非対話実行では名前を付けない', async ($, on) => {
  const { forks, renamed, turn } = await setUp($, on, { isInteractive: false })
  await turn(bash('git switch -c feat/a'))
  expect(forks).toEqual([])
  expect(renamed).toEqual([])
})

test('再開後も、mod が付けた名前なら次のブランチで変えて知らせる', async ($, on) => {
  // 再開した会話から戻ってきた値。mod の変数は空から始まる
  on('state.get', () => ({ value: { value: '前の作業 (feat/old)', version: 1 } }))
  const { renamed, toasts, turn } = await setUp($, on)
  await turn(bash('git switch -c feat/new'), '前の作業 (feat/old)')
  expect(renamed).toEqual(['名前の自動化 (feat/new)'])
  expect(toasts.length).toBe(1)
  expect(toasts[0]).toContain('セッション名を変えました: 名前の自動化 (feat/new)')
})

test('再開後に人が付け直した名前は変えない', async ($, on) => {
  on('state.get', () => ({ value: { value: '前の作業 (feat/old)', version: 1 } }))
  const { renamed, turn } = await setUp($, on)
  await turn(bash('git switch -c feat/new'), '手で付けた名前')
  expect(renamed).toEqual([])
  await turn(bash('git switch -c feat/new'), '前の作業 (feat/old)')
  expect(renamed).toEqual(['名前の自動化 (feat/new)'])
})

test('/clear で保存した値が消えても、mod が付けた名前なら変える', async ($, on) => {
  on('state.get', () => ({ value: { value: undefined, version: 0 } }))
  const { renamed, turn } = await setUp($, on)
  await turn(bash('git switch -c feat/a'))
  await turn(bash('git switch -c feat/b'), '名前の自動化 (feat/a)')
  expect(renamed).toEqual(['名前の自動化 (feat/a)', '名前の自動化 (feat/b)'])
})

test('付けた名前を、再開後に戻る形で保存する', async ($, on) => {
  const saved: unknown[] = []
  on('state.set', (_: unknown, e: any, next: any) => {
    saved.push([e.value, e.lasts])
    return next(e)
  })
  const { turn } = await setUp($, on)
  await turn(bash('git switch -c feat/a'))
  expect(saved).toEqual([['名前の自動化 (feat/a)', 'transcript']])
})

test('中断したターンのブランチの名前は、同じ会話の次のターンで付ける', async ($, on) => {
  const { renamed, turn } = await setUp($, on)
  await turn(bash('git switch -c feat/a'), undefined, 'aborted')
  expect(renamed).toEqual([])
  await turn(bash('git status'))
  expect(renamed).toEqual(['名前の自動化 (feat/a)'])
})

test('中断したターンのブランチの名前を、切り替えた先の会話に付けない', async ($, on) => {
  const { engine, renamed, turn } = await setUp($, on)
  await turn(bash('git switch -c feat/a'), undefined, 'aborted')
  engine.sessionId = 'B'
  await turn(bash('git status'))
  expect(renamed).toEqual([])
  await turn(bash('git switch -c feat/b'))
  expect(renamed).toEqual(['名前の自動化 (feat/b)'])
})

test('名前を作っている間に会話を切り替えたら、切り替えた先に付けない', async ($, on) => {
  const { engine, forks, renamed, turn } = await setUp($, on)
  engine.whileNaming = async () => {
    engine.sessionId = 'B'
  }
  await turn(bash('git switch -c feat/a'))
  expect(forks.length).toBe(1)
  expect(renamed).toEqual([])
})

test('ブランチを作った後の処理が失敗しても名前を付ける', async ($, on) => {
  const { engine, renamed, turn } = await setUp($, on)
  engine.tool = { result: "Switched to a new branch 'feat/a'\nnpm test: 1 failed", isError: true }
  await turn(bash('git switch -c feat/a && npm test'))
  expect(renamed).toEqual(['名前の自動化 (feat/a)'])
})

test('終了コードが 0 でも、同じ名前のブランチがあって作れなければ名前を付けない', async ($, on) => {
  const { engine, renamed, turn } = await setUp($, on)
  engine.tool = { result: { stdout: "fatal: a branch named 'feat/a' already exists" } }
  await turn(bash('git switch -c feat/a 2>&1 | tail -1'))
  expect(renamed).toEqual([])
  // 作れなくても、既にあるブランチへ移ったなら付ける
  engine.tool = {
    result: { stderr: "fatal: a branch named 'feat/a' already exists\nSwitched to branch 'feat/a'" },
  }
  await turn(bash('git switch -c feat/a || git switch feat/a'))
  expect(renamed).toEqual(['名前の自動化 (feat/a)'])
})
