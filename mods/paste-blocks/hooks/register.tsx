import type { Register } from 'claude-code'

// 貼る先ごとの表示名と枠の色
const TARGETS = [
  { language: 'paste-muse', label: 'Muse', color: 'cyan' },
  { language: 'paste-claudeai', label: 'Claude.ai', color: '#d97757' },
] as const

// 描画の中だけで「いつ」をフェンスへ運ぶ印。保存された本文と /copy には入らない
const MARK = '⁣when⁣'

// フェンスの直前（空行1つまで）にある「▶ <AI> ／ <いつ>」の行
const ABOVE = /^▶ [^\n]*? ／ ([^\n]+)\n\n?(```paste-[^\s`]+)\n/gm

export const register: Register = on => {
  // 返答の描画用 text だけを書き換え、直前の行を印付きでフェンスの1行目へ移す
  on('ui.render', { component: 'AssistantMessage' }, ($, e, next) => {
    if (!e.props.text.includes('```paste-')) return next(e)
    const text = e.props.text.replace(ABOVE, (_m, when, fence) => `${fence}\n${MARK}${when}\n`)
    return next({ ...e, props: { ...e.props, text } })
  })

  for (const target of TARGETS) {
    on('ui.render', { component: 'CodeBlock', props: { language: target.language } }, async ($, e, next) => {
      // 開いた時点は流れるままにし、閉じてから描き替える
      if (!e.props.isClosed) return next(e)

      const [first = '', ...rest] = e.props.source.split('\n')
      const hasWhen = first.startsWith(MARK)
      const heading = hasWhen ? `▶ ${target.label} ／ ${first.slice(MARK.length)}` : `▶ ${target.label}`
      const body = hasWhen ? rest.join('\n') : e.props.source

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
