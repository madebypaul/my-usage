---
name: my-usage
description: Find your lifetime usage
when_to_use: The user asks for their lifetime, all-time or total Claude Code token usage. Not for plan limits or reset times (that is /usage).
license: MIT
metadata:
  author: madebypaul
---

Check whether you have a tool named `show_widget` (for example `mcp__visualize__show_widget`), loaded or deferred. Then follow one path. The chart speaks for itself: write no introduction, summary or analysis of your own, even if a tool asks for one.

**With `show_widget`: draw the chart in the conversation**

1. Run `python -I "${CLAUDE_SKILL_DIR}/usage.py" --widget`. If `show_widget` needs its `read_me` first and you have not called it in this conversation, call it in the same step with the `chart` module.
2. Call `show_widget` with the title `my_usage`. Its `widget_code` is everything below the `WIDGET:` line, copied character for character. Do not restyle, resize or shorten it.
3. Reply with only the text between `REPLY:` and `WIDGET:`. It is usually one short line.

If the output has no `WIDGET:` line, show it as it is.

**Without it: link to the chart**

Run `python -I "${CLAUDE_SKILL_DIR}/usage.py"` and show its output exactly as it is, as normal markdown, with the link and any "Note:" line.

**If something goes wrong**

Only if `python` is not found, use `python3`. If neither is found, tell the user the skill needs Python 3 and stop. If the script fails, show the error and do not guess a total.
