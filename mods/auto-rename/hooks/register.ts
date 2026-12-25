import type { EngineInterface, Register } from 'claude-code'

import { cleanSummary, createdBranch, failedToCreate } from './branch'

const PROMPT =
  'この会話で進めている作業の内容を、後からセッション一覧で見つけるための日本語の名前にしてください。' +
  '25文字以内の体言止めで、名前だけを1行で返してください。ブランチ名、記号、説明は書かないでください。' +
  'ツールは使わず、すぐに答えてください。'

// 作られたブランチと、作った会話。名前を付けるまで持つ。
// 中断したターンの後に /resume や /clear で会話が変わることがあるので、会話も控えて取り違えを防ぐ
type Created = { branch: string; sessionId: string }
let pending: Created | undefined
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

async function rename($: EngineInterface, { branch, sessionId }: Created): Promise<void> {
  try {
    const before = current
    if (await isNamedByPerson($)) return
    const reply = await $.model.fork({ prompt: PROMPT })
    // 名前を作っている間に、別の会話へ切り替わった場合
    if ((await $.session.id()) !== sessionId) return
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
    // トーストは3行ほどで切れる。前の名前も並べると、新しい名前が最後まで出ない
    $.ui.toast(`セッション名を${before === undefined ? '付けました' : '変えました'}: ${title}`)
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
    if (e.agentId !== undefined || ran.deny !== undefined) return ran
    const branch = createdBranch(e.command)
    if (branch === undefined) return ran
    const output = JSON.stringify(ran.result) ?? ''
    if (failedToCreate(output, branch)) return ran
    // 「ブランチを作る && テスト」の後ろだけが失敗したときは、git の出力でブランチができたことを確かめる
    if (ran.isError && !output.includes(`new branch '${branch}'`)) return ran
    pending = { branch, sessionId: await $.session.id() }
    return ran
  })

  on('tool.call', { tool: 'EnterWorktree' }, async ($, e, next) => {
    const ran = await next(e)
    if (e.agentId !== undefined || ran.deny !== undefined || ran.isError) return ran
    const branch = ran.result.worktreeBranch
    if (branch !== undefined) pending = { branch, sessionId: await $.session.id() }
    return ran
  })

  on('turn.complete', async ($, e, next) => {
    const done = await next(e)
    if (e.agentId !== undefined || e.reason !== 'answer' || pending === undefined) return done
    const created = pending
    pending = undefined
    if (created.sessionId !== (await $.session.id())) return done
    // /rename はターンが終わらないと動かないので、待たずにタイマーへ渡す
    if (isInteractive) await $.clock.after(300, () => rename($, created))
    return done
  })
}
