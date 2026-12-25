// 1つのコマンドの先頭（区切り ; & | 改行 括弧 の直後）にある git だけを見る
const GIT = String.raw`(?:^|[;&|\n(])\s*git\s+(?:-C\s+\S+\s+)?`
const OPTIONS = String.raw`(?:--?[\w-]+(?:=\S+)?\s+)*?`
// 変数や <branch-name> のような見本は、名前として読まない
const NAME = String.raw`["']?([^\s"';&|()<>\\$` + '`' + String.raw`]+)["']?(?=[\s;&|)]|$)`
const CREATES = new RegExp(
  GIT +
    '(?:' +
    [
      String.raw`switch\s+${OPTIONS}(?:-c|-C|--create|--force-create)\s+${NAME}`,
      String.raw`checkout\s+${OPTIONS}(?:-b|-B)\s+${NAME}`,
      String.raw`worktree\s+add\s[^\n;&|]*?-[bB]\s+${NAME}`,
      // 今のブランチの改名。引数が2つの形は、別のブランチの改名かもしれないので見ない
      String.raw`branch\s+(?:-m|-M|--move)\s+${NAME}(?=\s*(?:[;&|)\n]|$))`,
    ].join('|') +
    ')',
  'g',
)

/** 実行されない文章（ヒアドキュメントの本文と、空白を含む引用符の中）を除き、\ で継いだ行をつなぐ。 */
const withoutProse = (command: string): string =>
  command
    .replace(/<<-?\s*["']?([\w.-]+)["']?([^\n]*)\n(?:[\s\S]*?\n)?[ \t]*\1(?=\n|$)/g, ' $2')
    .replace(/\\\n/g, ' ')
    .replace(/"(?:\\[\s\S]|[^"\\])*"|'[^']*'/g, quoted => (/\s/.test(quoted) ? 'Q' : quoted))

/** コマンドが最後に作るブランチの名前。ブランチを作らないか、名前を読めなければ undefined。 */
export const createdBranch = (command: string): string | undefined => {
  const last = [...withoutProse(command).matchAll(CREATES)].at(-1)
  return last?.slice(1).find(name => name !== undefined)
}

/**
 * git の出力から、同じ名前のブランチがあって作れなかったと分かるか。
 * 「|| true」や「| tail」は git の失敗を隠すので、終了コードでは分からない。
 * 「|| git switch <名前>」で既にあるブランチへ移ったときは、名前がもう一度出るので false を返す。
 */
export const failedToCreate = (output: string, branch: string): boolean => {
  const refusal = `a branch named '${branch}' already exists`
  return output.includes(refusal) && !output.replaceAll(refusal, '').includes(`'${branch}'`)
}

/** モデルの返答から作業内容の1行を取り出す。使えない返答なら undefined。 */
export const cleanSummary = (text: string): string | undefined => {
  const line = text.trim().split('\n')[0]?.replace(/^[「"'`]+|[」"'`。]+$/g, '').trim()
  return line ? [...line].slice(0, 40).join('') : undefined
}
