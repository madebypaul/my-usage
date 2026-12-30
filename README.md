# my-usage

A Claude Code skill that shows your lifetime token usage. It charts your all-time total by date, with filters for month and model and a view for cost.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/dark.png">
  <img alt="Sample chart of daily token usage, with a month picker, a model picker and a cost view" src="images/light.png">
</picture>

## Install

Requires Python 3.

```
claude plugin marketplace add madebypaul/my-usage
claude plugin install my-usage@madebypaul
```

Start a new session and type `/my-usage`.

## Notes

- Counts Claude Code on your computer only, not claude.ai or cloud sessions.
- Cost is what the tokens would cost at Anthropic's API prices, not what a Claude plan charges. Older messages with missing cache details are estimated.
- The line under the chart compares your cost per day of use with [Anthropic's published figures](https://code.claude.com/docs/en/costs) for companies.
- Claude Code deletes old transcripts after 30 days by default. Run it at least once a month to keep your total complete.
- The script runs locally and sends nothing. Its tally is saved in `~/.claude/lifetime-usage/usage.db`; keep that file private.
