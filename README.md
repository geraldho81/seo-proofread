# SEO Proofread

A Claude skill that proofreads SEO web copy, blog posts and website content documents written by non-native English writers. It fixes grammar, spelling and wrong words, removes AI-sounding phrases, checks the copy against the client's settings, and keeps keywords, headings, links and facts as they are. It returns the corrected copy in the same format, Word files included, with a change log, questions for the writer and a score.

Version 2.1 (2 December 2026).

## Install in Claude Code

Paste this page's link into Claude Code and say "install this skill". Claude runs the steps below.

1. If the folder `~/.claude/skills/seo-proofread` already exists and holds a `.git` folder, update it: `git -C ~/.claude/skills/seo-proofread pull`. If it exists without `.git`, rename it to `seo-proofread-old` first.
2. Otherwise install it: `git clone https://github.com/geraldho81/seo-proofread.git ~/.claude/skills/seo-proofread`
3. Check that `~/.claude/skills/seo-proofread/SKILL.md` exists and that `python3 --version` (or `python --version` on Windows) prints Python 3.
4. Tell the user it is installed, and to start a new Claude Code session if `/seo-proofread` does not appear yet.

You need Git and Python 3. To update later, say "update the seo-proofread skill", or run step 1.

## Install in the Claude app (claude.ai)

The Claude app adds skills only by upload. Download https://github.com/geraldho81/seo-proofread/releases/latest/download/seo-proofread.zip, then open Customize, then Skills, click "+", choose "Create skill", then "Upload a skill", and pick the zip. On a Team or Enterprise plan, an owner can upload it once under Organization settings, then Plugins & skills, and every member gets it.

## Use it

Ask Claude in plain words and attach the file or paste the text:

- "Proofread this page in fix mode. UK English." returns the corrected copy and the report.
- "QA this blog post" returns the report only.

The skill asks for UK or US English when you do not say. Download a Google Doc as a Word file first (File, Download, Microsoft Word).

## Client settings

Keep one settings file per client (`clients/<client>.md`) in a shared folder, so everyone proofreads to the same names, banned words and style. Copy `reference/client-config-template.md` to start one.
