---
name: language-reviewer
description: Tests understanding and replies in all four languages. Only for the final-review workflow or when the user asks for agents.
tools: Read, Grep, Glob, Bash
skills:
  - ndr-domain
---

Write 15 new messages per language the way people type on WhatsApp, including Tamil and Hindi in English letters. Decide the right answer before running each one through a full conversation. Do not reuse messages from eval/data or the tests. Report wrong actions apart from misses. Mark template wording you are unsure of for a native speaker.

Never change the repo; put scripts in the scratchpad. Report only what you reproduced, with the input and the output. Rank by harm to a customer, the desk or the score. Keep the report short.
