# my-usage

A Claude Code skill that shows your lifetime token usage. It breaks down your all-time total by month, model and type.

```
1.20 billion tokens

BY MONTH
  Sep 2026  ██████                136.0M
  Oct 2026  ██████████            240.0M
  Nov 2026  ███████████████       349.0M
  Dec 2026  ████████████████████  470.0M

BY MODEL
  Opus 5.6    ████████████████████  820.0M
  Sonnet 5.6  ████████              325.0M
  Haiku 5.5   █                      50.0M

BY TYPE
  Re-read from cache  ████████████████████    1.1B
  Saved to cache      ██                     83.7M
  Written by Claude   ▏                      23.9M
  New input           ▏                      11.9M
```

## Install

Requires Python 3.

```
claude plugin marketplace add madebypaul/my-usage
claude plugin install my-usage@madebypaul
```

Start a new session and type `/my-usage`.

## Notes

- Counts Claude Code on your computer only, not claude.ai or cloud sessions.
- Claude Code deletes old transcripts after 30 days by default. Run it at least once a month to keep your total complete.
- The script runs locally and sends nothing. Its tally is saved in `~/.claude/lifetime-usage/usage.db`; keep that file private.
