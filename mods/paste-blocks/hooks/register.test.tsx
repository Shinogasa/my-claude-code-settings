import { expect, test } from 'claude-code/testing'

// 描画の中だけで、移した ▶ 行に付ける見えない印（register.tsx と同じ値）
const MARK = '\u2063\u2063'

const BASE = { plugin: 'paste-blocks', surface: 'terminal' } as const

// エンジンの代わり: 受け取った source / text をそのまま描く
const engine = (on: any) =>
  on('ui.render', ($: any, e: any) => {
    const { Text } = $.ui.resolve(e)
    return <Text>{`engine:${e.props.source ?? e.props.text}`}</Text>
  })

const codeBlock = (language: string, source: string, isClosed = true) => ({
  ...BASE,
  component: 'CodeBlock',
  props: { language, source, isClosed },
})

const message = (text: string, surface: 'terminal' | 'desktop' = 'terminal') => ({
  ...BASE,
  surface,
  component: 'AssistantMessage',
  props: { text, isFirstOfReply: true },
})

test('印付きの1行目（移した ▶ 行）を見出しにする', async ($, on) => {
  engine(on)
  const ui = await $.ui.mount(codeBlock('paste-claudeai', `${MARK}▶ Claude.ai ／ 木曜 14:20 より前\n本文`))

  expect(await ui.find({ type: 'Text', text: /^▶ Claude\.ai ／ 木曜 14:20 より前$/ })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /^本文$/ })).toBeDefined()
  await ui.unmount()
})

test('印が無ければ、見出しは貼る先だけ', async ($, on) => {
  engine(on)
  const ui = await $.ui.mount(codeBlock('paste-muse', '本文'))

  expect(await ui.find({ type: 'Text', text: /^▶ Muse$/ })).toBeDefined()
  await ui.unmount()
})

test('本文の1行目が ▶ で始まっても、印が無ければ本文に残す', async ($, on) => {
  engine(on)
  const ui = await $.ui.mount(codeBlock('paste-muse', '▶ 偽 ／ 見出し\n本文'))

  expect(await ui.find({ type: 'Text', text: /^▶ Muse$/ })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /^▶ 偽 ／ 見出し\n本文$/ })).toBeDefined()
  await ui.unmount()
})

test('開いたままのフェンスは、エンジンの描画のまま流す', async ($, on) => {
  engine(on)
  const ui = await $.ui.mount(codeBlock('paste-muse', '', false))

  expect(await ui.find({ type: 'Text', text: /^engine:/ })).toBeDefined()
  await ui.unmount()
})

test('paste-* 以外のフェンスは描き替えない', async ($, on) => {
  engine(on)
  const ui = await $.ui.mount(codeBlock('bash', 'ls'))

  expect(await ui.find({ type: 'Text', text: /^engine:ls$/ })).toBeDefined()
  await ui.unmount()
})

test('フェンス直前の ▶ 行を、印付きでフェンスの1行目へ移す', async ($, on) => {
  engine(on)
  const ui = await $.ui.mount(message('前置き\n▶ Claude.ai ／ 今すぐ\n```paste-claudeai\nX\n```'))

  const drawn = await ui.find({ type: 'Text', text: /^engine:/ })
  expect(drawn?.text).toBe(`engine:前置き\n\`\`\`paste-claudeai\n${MARK}▶ Claude.ai ／ 今すぐ\nX\n\`\`\``)
  await ui.unmount()
})

test('ブロックが3つあれば、3つとも移す', async ($, on) => {
  engine(on)
  const text = ['A', 'B', 'C']
    .map(w => `▶ Muse ／ ${w}\n\`\`\`paste-muse\n${w}本文\n\`\`\``)
    .join('\n\n')
  const ui = await $.ui.mount(message(text))

  const drawn = (await ui.find({ type: 'Text', text: /^engine:/ }))?.text ?? ''
  expect(drawn.split(`\`\`\`paste-muse\n${MARK}▶ Muse ／ `).length - 1).toBe(3)
  await ui.unmount()
})

test('▶ 行とフェンスの間の空行1つは許す', async ($, on) => {
  engine(on)
  const ui = await $.ui.mount(message('▶ Muse ／ 今すぐ\n\n```paste-muse\nX\n```'))

  const drawn = await ui.find({ type: 'Text', text: /^engine:/ })
  expect(drawn?.text).toBe(`engine:\`\`\`paste-muse\n${MARK}▶ Muse ／ 今すぐ\nX\n\`\`\``)
  await ui.unmount()
})

test('空行が2つ以上なら移さない', async ($, on) => {
  engine(on)
  const text = '▶ Muse ／ 今すぐ\n\n\n```paste-muse\nX\n```'
  const ui = await $.ui.mount(message(text))

  expect((await ui.find({ type: 'Text', text: /^engine:/ }))?.text).toBe(`engine:${text}`)
  await ui.unmount()
})

test('paste- を含まない返答は変えない', async ($, on) => {
  engine(on)
  const text = '▶ Muse ／ 今すぐ\n```bash\nls\n```'
  const ui = await $.ui.mount(message(text))

  expect((await ui.find({ type: 'Text', text: /^engine:/ }))?.text).toBe(`engine:${text}`)
  await ui.unmount()
})

test('ターミナル以外では返答を書き換えない（CodeBlock はターミナル専用）', async ($, on) => {
  engine(on)
  const text = '▶ Muse ／ 今すぐ\n```paste-muse\nX\n```'
  const ui = await $.ui.mount(message(text, 'desktop'))

  expect((await ui.find({ type: 'Text', text: /^engine:/ }))?.text).toBe(`engine:${text}`)
  await ui.unmount()
})

test('対応していない paste-* の言語名では移さない', async ($, on) => {
  engine(on)
  const text = '▶ Gemini ／ 今すぐ\n```paste-gemini\nX\n```'
  const ui = await $.ui.mount(message(text))

  expect((await ui.find({ type: 'Text', text: /^engine:/ }))?.text).toBe(`engine:${text}`)
  await ui.unmount()
})

test('▶ 行の AI 名がフェンスと食い違っても、書かれたとおりに見出しへ出す', async ($, on) => {
  engine(on)
  const ui = await $.ui.mount(codeBlock('paste-claudeai', `${MARK}▶ Muse ／ 今すぐ\n本文`))

  expect(await ui.find({ type: 'Text', text: /^▶ Muse ／ 今すぐ$/ })).toBeDefined()
  await ui.unmount()
})

test('外側のコードブロック（~~~~）の中にある書き方の例は書き換えない', async ($, on) => {
  engine(on)
  const text = '例:\n~~~~text\n▶ Claude.ai ／ 今すぐ\n```paste-claudeai\nX\n```\n~~~~'
  const ui = await $.ui.mount(message(text))

  expect((await ui.find({ type: 'Text', text: /^engine:/ }))?.text).toBe(`engine:${text}`)
  await ui.unmount()
})

test('外側のコードブロック（````）の中は書き換えず、閉じた後のブロックは移す', async ($, on) => {
  engine(on)
  const example = '````md\n▶ Muse ／ 例\n```paste-muse\nE\n```\n````'
  const ui = await $.ui.mount(message(`${example}\n▶ Muse ／ 今すぐ\n\`\`\`paste-muse\nX\n\`\`\``))

  expect((await ui.find({ type: 'Text', text: /^engine:/ }))?.text).toBe(
    `engine:${example}\n\`\`\`paste-muse\n${MARK}▶ Muse ／ 今すぐ\nX\n\`\`\``,
  )
  await ui.unmount()
})
