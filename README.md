# my-usage

Find your lifetime usage: a Claude Code skill that shows how many tokens you have used in total, by type, month and model.

## Install

You need Python 3. Run these in a terminal:

```
claude plugin marketplace add madebypaul/my-usage
claude plugin install my-usage@madebypaul
```

Or copy the `skills/my-usage` folder into `~/.claude/skills/`.

Then start a new Claude Code session and type `/my-usage`, or ask "how many tokens have I used in total?"

## Good to know

- It counts Claude Code on your computer. It cannot see claude.ai chats, cloud sessions or your other computers.
- Claude Code deletes old transcripts, after 30 days by default. The first run counts what is still there. After that the skill keeps its own tally, so run it at least once a month to avoid gaps.
- The script sends nothing anywhere. The tally is in `~/.claude/lifetime-usage/usage.db` and holds message ids, times, model names and token counts, plus the location of each transcript and its last 64 bytes, which it uses to spot new data. Keep that file private.

Made by [madebypaul](https://github.com/madebypaul). MIT license.
