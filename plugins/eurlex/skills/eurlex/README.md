# eurlex

A usage-guide skill for EU law. Retrieval is done through the
[eurlex MCP server](https://github.com/Honeyfield-Org/eurlex-mcp-server),
and `SKILL.md` teaches Claude how to use that server's tools well —
converting case numbers and ECLIs to CELEX, paging long judgments by
paragraph offset, choosing consolidated versions, and citing correctly.

It also covers what surrounds an act: its preparatory works (the Commission's
proposal with explanatory memorandum, the impact assessment, Parliament's and the
Council's positions, committee opinions) and Commission guidelines, notices and
communications. Not included: Council working documents, trilogue papers,
Parliament's committee reports, and guidelines from the European Data Protection
Board and EU agencies.

Up to version 2.5.4 the server cannot fetch documents whose CELEX number ends in
a parenthesis, such as `52016XC0719(05)`. That is most Commission notices from
before October 2023, Council positions, and some Opinions of the Court (1/17). Claude finds them, but can then only
give you the link.

For a judgment, Claude can also look up the language of the case, the referring
decision, later decisions in the national court, and the Court's own list of
case notes and articles. The last two are incomplete, above all for recent
judgments.

The server cannot search inside the texts. For case law, a small script fills
that gap with a full-text search in the Court's
[InfoCuria](https://infocuria.curia.europa.eu/). It is used only when a question
needs full-text search, and only to find cases: they are read and quoted through
the MCP server. The service behind InfoCuria is undocumented, so this search may
stop working without notice; Claude then says so. Full-text search of
legislation is not covered.

The same script finds pending cases on an act, an article or a topic, by searching
the requests for a preliminary ruling and the other documents in them. A new case can be found this way
only once its documents are published, two to three months after it was lodged.

## Requirements

- **Node.js 20 or newer**, with `npx` on your PATH. Install it from
  [nodejs.org](https://nodejs.org/en/download) first. Without admin rights
  (e.g. a university-managed Windows PC), take the Windows `.zip`, unpack it
  into a folder of your own, and add that folder to your *user* PATH (search
  the Start menu for "Edit environment variables for your account"). Without
  Node.js the server stops at once, and Claude Desktop's MCP log shows
  `spawn npx ENOENT` or "'npx' is not recognized".
- The eurlex MCP server, installed by you — neither the plugin nor the skill
  zip bundles it, so that you keep control of its settings (e.g. tool
  permission defaults) in Claude Desktop. Add it under **Settings →
  Developer → Edit Config** (`claude_desktop_config.json`) and restart
  Claude Desktop. Minimal config:

  ```json
  {
    "mcpServers": {
      "eurlex": { "command": "npx", "args": ["-y", "eurlex-mcp-server"] }
    }
  }
  ```

- Full-text search runs in the cloud sandbox (Python standard library only).
  No packages, no cache directory.

## Layout

```
eurlex/
  SKILL.md    # trigger description + MCP usage guide
  README.md   # this file
  scripts/case_law_search.py   # full-text search of case law and pending cases
```

## Installing as a Claude skill

**Recommended — install as a plugin:**

- *Claude Cowork:* in Claude Desktop, go to **Customize → Plugins → Add
  marketplace**, enter `StianOby/claude-legal-tools`, find `eurlex` and click
  **Install**. Click **Update** on the marketplace later to get new versions.

**Alternative — upload the skill zip (Claude Desktop):**

1. Download the latest `eurlex.zip` from the
   [releases page](https://github.com/StianOby/claude-legal-tools/releases).
2. In Claude Desktop, go to **Customize → Skills**, click **+** →
   **Create skill** → **Upload a skill**, and upload the zip.

## Notes on scope

- EFTA Court / EEA case law → `efta-court`.
- ECtHR case law → `hudoc`.
- Council of Europe treaties → `ets`.
- Norwegian law → `lovdata-api` / `lovdata-pro`.
