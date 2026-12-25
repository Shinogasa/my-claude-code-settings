// コマンドの先頭か、区切り（; & | 改行 括弧）の直後にある git だけを見る。echo の引用符の中などは拾わない
const GIT = String.raw`(?:^|[;&|\n(])\s*git\s+(?:-C\s+\S+\s+)?`
const NAME = String.raw`["']?([^\s"';&|()]+)`
const PATTERNS = [
  new RegExp(String.raw`${GIT}switch\s+(?:-c|-C|--create|--force-create)\s+${NAME}`),
  new RegExp(String.raw`${GIT}checkout\s+(?:-b|-B)\s+${NAME}`),
  new RegExp(String.raw`${GIT}worktree\s+add\s[^\n;&|]*?-[bB]\s+${NAME}`),
]

/** コマンドが作るブランチの名前。ブランチを作らないか、名前が変数で読めなければ undefined。 */
export const createdBranch = (command: string): string | undefined => {
  for (const pattern of PATTERNS) {
    const name = pattern.exec(command)?.[1]
    if (name !== undefined && !name.includes('$')) return name
  }
  return undefined
}

/** モデルの返答から作業内容の1行を取り出す。使えない返答なら undefined。 */
export const cleanSummary = (text: string): string | undefined => {
  const line = text.trim().split('\n')[0]?.replace(/^[「"'`]+|[」"'`。]+$/g, '').trim()
  return line ? [...line].slice(0, 40).join('') : undefined
}
