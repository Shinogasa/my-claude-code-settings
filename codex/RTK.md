# RTK - Rust Token Killer (Codex CLI)

**Usage**: Token-optimized CLI proxy for shell commands.

## Rule

Always prefix shell commands with `rtk`.

Exception: never prefix `git log` or `git branch` (including forms such as `git -C <dir> log`).
rtk silently drops merge commits from `git log` and hides remote branches that also exist locally from `git branch -a`, with no notice in the output, so a check can mistake "hidden" for "absent".
Background: `docs/superpowers/specs/2026-12-11-rtk-silent-elision-design.md` in my-claude-code-settings.

Examples:

```bash
rtk git status
rtk cargo test
rtk npm run build
rtk pytest -q
```

## Meta Commands

```bash
rtk gain            # Token savings analytics
rtk gain --history  # Recent command savings history
rtk proxy <cmd>     # Run raw command without filtering
```

## Verification

```bash
rtk --version
rtk gain
which rtk
```
