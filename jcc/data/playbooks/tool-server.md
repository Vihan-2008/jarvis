# A tool server for AI apps (MCP)

An AI reads the names and descriptions and decides from those alone. Write for that reader. Build the tools that were asked for, plainly, and no machinery around them: use the points below to check, not as a list of features.

1. Start from what a person wants done, not from the service's list of endpoints. A handful of tools that each finish a task are better than forty that mirror an API.
2. Read the current specification and the installed SDK's own documentation before coding; both change. Use the official SDK for the project's language.
3. **Transport**: standard input and output for a program on the same computer. There, print nothing but protocol messages to stdout; logs go to stderr. Streamable HTTP for one that is reached over a network, with sign-in; bind to 127.0.0.1 and check `Origin` if it is only for this computer.

For each tool:
- **Name**: a verb and a thing, `search_orders`. The same words for the same things in all tools.
- **Description**: what it does, when to use it and when not, what comes back. Two or three sentences.
- **Input**: few fields, flat, with types, choices as an enum, limits, defaults, and an example in the description of any field with a format.
- **Answer**: short and readable. Names as well as ids. Page long lists, with a sensible first size and how to get the next part. Leave out what nobody needs, because every word is paid for and crowds the AI's attention.
- **Errors**: returned as a tool error in words that say what to do next: "No order 4471. Use search_orders to find the number." Not a trace, not a bare 400.
- **Hints**: mark read-only, destructive and repeatable tools as such. They are hints; the server itself must still check.

Safety:
- Check every argument as if a stranger had sent it, because a web page the AI has read may have. No shell lines made of arguments, no paths outside the allowed folder, no free-form address to fetch.
- Keys come from the environment, never through a tool's arguments, and never appear in answers or logs.
- What cannot be undone (deleting, sending, paying) is a tool of its own, says so, and first shows what will happen. A change that can be undone needs no extra step.
- If text from strangers comes back, say so once in the tool's description, not in every answer.
- A time limit on anything slow. Cut or page an answer only if it can really grow large.

Test:
- With the MCP Inspector or a small client: list, call each tool rightly, wrongly, with nothing found, with very much found.
- Then with a real AI: ten questions a person would ask, whose answers you know, some needing two or three tools. Read which tool it chose. Fix descriptions first, code second.

Write in the readme: how to add it to an app, which keys it needs, and what each tool may change.
