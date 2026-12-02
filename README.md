# SEO Proofread

A Claude skill that proofreads SEO web copy, blog posts and website content documents written by non-native English writers. It fixes grammar, spelling and wrong words, removes AI-sounding phrases, checks the copy against the client's settings, and keeps keywords, headings, links and facts as they are. It returns the corrected copy in the same format, Word files included, with a change log, questions for the writer and a score.

Version 2.1 (2 December 2026).

## Install in the Claude app (claude.ai)

1. Download the skill: https://github.com/geraldho81/seo-proofread/releases/latest/download/seo-proofread.zip
2. In Claude, open Customize, then Skills. Click "+", choose "Create skill", then "Upload a skill", and pick the zip.
3. Turn on code execution in Settings, then Capabilities. On a Team or Enterprise plan, an owner turns it on under Organization settings, then Plugins & skills, and can upload the skill once for the whole team.

## Install in Claude Code

You need Git and Python 3.

macOS or Linux:

```
git clone https://github.com/geraldho81/seo-proofread.git ~/.claude/skills/seo-proofread
```

Windows (PowerShell):

```
git clone https://github.com/geraldho81/seo-proofread.git "$env:USERPROFILE\.claude\skills\seo-proofread"
```

If an older copy already sits in that folder, rename or delete it first. Then start a new Claude Code session. To update later, run `git pull` inside that folder.

## Use it

Ask Claude in plain words and attach the file or paste the text:

- "Proofread this page in fix mode. UK English." returns the corrected copy and the report.
- "QA this blog post" returns the report only.

The skill asks for UK or US English when you do not say. Download a Google Doc as a Word file first (File, Download, Microsoft Word).

## Client settings

Keep one settings file per client (`clients/<client>.md`) in a shared folder, so everyone proofreads to the same names, banned words and style. Copy `reference/client-config-template.md` to start one.
