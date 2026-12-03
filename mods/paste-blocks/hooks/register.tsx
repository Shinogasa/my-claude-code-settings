import type { Register } from 'claude-code'

// 貼る先ごとの表示名と枠の色
const TARGETS = [
  { language: 'paste-muse', label: 'Muse', color: 'cyan' },
  { language: 'paste-claudeai', label: 'Claude.ai', color: '#d97757' },
] as const

// 描画の中だけで、フェンスへ移した ▶ 行に付ける見えない印。保存された本文と /copy には入らない。
// 印は見えないので、CodeBlock の hook が効かなくても、移した ▶ 行はブロックの1行目に読める形で残る
const MARK = '\u2063\u2063'

const LANGUAGES = TARGETS.map(t => t.language.replace('paste-', '')).join('|')

// 対応するフェンスの直前（空行1つまで）にある「▶ <AI> ／ <いつ>」の行
const ABOVE = new RegExp(`^(▶ [^\\n]*? ／ [^\\n]+)\\n\\n?(\`\`\`paste-(?:${LANGUAGES}))\\n`, 'gm')

export const register: Register = on => {
  // CodeBlock はターミナル専用なので、返答の書き換えもターミナルだけで行う
  on('ui.render', { component: 'AssistantMessage', surface: 'terminal' }, ($, e, next) => {
    if (!e.props.text.includes('```paste-')) return next(e)
    const text = e.props.text.replace(ABOVE, (_m, line, fence) => `${fence}\n${MARK}${line}\n`)
    return next({ ...e, props: { ...e.props, text } })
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
