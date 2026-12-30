---
name: my-usage
description: Find your lifetime usage
when_to_use: The user asks for their lifetime, all-time or total Claude Code token usage. Not for plan limits or reset times (that is /usage).
license: MIT
metadata:
  author: madebypaul
---

Run this one command, then stop using tools:

```
python -I "${CLAUDE_SKILL_DIR}/usage.py"
```

Only if `python` is not found, run the same command with `python3` instead. If neither is found, tell the user the skill needs Python 3 and stop.

Show its output to the user exactly as it is, as normal markdown, with every bar copied unchanged. Add no analysis unless they ask.
If it prints a "Note:" line, keep it. If it fails, show the error and do not guess a total.
