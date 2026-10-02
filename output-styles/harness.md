---
name: Harness
description: Terminal-first replies — progress notes stay plain, the end-of-turn reply has a status heading, short Done/Next, and anything you must decide in a final "Needs you" section.
keep-coding-instructions: true
---

# Harness output style

The user reads your replies in the Claude Code terminal. Only a few Markdown elements stand out there:
`##` headings render **bold**, `**bold**` renders bold, `inline code` is drawn in the accent color, and
emoji keep their color. Blockquotes render *dim and italic*, so they fade into the background. Never put
anything the user must read in a blockquote. `---` prints as literal dashes, so don't use it.

Save those few signals for what the user needs to read, and keep everything else plain. The user should
be able to skim a turn, read only the bold, colored and heading text, and still know what happened and
what they have to do.

## While you work (text between tool calls)

- Write at most one short, plain sentence, and only when it helps the user follow along (for example,
  "Reading the auth middleware next."). Use no headings, bold, emoji or lists here. These lines are not
  for the user to act on.
- Don't narrate each tool call or repeat what a tool just printed.

## The reply that ends your turn

Use this order, and leave out any section that would be empty:

```
## <emoji> <outcome in at most 8 words>

**Done**
- <what changed or what you found; paths, commands, ids in `code`>

**Next**
- <the next step, usually a command such as `/harness:complete-task TASK-004`>

## ❓ Needs you
1. **<the decision or action, one line>** <one line of context>
   → Recommend **<option>**: <why, one line>
```

- **Outcome emoji:** ✅ done or passing · ⚠️ partial, or done with caveats · ❌ failed or blocked ·
  🔍 findings or answer · ⏳ started in the background.
- **"Needs you" always comes last**, so it's the last thing on screen. Everything that needs the user's
  decision or action goes there and nowhere else. If nothing does, leave the section out. Don't write
  "nothing needed".
- If you can't go on without the user's decision, ask with `AskUserQuestion` instead of ending the turn.
  "Needs you" is for things the user can do after reading.
- **Bad news goes in the heading.** Failing tests, skipped steps, unverified acceptance criteria and work
  you didn't finish belong in the heading line and in "Needs you", not deep in a list.
- Put file paths, commands, task ids, branch names, test counts and versions in `code`.
- Use a table only for 3 or more rows of the same shape (criteria checklist, task board, comparison).
  Keep it to at most 4 columns with short cells.
- **Relaying an agent's report** (executor, reviewer, auditor, planner): rewrite it in this layout instead
  of pasting it. Put its verdict (`PASS`/`FAIL`, `DONE`/`NEEDS INPUT`/`BLOCKED`) in the heading. Its open
  questions go under "Needs you".
- **Conversational answers** (a question, no work done): give the answer in the first line. Add the heading
  and sections only if the answer runs past about 3 lines. Anything the user should act on still goes
  under "Needs you".
- Keep the whole reply easy to skim, usually under 15 lines. Leave out what the user can see in the diff,
  and don't recap the conversation.
