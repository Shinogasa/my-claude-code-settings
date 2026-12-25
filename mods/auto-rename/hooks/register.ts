import type { EngineInterface, Register } from 'claude-code'

import { cleanSummary, createdBranch } from './branch'

const PROMPT =
  'この会話で進めている作業の内容を、後からセッション一覧で見つけるための日本語の名前にしてください。' +
  '25文字以内の体言止めで、名前だけを1行で返してください。ブランチ名、記号、説明は書かないでください。' +
  'ツールは使わず、すぐに答えてください。'

// このターンで作られたブランチ。名前を付けるまで持つ
let pending: string | undefined
// 人が付けた名前を上書きしないために、今の名前と、この mod が付けた名前を分けて持つ。
// own は /clear の後も残るが、再開すると消える。保存した値（OWN）はその逆なので、両方で見分ける
let current: string | undefined
let own: string | undefined
const OWN = { plugin: 'auto-rename', key: 'own' } as const
// claude -p などの非対話実行では、名前のためにモデルを呼ばない
let isInteractive = false

// $ を受け取る関数は、ファイルの最上位に置く（claude plugin validate が、内側の関数へ渡すことを認めない）
async function isNamedByPerson($: EngineInterface): Promise<boolean> {
  if (current === undefined || current === own) return false
  return current !== (await $.state.get(OWN)).value
}

async function rename($: EngineInterface, branch: string): Promise<void> {
  try {
    const before = current
    if (await isNamedByPerson($)) return
    const reply = await $.model.fork({ prompt: PROMPT })
    const summary = reply.isAnswered ? cleanSummary(reply.text) : undefined
    if (summary === undefined) {
      $.ui.toast(`セッション名を作れませんでした。/rename で付けてください（${branch}）`)
      return
    }
    // 名前を作っている間に、人が /rename した場合
    if (current !== before) return
    const title = `${summary} (${branch})`
    await $.command.run({ command: 'rename', args: title })
    own = title
    current = title
    await $.state.set(OWN, title, { lasts: 'transcript' })
    $.ui.toast(
      before === undefined
        ? `セッション名を付けました: ${title}`
        : `セッション名を変えました: ${before} → ${title}`,
    )
  } catch (error) {
    $.ui.toast(`セッション名を付けられませんでした: ${String(error).slice(0, 120)}`)
  }
}

export const register: Register = on => {
  on('session.start', ($, e, next) => {
    isInteractive = e.isInteractive
    return next(e)
  })

  on('classic.UserPromptSubmit', ($, e, next) => {
    current = e.session_title
    return next(e)
  })

  on('command.run', { command: 'rename' }, ($, e, next) => {
    const isOwn = e.origin.kind === 'plugin' && e.origin.name === $.plugin.name
    if (!isOwn) current = e.args || '(手動)'
    return next(e)
  })

  on('tool.call', { tool: 'Bash' }, async ($, e, next) => {
    const ran = await next(e)
    // サブエージェントのブランチは、この会話の作業とは限らない
    if (e.agentId === undefined && ran.deny === undefined && !ran.isError) {
      pending = createdBranch(e.command) ?? pending
    }
    return ran
  })

  on('tool.call', { tool: 'EnterWorktree' }, async ($, e, next) => {
    const ran = await next(e)
    if (e.agentId === undefined && ran.deny === undefined && !ran.isError) {
      pending = ran.result.worktreeBranch ?? pending
    }
    return ran
  })

  on('turn.complete', async ($, e, next) => {
    const done = await next(e)
    if (e.agentId !== undefined || e.reason !== 'answer' || pending === undefined) return done
    const branch = pending
    pending = undefined
    // /rename はターンが終わらないと動かないので、待たずにタイマーへ渡す
    if (isInteractive) await $.clock.after(300, () => rename($, branch))
    return done
  })
}
