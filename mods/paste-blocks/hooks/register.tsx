import type { Register } from 'claude-code'

// 貼る先ごとの表示名と枠の色
const TARGETS = [
  { language: 'paste-muse', label: 'Muse', color: 'cyan' },
  { language: 'paste-claudeai', label: 'Claude.ai', color: '#d97757' },
] as const

// 描画の中だけで、フェンスへ移した ▶ 行に付ける見えない印。保存された本文と /copy には入らない。
// 印は見えないので、CodeBlock の hook が効かなくても、移した ▶ 行はブロックの1行目に読める形で残る
const MARK = '⁣⁣'

const LANGUAGES: ReadonlySet<string> = new Set(TARGETS.map(t => t.language))

// 「▶ <AI> ／ <いつ>」の行
const HEADING_LINE = /^▶ .*? ／ .+$/

// フェンスの開き（3つ以上の ` か ~ と、その後ろの info string）
const FENCE_OPEN = /^(`{3,}|~{3,})(.*)$/

// 開いたフェンスと同じ文字が、同じ数以上並んだ行で閉じる
const closes = (line: string, opener: string): boolean =>
  new RegExp(`^${opener[0] === '`' ? '`' : '~'}{${opener.length},}\\s*$`).test(line)

// 外側のフェンスの外にある、対応するフェンスの直前（空行1つまで）の ▶ 行を、印付きでフェンスの1行目へ移す
const moveHeadings = (text: string): string => {
  const out: string[] = []
  let opener: string | null = null

  for (const line of text.split('\n')) {
    if (opener !== null) {
      out.push(line)
      if (closes(line, opener)) opener = null
      continue
    }

    const open = line.match(FENCE_OPEN)
    if (open === null) {
      out.push(line)
      continue
    }

    opener = open[1]
    const isTarget = open[1] === '```' && LANGUAGES.has(open[2])
    const gap = out.at(-1) === '' ? 1 : 0
    const heading = out.at(-1 - gap)
    if (isTarget && heading !== undefined && HEADING_LINE.test(heading)) {
      out.splice(out.length - 1 - gap, 1 + gap)
      out.push(line, `${MARK}${heading}`)
    } else {
      out.push(line)
    }
  }

  return out.join('\n')
}

export const register: Register = on => {
  // CodeBlock はターミナル専用なので、返答の書き換えもターミナルだけで行う
  on('ui.render', { component: 'AssistantMessage', surface: 'terminal' }, ($, e, next) => {
    if (!e.props.text.includes('```paste-')) return next(e)
    return next({ ...e, props: { ...e.props, text: moveHeadings(e.props.text) } })
  })

  for (const target of TARGETS) {
    on('ui.render', { component: 'CodeBlock', props: { language: target.language } }, async ($, e, next) => {
      // 開いた時点は流れるままにし、閉じてから描き替える
      if (!e.props.isClosed) return next(e)

      const [first = '', ...rest] = e.props.source.split('\n')
      const hasLine = first.startsWith(MARK)
      // 移した ▶ 行は書かれたとおりに出す（AI 名がフェンスと食い違っても見えるように）
      const heading = hasLine ? first.slice(MARK.length) : `▶ ${target.label}`
      const body = hasLine ? rest.join('\n') : e.props.source

      const { Box, Text } = $.ui.resolve(e)
      return (
        <Box flexDirection="column" borderStyle="round" borderColor={target.color} paddingX={1}>
          <Text bold color={target.color}>{heading}</Text>
          <Text>{body}</Text>
        </Box>
      )
    })
  }
}
