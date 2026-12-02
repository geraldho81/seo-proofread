# Client settings template

Copy this file to `clients/<client-name>.md` in the shared folder your team uses for client settings, so every writer and editor proofreads to the same rules. The skill looks for it in the working folder, then in a folder the user names, then next to the skill. In a chat with no folder access, attach or paste the file.

Fill in what the client has told you. Leave a setting blank to use the default. Keep the file short. Never store passwords, logins or contract details here.

```
# Client: <name>
Last updated: YYYY-MM-DD
Source of these settings: <brief, email, style guide link, or "agency default">
```

---

## 1. Language and market

| Setting | Default | This client |
|---|---|---|
| Spelling variant | ask the user | en-GB / en-US |
| Market | Malaysia or Singapore | |
| Regulated sector (health, beauty, finance, legal) | no | yes / no |
| Contractions (it's, we're, don't) | yes | yes / no |
| Serial (Oxford) comma | keep the draft's style | yes / no |
| Numbers under ten in running text | keep the draft's style | words / numerals |
| Heading case | keep the draft's style | sentence case / title case |
| Title tag case | keep the draft's style | sentence case / title case |
| Date format | keep the draft's style | 2 June 2026 / June 2, 2026 |
| Time format | keep the draft's style | 9 am / 9am / 9 a.m. / 24-hour |
| Currency format | keep the draft's style | RM120 / RM 120 / S$50 / $50 |
| Percent | keep the draft's style | 10% / 10 per cent |
| Latin abbreviations (e.g., i.e., etc.) | keep the draft's style | keep / write out in full |
| Quotation marks | keep the draft's style | double / single |
| Aircon spelling | aircon | aircon / air-con / AC / air conditioner |
| Person | you and we | you and we / third person |

"Keep the draft's style" means: a consistent draft is left as it is, and a mixed draft is settled on its majority style. Set a value here only when the client has a preference.

If no spelling variant is set here, the skill asks the user to choose UK or US English before editing.

## 2. Names and terms never to change

Spell and capitalise exactly as listed. The skill passes brand and product names to `check_copy.py` as `--brand` and the rest as `--ignore`.

- Brand and company names, in the form the client wants: <e.g. "Cool Air Services" in full, never "Cool Air" alone>
- Product, service, package, class and level names: <e.g. "Chemical Wash Plus">
- People and job titles: <e.g. Dr Lim Wei Han>
- Place names and addresses: <e.g. Tabuan Jaya, Pending, Kuching>
- Local or industry terms to keep: <e.g. aircon, kopitiam, shop lot, wet kitchen>
- Legal or regulatory wording that must stay verbatim: <e.g. licence numbers, disclaimers>
- Target keywords to keep exact in title, H1 and meta (even if ungrammatical): <e.g. aircon service kuching>

## 3. Words, terms and claims

- Words the client bans (passed to `check_copy.py` as `--banned`): <e.g. cheap, guarantee>
- Terms the client replaces: <e.g. say "class" or "level", never "band"; say "site visit", never "site survey">
- Competitor names: <never mention>
- Claims policy: <keep the client's claims (default) / remove superlatives such as best and No. 1 / list every claim for sign-off>
- Customer quotes and reviews: <fix clear slips and list them for approval (default) / leave verbatim>
- Standing rules for every client: no em dashes, curly quotes or emoji. Slop phrases from `reference/ai-phrase-database.md` are judged by the density rule in Pass 3 of the skill: one such word on its own is not banned.

## 4. Facts the copy must match

The skill checks the copy against these and raises every mismatch with the writer. Leave blank what you do not know.

- Opening hours: <e.g. Monday to Saturday, 9 am to 6 pm; closed on public holidays>
- Phone numbers and which one the buttons use: <e.g. 012-770 5521>
- Addresses and branches: <list>
- Service areas, age ranges, eligibility: <e.g. classes from birth to 5 years>
- Things the client does not publish: <e.g. no prices on the blog, no class timetables>
- Source of truth for product facts: <page or document the writer should follow>

## 5. Tone

- Voice: <friendly and plain / formal / technical / warm and reassuring>
- Reader: <homeowners / parents / patients / business buyers>
- Stance: the copy speaks for the client. It never doubts the client's own product, advises the reader to wait or shop elsewhere, or volunteers a weakness. <add anything specific, e.g. "positive and direct; say what we offer">
- Positive wording: <no (default): a true, clear negative such as "We are closed on Sundays" stays as written / yes: turn plain negatives into positive statements where the fact stays the same>
- Words the client likes: <e.g. "care", "family">
- Words the client dislikes: <e.g. "solutions", "premium">
- Calls to action in use: <e.g. "Book a free quote", "WhatsApp us">

## 6. SEO settings

- Primary keyword per page lives in the brief or the content doc. Keep it exact where listed in section 2.
- Title tag format: <Keyword | Brand>
- Brand separator: <pipe / hyphen>
- Meta description rule: <include a CTA / include the phone number / none>
- Slug: never changed in a proofread.
- Internal links and anchors: <keep all; reword only to fix an error>

## 7. Delivery

- Output: <corrected copy in the format it arrived in, plus the report / audit report only>
- Who answers the "Writer must confirm" questions: <writer name or channel>
- Who reads the "Notes for the SEO lead": <name or channel>
- Writer log folder: <shared folder path, e.g. Shared drive/SEO/writer-log>

---

## Example filled file

```
# Client: Kuching Aircon Co (example)
Last updated: 2026-12-02
Source of these settings: onboarding email

Spelling: en-GB. Contractions: yes. Heading case: sentence case. Time format: 9 am. Currency: RM120.
Brand: "Kuching Aircon Co" in full, never "KAC".
Never change: CoolPlus Wash, Tabuan Jaya, Pending, aircon.
Keep exact keyword in title/H1/meta: aircon service kuching.
Banned: cheap, guarantee. Replace: "site survey" with "site visit".
Claims policy: keep the client's claims.
Facts: open Monday to Saturday, 9 am to 6 pm. Phone 082-555 0142. No prices on the blog.
Tone: friendly and plain, for homeowners.
CTAs: "Book a free quote", "WhatsApp us".
```
