export type SessionName = string

declare module 'claude-code' {
  interface PluginState {
    /** own: この mod がこの会話に最後に付けた名前。再開後も、人が付けた名前と見分けるために残す */
    'auto-rename': { own: SessionName }
  }
}
