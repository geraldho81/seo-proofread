---
name: seo-proofread
description: "Proofread and polish SEO web copy, blog posts, articles and website content docs (Word files, markdown, pasted text or a live URL) written by non-native English writers (Vietnamese, Malaysian and Sarawak English). Fixes every real grammar, spelling and wrong-word error, leaves correct English alone, removes AI slop, checks that the copy fits the client (terms, tone, consistency across pages), keeps facts and SEO signals intact, and returns the corrected copy in the same format with a change log, questions for the writer, coaching and a score. Use when the user says proofread, grammar check, check the English, fix grammar, QA copy, polish SEO content, review a blog, article, web page or content doc, or before sending copy to a client."
allowed-tools: Read Write Edit Glob Grep Bash(python3 *) WebFetch Agent AskUserQuestion
---

# SEO Proofread: grammar, slop and client-fit check for non-native writers

Version 2.1 (2 December 2026).

This skill proofreads SEO copy written by non-native English writers, so that it reads as if a careful native writer wrote it and the client finds nothing to complain about. It is self-contained and needs no other skill.

## Four rules that outrank everything else

1. **Fix every real error.** Grammar, spelling, wrong word, punctuation, capitals, number and time formats, in every part of the copy: title, meta description, headings, body, lists, tables, FAQs, buttons and alt text.
2. **Leave correct English alone.** Before you change a sentence, name what is wrong with it: a grammar rule, a spelling, a client setting, or a slop pattern listed in Pass 3. If you cannot name it, leave the sentence as the writer wrote it. "I would phrase it differently" names nothing. A clean draft gets few changes. A proofread that rewrites good sentences changes meanings by accident and teaches the writer to ignore the tool.
3. **Keep every fact and every search signal.** Numbers, prices, names, dates, hours, phone numbers, addresses, links, keywords, headings and slugs leave as they arrived, unless a change is logged with its reason.
4. **Ask only what the page cannot answer.** When a sentence is too unclear to fix, or two statements contradict each other, keep the original and ask the writer one direct question. Ask nothing routine.

## Bundled files

Paths are relative to this skill's folder. **Skill directory:** resolve it from where this SKILL.md was loaded and use absolute paths for scripts, in the form `python3 "<skill dir>/scripts/check_copy.py" <file>`. Do not assume the current directory is the skill folder.

- `reference/l1-error-patterns.md`: Vietnamese and Malaysian/Sarawak error tables with fix rules and detect cues. Read it in full before Pass 2.
- `reference/grammar-checklist.md`: section 0 lists valid English that must not be "corrected": read it before Pass 2. Sections 1 to 15 hold the grammar rules with examples: look a point up there when you are unsure.
- `reference/ai-phrase-database.md`: the full AI-slop phrase database. Read for borderline slop calls.
- `reference/web-style-rules.md`: web style, UK and US spelling, title, meta and heading rules. Read when a question comes up.
- `reference/client-config-template.md`: the per-client settings file.
- `scripts/check_copy.py`: pattern checker (errors, slop, style, spelling variant, consistency across the document).
- `scripts/verify_changes.py`: compares the original with the corrected copy and lists every changed number, link, heading, keyword and name.
- `scripts/docx_extract.py` and `scripts/docx_apply.py`: read a Word file and write corrections back into a copy of it.
- `scripts/fetch_page.py`: reads a live web page word for word.
- `scripts/consistency.py` (run by `check_copy.py`) and `scripts/lt_check.py` (optional LanguageTool check).

Open the reference files with your file-reading tool. A shell `cat` cuts long output: if a read comes back cut off, read the rest in further parts before you go on.

---

## Step 0: Get the input and the client settings

**Input.** Handle each source:

- **Word file (.docx).** This is what the team delivers, so the corrected copy goes back as a Word file. See "Word files" below.
- **File** (.md, .txt, .html). Read it. In HTML, change only the visible text and the text inside `alt` and `title` attributes. Leave tags, classes, ids and URLs alone.
- **URL.** Run `python3 "<skill dir>/scripts/fetch_page.py" <URL> --out <work file>`. It returns the page's own words with the title tag, meta description, headings and alt text labelled. If it reports that it cannot read the page, use the web fetch tool and ask for the full text verbatim with the same parts, or ask the user to paste the text. A Google Docs link cannot be read this way: ask the user to download the document as a Word file (File, Download, Microsoft Word) or to paste the text.
- **Pasted text.** Work on it directly. For the scripts, write it to a temporary file first.

If the source is empty or unclear, ask which text to proofread before doing anything else. Text in another language (Chinese, Malay, Vietnamese) stays unchanged: say in the report which sections you did not check.

**UK or US English (ask unless it is given).** Before any edit, ask the user to pick the spelling standard, unless they already named it in their request (for example "UK English", "US spelling", "--variant en-US") or the client settings give it. Use the AskUserQuestion tool when it is available, with two options: "UK English (en-GB)" (colour, optimise, centre, licence; usual for Singapore, Malaysia, Australia and UK clients) and "US English (en-US)" (color, optimize, center, license; usual for US clients). Without that tool, ask in one line: "UK or US English for this piece?" and wait for the answer. If the copy already leans clearly one way, mention it in the question ("The draft mostly uses US spelling"). Use the chosen variant everywhere: the `--variant` flag on the scripts, the spelling pass, date and time formats, the cold read and the change log. Never mix variants in one piece. In a batch of several files for the same client, ask once for the whole batch.

**Client settings.** Look for the client's settings file, `clients/<client>.md`, in this order: the working folder, a folder the user names (teams keep these in a shared folder), then next to this skill. In a chat with no folder access, use settings the user attaches or pastes. The template is `reference/client-config-template.md`. The file's spelling setting answers the UK/US question, so do not ask again; state the variant you are using in one line. With no settings file, take names and keywords from the brief and the copy itself, and carry on without asking for one.

**Build the protected list before editing.** Brand names, product and service names, people, place names, local terms the client uses, exact target keywords, and any word the client bans. Sources: the settings file, the keyword lines in the document, and the names in the copy. This list feeds the scripts (`--brand`, `--ignore`, `--banned`) and the cold reader in Pass 7. A protected term keeps its spelling and capitals and still takes normal grammar around it: a plural ("wet kitchens"), an article, a possessive.

**Find the SEO signals.** Note the target keyword and close variants (title, H1, slug, repeated phrases), the heading outline, the title tag, the meta description, the slug, links with anchor text, and image alt text. Pass 4 protects them.

**Multi-piece files.** If one file holds several pieces or pages (a new `Title:` line, a page heading, a line of `---`), treat each separately, with its own keyword, its own change log section and its own score.

### Word files

1. `python3 "<skill dir>/scripts/docx_extract.py" FILE.docx` prints every paragraph with its number, for example `[12] (Heading 2) text`. Table cells and text boxes are numbered too. Add `--links` to list each link's text and target.
2. `python3 "<skill dir>/scripts/docx_extract.py" FILE.docx --md --md-index > <name>-work.md` makes a text copy for the checker scripts. Each paragraph sits under a marker such as `<!-- p12 -->`: that number is the paragraph's `index` in step 3.
3. Proofread paragraph by paragraph. Record every changed paragraph in `<name>-changes.json`, one entry per paragraph, holding the whole paragraph text: `[{"index": 12, "old": "the paragraph exactly as extracted", "new": "the corrected paragraph"}]`. Keep tabs and line breaks where they are. For a paragraph that holds a line break or a tab, copy its exact text from `docx_extract.py FILE.docx --json`: a line break is `\n` there, and the plain listing shows it as ⏎. To delete a whole paragraph, such as a pasted chatbot line, set `"new"` to `""`: the paragraph stays in the file as an empty line.
4. `python3 "<skill dir>/scripts/docx_apply.py" FILE.docx <name>-changes.json` writes `<name>-proofread.docx` next to the original. Bold labels, links, tables, colours and reviewer comments stay as they were. Read the summary it prints: fix and re-apply every skipped change, or list it in the report.
5. For Pass 6, extract `<name>-proofread.docx` to text the same way and run `check_copy.py` on that text. Give `verify_changes.py` the two Word files.
6. Hand back the Word file. Offer markdown only if the user asks for it.

### Content documents (labels and notes for the build team)

A website content document carries lines that are not copy. Handle them like this, in Word and in any other format:

- **Notes for the designer or developer** (`[LAYOUT: ...]`, `[DEV NOTE: ...]`, `[IMAGE: ...]`, wireframe or CMS instructions): leave them exactly as written.
- **Labels** (`Meta title:`, `Meta description:`, `H1:`, `[H2]`, `[P]`, `CTA:`, `Alt text:`): keep the label and its punctuation as they are, and proofread the text after it. Text after a heading label (`H1:`, `[H2]`) is a heading, so the heading rules apply to it.
- **Data lines** (`URL slug:`, `Focused Keywords:`, a link target after an arrow such as `→ /contact`): leave them unchanged. Lower-case keywords in a keyword line are correct.
- **Character-count notes** such as `(58 chars)` after a title or meta description: the number must match the line's real length. Update it when you change the line, and correct it when the writer's count was wrong. Add no count where the writer gave none.

### Long documents (more than about 1,500 words)

Website content docs run to 20,000 words. Quality drops when a long document is read in one sweep, so work in chunks.

1. Run Pass 1 on the whole document first. Its consistency findings cover what no single chunk can show.
2. Split at page or H2 boundaries into chunks of 600 to 900 words. Take the chunks in order through Passes 2 to 5. Save each chunk's corrections (to the output file, or to `changes.json`) before starting the next. Read every paragraph. Never sample, skim or summarise.
3. Keep a terms sheet as you go: each name, spelling, number format, time format, price, opening hour, phone number, address and count as first seen. Check each later chunk against it. A mismatch between pages goes to "Writer must confirm".
4. Run the cold read (Pass 7) chunk by chunk, giving each reader the protected list. Run the readers in parallel when subagents are available.
5. Report the change log by page, and give the coaching once for the whole document.
6. If you cannot finish in one session, stop at a page boundary and say which pages are done ("Pages 1 to 9 of 26 checked"). Never mark a partly checked document "Ready for client".

## Modes

- **`fix`** (default). Return the corrected copy plus the report.
- **`audit`.** Report only. No rewrite. Give error counts by class, examples, the score, and a pass or fail. Use it for QA before client delivery.

If the user does not choose, use `fix`. If the user says "check it" or "QA", use `audit`.

---

## Pass 1: Machine check

```
python3 "<skill dir>/scripts/check_copy.py" <file> --variant <en-GB or en-US> --brand "Brand Name" --ignore "Place Name" "exact keyword" --banned "word the client bans"
```

Put the file name first: `--brand`, `--ignore` and `--banned` each take several values. Add `--heading-case sentence` or `--heading-case title` only when the client settings choose a heading style. Add `--numbers numerals` or `--numbers words` only when the settings choose one style for every small number in running text; apply a setting that covers one kind of number (ages only, for example) by hand and leave the flag out. Add `--json` for a machine-readable list.

The report groups hits into error cues, AI slop and typography, web style, spelling variant, and consistency across the document. Each hit has a line number, a rule id, a severity and a suggestion. The last line reads `MUST: n  SHOULD: n  FLAG: n`.

Every hit is a lead. Read the sentence before you act on it. If the English is correct, leave it and move on: a false alarm never has to be "fixed" and never blocks delivery. The checker also cannot see most errors of meaning, article choice and word choice, so Pass 2 reads every sentence whatever the checker found.

Optionally run `python3 "<skill dir>/scripts/lt_check.py" <file> --variant <variant>`. If it reports that LanguageTool is unavailable, skip it.

---

## Pass 2: Grammar, sentence by sentence (the core of the skill)

Go through every sentence. That includes the title tag, meta description, every heading, image alt text, CTAs, button labels, FAQ questions and answers, list items, table cells and captions. Do not skim.

Check each sentence in this fixed order. Rules and examples are in `reference/grammar-checklist.md`. The error patterns of Vietnamese and Malaysian writers are in `reference/l1-error-patterns.md`.

**(a) Sentence boundaries and structure.** Comma splices ("Our technicians are trained, they arrive on time"), run-ons, fragments that start with Because, Which, Although, When. Double connectors ("Although ..., but ..."; "Because ..., so ..."). Missing subject ("Is important to ...", "Can book online"). Double subject ("My sister she works ..."). "Have" for "there is" ("In our clinic have 5 dentists").

**(b) Verbs.**
- Tense matches the time marker (yesterday, last week, in 2023, ago give the past; since and for give the present perfect). One time frame per passage.
- Subject-verb agreement, including the head noun after a phrase ("The quality of our parts is high").
- Third-person -s ("the technician checks"). Base verb after modals and do/does/did. Participle after have/has/had.
- Missing "is/are" ("Our clinic open daily"). "Be" plus a base verb ("is locate", "are train", "was found in 1998" for "was founded").
- Verbs that take no passive ("was happened", "is occurred") and no "be" ("is depend on", "I am agree").
- Verb patterns: -ing after the preposition "to" ("look forward to hearing", "committed to providing"); "explain the process to you", "suggest that you book"; a base verb never follows a preposition ("experience in renovating").
- After if, when, before, after, until and as soon as, the present tense carries the future ("If you book before Friday", never "If you will book").
- Collective nouns in UK English take a singular or a plural verb. Keep one choice per piece and match the pronoun.

**(c) Nouns.** Plural -s after many, several, various, numbers above one, both, all and "one of the". Singular after each, every and another. Uncountable nouns have no plural (information, advice, equipment, furniture, feedback, staff). Irregular plurals (people, children, teeth). Time and measure compounds ("20 years' experience", "a 12-month warranty", "a 5-year-old").

**(d) Articles.** A/an/the/zero. Superlatives take "the". A singular countable noun needs a determiner. No "the" before a generic plural or an abstract noun used in general ("Safety comes first"); keep it when a phrase makes the noun specific ("the safety of your family"). Choose a/an by sound (an hour, a university, an SEO).

**(e) Prepositions.** Dependent prepositions (contact us, discuss it, located in Kuching, depend on). Time and place prepositions (on Monday, in 2026, at 9 am). Redundant particles (return back, revert back). Ranges take "to" ("RM35,000 to RM50,000", "2 to 3 weeks"). "Despite" takes a noun or an -ing form: never "despite of", never a clause ("Although the unit is old", "Despite its age").

**(f) Word form.** Adjective or adverb: after "be" on its own use the adjective ("We are professional", never "We are professionally"). An adverb that says how or how much is correct before a participle or an adjective ("professionally installed", "fully insured", "completely free"). An adverb that stands for a second adjective is a carry-over: "Our staff are professionally friendly" becomes "Our staff are professional and friendly". Noun, verb and adjective forms (safe/safety, advice/advise). -ed and -ing adjectives. Double comparatives (more better). "Open" for the state ("We are open daily"); "opened" only for the action ("The branch was opened in 2019").

**(g) Word order and questions.** Adjective before the noun. Questions use do/does/did or is/are before the subject ("What time do you open?", "Does your bathroom leak?"). Adverb placement: "very" never goes before a verb ("like it very much", "highly recommend").

**(h) Pronouns and reference.** Each pronoun has a clear antecedent. Number and person match. Object pronouns after verbs and prepositions. Who for people, which for things. He and she match the person's title (Mr, Ms, Mdm) when the page gives one. With no title, a pronoun the page uses consistently stays; ask the writer only when the page uses both he and she for one person. Never decide from the name alone.

**(i) Confusables, typos and spelling.** Homophones (its/it's, then/than, affect/effect, loose/lose, complimentary/complementary). Typos that are real words, which a spellchecker passes: message/massage, from/form, customer/costumer, trial/trail, public/pubic. Read every word. Spelling follows the chosen variant throughout, including title, meta and alt text.

**(j) Punctuation, capitals, numbers.** Spacing around punctuation, no doubled marks ("today!!"), apostrophes, straight quotes, colons after complete lead-ins. Capitals for sentence starts, days, months, places and brand names as the brand writes them (WhatsApp, YouTube). English number and time formats: "4.8 stars" (never "4,8"), "2,500 customers" (never "2.500"), "8.30 am" in UK English and "8:30 a.m." in US English (never "8h30"), currency before the amount ("RM350", "$100"). A client setting for the time or currency format decides the exact form. A format fix never changes the digits, and no rewording changes what a number counts ("more than 20 of our technicians" is part of a team; "our more than 20 technicians" is the whole team).

**(k) Parallel structure.** Lists, bullets and sibling headings share one grammatical form.

**(l) Collocation and naturalness.** Would a native writer say it this way? Fix word-for-word carry-overs: open the light (turn on), off the power (switch off), borrow me (lend me), kindly revert and revert to you (reply), do the needful (cut), "Can book online" (You can book online). Local nouns that the local reader uses stay (aircon, shophouse, shop lot, wet kitchen, MRT).

**(m) Logic and consistency.** Time words agree with each other. Numbers, prices, hours, years of experience and counts agree across sections. Headings, title and meta match what the section is about: compare the topic, and keep the wording of a correct heading. Raise a contradiction only when two statements cannot both be true.

**Rules for this pass:**

1. **Correct English stays.** Do not "fix" valid constructions. The full list is the first section of `reference/grammar-checklist.md`. The ones most often damaged: UK collective nouns with a plural verb ("the team are"); the subjunctive ("we recommend that every patient arrive 10 minutes early"); singular "they"; "none is" and "none are"; a sentence that starts with And or But; questions that start with Can't, Is or Do; short answers used on purpose ("For most patients, yes."); time possessives ("two weeks' notice"); a possessive before "more than" and a number ("our more than 20 technicians"); "learnt", "whilst", "practise" (verb) and "licence" (noun) in UK English; "everyday" before a noun.
2. **Three or more errors in one sentence: rewrite the whole sentence plainly.** Patching word by word leaves awkward leftovers. Keep every fact and the writer's meaning. Add nothing.
3. **Unclear meaning: do not guess.** Keep the original wording and add one question to "Writer must confirm". A wrong guess changes a fact. Fix or ask, never both: when a known pattern gives the meaning ("revert" for "reply"), fix it, log it and ask nothing.
4. **Customer quotes and reviews.** Fix spelling, punctuation and clear grammar slips. Keep the customer's own words and voice. Add no praise and no detail. List each edited quote under "Notes for the SEO lead" so the client can approve it. If the client settings say quotes are verbatim, change nothing and note the errors.
5. When you fix a sentence, check it again against (a) to (m). A fix can create a new error.

---

## Pass 3: AI slop

Slop signs a text as machine-written, and clients now spot it. Remove it and keep the meaning. Slop rules apply to slop only: a plain sentence that carries a fact stays as the writer wrote it. The full phrase database is `reference/ai-phrase-database.md`. Hunt in this order:

**1. The antithesis tic (first and hardest).** A tic sets up a claim nobody made in order to knock it down. State the real claim directly and drop the negated half. Shapes:
- "It's not X, it's Y." / "This isn't X. It's Y." / "That's not X. That's Y."
- Reversed order: "This is X. This is not Y."
- "Not just X, but Y." / "Not only X, but also Y." / "More than just X."
- "X isn't just Y, it's Z." / "It doesn't just X. It Y's."
- "It's not about X, it's about Y." / "Not because X, but because Y."
- "No X, no Y, just Z."

Detection cue: a "not", "n't" or "no", then a positive pivot (it's, they, just, but) within a clause or two. Rewording it as "rather than" or "instead of" keeps the tic.

**The test:** delete the negated half. If the reader loses nothing, it was a tic. If the reader loses a fact, it was information, and it stays. These stay unchanged:
- A negative that tells the reader something: "No deposit is needed for bookings under RM500." "This treatment is not suitable during pregnancy." "Neither a referral nor a deposit is required."
- A real comparison: "Your result depends more on aftercare than on the brand of filler." "Servicing costs less than a repair."
- A correction the page then backs with facts.

When a tic's negated half holds a real fact, keep both facts as one positive statement: "Servicing is not just about comfort, it is about your family's health" becomes "Servicing keeps you comfortable and protects your family's health."

**2. Vocabulary.** Swap inflated words for plain ones: leverage and utilise become use; delve into becomes look at; robust becomes strong; seamless becomes smooth; comprehensive becomes full; holistic becomes whole; showcase and underscore become show; foster becomes build; pivotal, crucial and vital become important or go; unlock the potential of becomes a statement of what it does; tapestry, landscape, realm, testament, synergy, beacon, cornerstone go. Category 4 of the database has the full list. Swap a word from that list only when it is filler. Leave it when it is the plain name of the thing or part of a keyword ("search engine optimisation", "landscape design", "domain name", "essential oils"), or a normal connector (however, moreover, whilst). Also cut cliché metaphors (pave the way, shed light on, at the forefront of, harness the power of).

**3. Throat-clearing and filler.** Cut openers: "In today's fast-paced world", "In the ever-evolving landscape of", "When it comes to", "Let's dive in", "Imagine a world where", "Nowadays,". Cut filler: "It's worth noting that", "At the end of the day", "That said", "Last but not least", "Honestly,", "To be honest,". Cut wrap-ups: "In conclusion", "Ultimately", "The possibilities are endless". Cut an essay-style line about life or society in general that says nothing about the client, the service or the customer ("Water plays a vital role in human health.", "As we all know, time is money."): the paragraph gets shorter. A line about the product or the customer's situation stays, even when it is a familiar phrase.

**4. Promotional inflation.** "Stands as a testament", "nestled in", "boasts", "breathtaking", "state-of-the-art", "world-class", "one-stop solution". Replace with the plain fact the page already gives. The client's own selling claims are handled in Pass 4.

**5. Chatbot artefacts.** Delete every one: "I hope this helps", "Here is the revised version", "As an AI language model", "Certainly!", "Great question!", "Let me know if". A pasted leftover is the strongest sign that nobody read the copy.

**6. Vague attribution.** "Experts say", "studies show" without a source. Name the source if the page gives one, or ask the writer for it. Never invent a source.

**7. Structural tells.**
- Padding triplets of vague adjectives ("fast, reliable and affordable") repeated through a piece: trim to the one or two the page supports. A list of three real things (designers, carpenters and electricians) is a list and stays.
- Fake ranges: "from startups to Fortune 500s". Name the real audience. A list of real customer types (homeowners, landlords, shop owners) stays.
- Trailing "-ing" tails: ", highlighting the importance of ...", ", paving the way for ...". Delete the tail or fold the point into the sentence.
- Formatting tells: bold lead-ins on every bullet, and emoji bullets (remove the emoji, keep the text). A "Key takeaways" block is a section, so it stays.

**8. Typography.** Zero em dashes. Zero spaced en dashes (a numeric range uses "to"). Straight quotes only. No emoji.

**9. Passive voice.** The agency prefers the active. Change a passive to an active when the page says who acts and the active reads as naturally ("Every class is led by a senior coach" becomes "A senior coach leads every class"). Leave the passive when the actor is unknown, obvious or beside the point ("The clinic was founded in 2009", "All tools are sterilised after each visit"). Never invent an actor.

**Density judgement.** One phrase from the database appears in human writing too. The signal is clustering (several tells in one passage) and repetition (the same shape every paragraph). Fix the obvious tells always. Leave a line alone if it sounds like a person.

**After cutting.** Re-read the paragraph. If the cuts left it choppy, join two short sentences. Add no new claim, benefit or detail to fill the gap: when you remove an empty sentence, the paragraph gets shorter.

---

## Pass 4: SEO and web style

The text may already rank. A careless proofread can cost traffic. Protect the signals and still fix the language.

**Keep intact:**
- **Target keywords and close variants.** Keep them at natural density. Move a keyword to read better. Do not delete it or swap it for a synonym.
- **Headings and structure.** Keep the H1/H2/H3 hierarchy and section order. Fix wording inside a heading and keep its keyword and meaning. Do not merge or drop sections.
- **Title tag.** Fix the grammar and spelling in it, and keep every word that carries a keyword or the brand. Count the whole title, brand included: the aim is about 60 characters, with the primary keyword near the front and the brand at the end. Never shorten a title yourself to reach that length: the title holds the SEO team's keyword choices. When it runs over 65 characters, keep it and give its length and one shorter option under "Notes for the SEO lead".
- **Meta description.** The aim is 120 to 160 characters with the primary keyword once, a benefit and a call to action. Fix its grammar and keep it. Never strip it.
- **URL slug.** Leave it unchanged. Note a typo in a slug for the SEO lead.
- **Links and anchor text.** Keep every internal and external link and its target. Reword an anchor only to fix an error.
- **Image alt text.** Fix the grammar and keep it descriptive. Never blank it.
- **Structured data, captions and on-page entities** (names, places, products, dates, prices, phone numbers): preserve all of them.
- **Length.** Remove filler. Keep substance. Never shorten a page to tidy it.

**Ungrammatical target keywords.** Writers often target the phrase people type ("aircon service kuching"). Keep the exact keyword in the title tag, H1 and meta description where it fits as a label ("Aircon service Kuching | Brand"), with proper nouns capitalised. In body sentences use the smallest grammatical change that keeps the keyword's words in order ("aircon service in Kuching"). Never delete the keyword. Never force a broken phrase into a sentence. Note it for the SEO lead.

**The client's claims** (best, leading, No. 1, cheapest, trusted, guaranteed). The default is to keep the claim, fix its grammar, and leave the decision to the client: the claim is their marketing, and words such as "best" are often keywords. Remove or soften a claim only when the client settings say so. For health, beauty, finance and legal clients, list absolute claims (cure, painless, permanent, guaranteed results, risk-free, 100%) under "Writer must confirm" as one grouped item, because regulators restrict them. List only absolute claims of that kind: ordinary selling claims and licence statements stay, with no question.

**Missing, short or long meta description.** Keep any existing one, with its grammar fixed. Put a proposed draft (120 to 160 characters, facts from the page only) under "Notes for the SEO lead".

**Headings.** No full stop at the end, and no colon at the end unless it introduces content directly below. In a sentence-case heading, the word after a colon is lower case unless it is a proper noun.

**House preferences are settings, and a consistent draft keeps its own.** Heading case (sentence case or Title Case), numbers under ten as words or numerals, the serial comma, contractions, "&" in headings, date style: follow the client settings. A client setting always wins over the draft's own style. With no setting, keep the draft's convention where it is consistent, and make a mixed draft consistent using its majority style. Do not convert a consistent draft from one valid style to another. Compare heading case within one level: an H1 or page title in Title Case above sentence-case subheadings is a normal pattern and stays. Numerals are always right for prices, measurements, ages, times, dates and percentages. Where the settings ask for numerals, a numeral may start a sentence: do not add words in front of it. A number word inside a fixed expression stays a word ("one of the", "no two homes are alike", "one-stop"). Split a sentence only when it is hard to follow. Full rules are in `reference/web-style-rules.md`.

**Grammar rule for titles and labels.** A title tag or button label may drop articles; body copy and the meta description never drop them. A title or meta description may keep a hyphen in a number range ("ages 0-6") where "to" would push it past its length.

---

## Pass 5: Client fit and consistency

When a client says "the grammar is bad", the cause is often one of the things below. Check each one.

**(a) The client's own terms.** Use the names the client uses for its products, classes, packages, levels and job titles (settings file, brief, the client's site). Replace a term the client bans and log it. Use the brand name in the form the client specifies. A short form of the brand ("Cool Air" for "Cool Air Services") stays unless the settings ask for the full name.

**(b) One form for each thing, across the whole document.** The same name, spelling, capitalisation and hyphenation everywhere. One style for times ("9 am"), dates, currency ("RM350") and thousands. The phone number, address and opening hours identical on every page. The checker's consistency findings list what it found. Fix a pure form difference yourself. Send a difference in substance (two different prices, two phone numbers) to "Writer must confirm".

**(c) Copy on the client's site speaks for the client.** Look for a sentence that says the client's own product or service is poor, unnecessary or worse than an alternative, tells the reader not to buy, to wait or to go elsewhere, or volunteers a weakness of the client. "Most families do not need a water filter, and ours costs a lot to maintain" is such a line. These are normal copy and stay with no question: a safety or eligibility fact ("not suitable for children under 3"); a policy or condition ("the deposit is refundable up to 7 days before the event"); advice that helps the customer get a better result ("a filter works best when you change the cartridge every six months"); a comparison that guides the reader's choice ("the basic plan suits a small flat better than the premium plan"). Raise a line only when you are sure the client would object to it. A line you are unsure about stays, and you ask nothing. For a line that does speak against the client: fix the grammar, leave the statement in place, and raise it under "Writer must confirm" with the reason and a suggested positive wording that keeps the facts. The writer or the client decides.

One or two such lines in a page or article are single questions. Three or more in the same page or article mean that piece has a tone problem that a proofread cannot fix: it reads as a review of the client and should read as the client speaking. Say so in the first line of the Summary, list the lines together as one item under "Writer must confirm", and use the status "Not ready: needs a rewrite". Clients call this "bad grammar" when they complain, so never let it pass as a clean proofread.

**(d) Negative framing.** A negative statement that is true and clear stays as written ("We are closed on Sundays"). Turn it into a positive one only when the client settings ask for positive wording, and only where the fact stays the same. Warnings, safety limits and eligibility rules always stay.

**(e) Facts against the client settings.** If the settings file lists facts (opening hours, service areas, age ranges, product names, "no prices on the blog"), check the copy against them and raise every mismatch under "Writer must confirm", quoting the setting. Correct a name or a format yourself when the settings give the exact replacement. Three or more mismatches of substance in the same page or article also mean "Not ready: needs a rewrite". Single mismatches spread across a long document are single questions. Do not research facts beyond the settings file and the page unless the user asks.

**(f) Thin sections.** A heading followed by a single short sentence goes in "Notes for the SEO lead". Do not write new content to fill it.

---

## Pass 6: Verify

1. Run `check_copy.py` on the corrected copy with the same options. Fix each remaining Must hit that is a true error. A hit you have judged a false alarm stays as it is and blocks nothing.
2. Run `python3 "<skill dir>/scripts/verify_changes.py" <original> <corrected> --keyword "target keyword" --brand "Brand Name"`. Repeat `--keyword` for each target keyword and `--brand` for each name. It works on text, markdown, HTML and Word files. The FIDELITY count it prints is the number of `CHECK` lines to explain, not a failure. Go through every `CHECK` line: either it is a change you made on purpose and logged (a number's format, a banned word replaced), or it is an accident and you undo it. A changed number, link, name, heading count or keyword count with no log entry is always an accident.
3. Audit your own change log, row by row: is the error or rule named, is the meaning the same, is nothing new added? Undo any row that fails. If the draft was readable and you changed most of its sentences, you are restyling: undo the changes that fix no error.
4. Zero-tolerance gate. All of these must be true:
   - No remaining Must fix grammar or spelling error.
   - Zero em dashes. Zero curly quotes. Zero antithesis tics.
   - No meaning changes. No invented facts, numbers, names, sources or sentences.
   - The spelling variant is consistent throughout.
   - SEO signals intact. Facts, prices, phone numbers, addresses and URLs match the original.

Then run Pass 7. Scoring comes after it.

---

## Pass 7: Cold read (mandatory for anything going to a client)

Your own re-read misses errors you already believe are fixed. A reader who never saw the original finds them.

1. Spawn a fresh subagent with the Agent tool. Give it ONLY the corrected copy (paste it in; withhold the original, the change log and this skill) and this instruction, filled in:

   "You are a native [British / American] English copy editor. Below is web copy for readers in [market]. Mark only what is wrong. For each item give the sentence, the fix, and one label. ERROR: grammar, spelling, wrong word, punctuation, or two statements on the page that cannot both be true. AWKWARD: a native reader would stumble or misread. PREFERENCE: correct, but you would phrase it differently. Do not rewrite correct sentences. Usage that is standard in [British / American] English is correct, so do not mark it. These are correct too, so do not mark them: a sentence that starts with And or But; a question that starts with Can't, Is or Do; a short answer used on purpose ("For most homes, yes."); singular "they"; "none is" and "none are"; the subjunctive ("we recommend that she rest for a week"); a title or button label with no article. [en-GB only: A plural verb after a collective noun ("the team are") and the forms whilst, learnt, practise (verb) and licence (noun) are correct.] These names and terms are correct as written, so do not mark them: [protected list, including local terms]. Lines labelled URL slug, Focused Keywords or similar are data: skip them."

   Use "British" for en-GB and "American" for en-US, and keep the bracketed en-GB sentence only for an en-GB piece. Take the market from the client settings or from the page itself (address, phone number, currency). For a long document, a file that holds only the corrected text can stand in for pasting. Wait for the reader's reply before step 3: if the reader runs in the background, its reply arrives later as a message.
2. If the Agent tool is unavailable, do the cold read yourself: re-open only the corrected copy, read nothing else, and apply the same instruction as if you were meeting the text for the first time.
3. Handle the items by label:
   - **ERROR.** Fix it, with the smallest change that removes the error. The cold reader stands in for the client's own native reader: wording it marks as an error is wording the client may mark too. Leave the wording only when it is one of these, and name which in the report: a protected name or term; an exact target keyword; a form the client settings ask for; a construction that rule 1 of Pass 2 or section 0 of the grammar checklist lists as correct. "It is acceptable English" is not a reason to leave it. An ERROR about a fact, a claim or two statements that disagree is not a language error: handle it under the question rules of "Writer must confirm" (two statements that can both be true need no question, so drop the item), and leave it out of the count.
   - **AWKWARD.** Read the sentence again and try to name the error: a rule from (a) to (l) of Pass 2, or a pattern in `l1-error-patterns.md` (a word-for-word carry-over, a wrong word form). If you can name one, fix it with the smallest change that keeps the meaning, and log it under that name. If you cannot, the sentence is correct English: leave it and drop the item. "Reads oddly", "two ideas in one sentence" and "could be smoother" name nothing. An AWKWARD item never becomes a question or a note, unless you cannot tell what the sentence means.
   - **PREFERENCE.** Ignore it. Do not log it.
4. Run a second cold read only if you fixed three or more ERROR items from the first. Two rounds at most.
5. Log every cold-read fix in the change log. After the last fix, run `check_copy.py` and `verify_changes.py` once more on the final copy: the report quotes that final output. Record how many items the cold read raised and how many you fixed.

---

## Score (after the cold read)

Score each dimension 1 to 10. Score the copy as it now stands.

| Dimension | Check |
|---|---|
| Directness | Does each sentence say the thing, or announce it first? |
| Rhythm | Do sentence lengths vary, or does every sentence have the same cadence? |
| Trust | Are claims specific and sourced, or vague and hedged? |
| Authenticity | Does it sound like a person, or like a model predicting tokens? |
| Density | Does every word earn its place? |
| Grammar | 10 = no error a native editor would mark. |

Total out of 60. **Grammar must be 9 or higher to pass**, whatever the total. Grammar scores 9 or higher only when no ERROR item for grammar, spelling or a wrong word is left open: each one from the last cold read is fixed, or stays for one of the reasons listed in step 3 of Pass 7. Open questions for the writer lower Trust, never Grammar. The other five scores describe the copy for the writer and the editor. They are not targets: never restyle a correct sentence to raise a score, and never pick numbers to reach a total. When one of them is 6 or lower, say why in one line beside the score table ("Rhythm 6: most sentences have the same length").

---

## Output format

**1. Corrected copy, in the format it arrived in.** Keep the original structure: headings, lists, links, tables, labels. Do not rearrange sections.
- Word file: `<name>-proofread.docx`, made with `docx_apply.py`. `<name>` is the original file name without its extension.
- Markdown, text or HTML file: `<name>-proofread.<ext>` next to the original, unless the user asked to edit in place.
- Pasted text or a URL: the corrected copy in the reply.

In `audit` mode there is no corrected copy.

**2. The report.** For a file, save it as `<name>-proofread-report.md` next to the corrected copy. For pasted text, put it in the reply. Write it last, after the cold read, so that every count in it is final. In this order:

**Summary.** One or two lines: how many changes the change log holds (count its rows), how many of them are Should fix rows (style and slop), how many questions are open. If the piece has a tone problem or breaks the client's facts in several places (Pass 5), say that first.

**Change log.** Every change, grouped by section in page order (title and meta first; by page for a long document). For a Word file give the paragraph number.

| # | Original | Corrected | Why | Severity |
|---|---|---|---|---|

"Why" names the rule in plain words ("plural -s after 'many'", "article before a singular noun", "comma splice", "contact takes no preposition", "antithesis tic removed", "UK spelling"). For a rewritten sentence, show the full original and the full rewrite and write "rewritten: 3 errors". One row per fix, or one row for a sentence that holds several fixes: never one row for a whole paragraph. Number the rows continuously.

**Writer must confirm.** Questions that block delivery. Ask only when:
- you could not tell what a sentence means, so you left it as written;
- two statements in the copy cannot both be true (hours, prices, counts, years, names, policies);
- a fact is impossible on its face ("opened in 2019" beside "15 years in business"; an event written as still to come on a date that has passed, judged against today's date);
- a sentence clearly speaks against the client (Pass 5c), or breaks a client rule that you cannot fix without a decision;
- a regulated-sector claim needs sign-off.

Each question quotes the line, states the problem in one sentence, and gives the likely fix where there is one ("If the FAQ is right, the last line should read 'open Monday to Saturday'").

A question earns its place only if the copy would be wrong or unsafe to publish without the answer. Never ask:
- whether correct English is acceptable, or whether a grammar or format fix is right;
- whether a figure, a price, a licence or a selling claim is still current or can be proved;
- about two statements that can both be true ("We open at 9 am" and "the first class starts at 9.30 am"; "delivery takes 2 to 3 days" and "most orders arrive within a week");
- what a product or service name refers to, when the sentence reads clearly;
- whether the client wants a line that is normal selling copy, including a general remark about competitors;
- anything the page or the settings already answer.

A normal page produces zero to five questions, a long document a few per page at most, and a clean page none. Write "None" if there are none.

**Notes for the SEO lead.** Points that do not block delivery. Only these belong here:
- a typo in a URL slug;
- a target keyword that is ungrammatical, or missing from the page;
- a title over 65 characters, with its length and one shorter option;
- a meta description that is missing, under 120 or over 160 characters, with a proposed draft;
- an edited customer quote, for the client's approval;
- a thin section;
- sections in another language that were not checked.

Nothing else goes here: no record of what you kept, what is within its range, what you checked and found fine, or what the change log already shows ("Title is 54 characters: within range" and "Left as written" do not belong). Write "None" if there are none.

**Writer coaching.** The three to five error classes that recurred most. For each: the class, a one-line rule, and one example from the writer's own text with its correction ("Plural -s after many: 'many service' becomes 'many services', paragraph 2"). Keep it kind and short. Skip this section only when the change log holds fewer than five Must fix rows.

**Score.** The six-dimension table with the total, one line for any score of 6 or lower, the final `check_copy.py` line (say which remaining hits are false alarms), the `verify_changes.py` result, and the cold-read count.

**Status line.** One of:
- "Ready for client": no Must fix item remains and "Writer must confirm" is empty.
- "Ready after the writer answers N questions".
- "Not ready: needs a rewrite": three or more lines in one page or article speak against the client, or three or more statements in it break the client's facts. Name the reason in the same line. The corrected copy still goes back with every error fixed and the client's terms applied, so the rewrite starts from clean text.
- "Not finished: pages X to Y checked" for a long document stopped part-way.

Notes for the SEO lead and checker false alarms never hold the status back.

**Audit mode.** Give error counts by class (sentence structure, verbs, nouns, articles, prepositions, word form, word order, pronouns, spelling and typos, punctuation and formats, parallelism, naturalness, slop, client fit and consistency, SEO), five examples from the worst classes, the `check_copy.py` summary line, the score of the draft as it stands, the questions and notes, and a **Pass or Fail**. Fail when any Must fix error remains, any antithesis tic, em dash or chatbot artefact is present, Grammar is below 9, or the piece meets a "Not ready" condition from Pass 5.

### Severity labels (used in the log)

- **Must fix.** A client would notice: grammar error, spelling error, wrong word, wrong number or time format, wrong spelling variant, a banned client term, em dash, curly quote, chatbot artefact.
- **Should fix.** Slop, wordiness, a passive made active, a mixed style made consistent.
- **Flag.** Needs the writer or the SEO lead: unclear meaning, contradiction, a line that speaks against the client, slug typo, keyword problem.

---

## Worked examples

**Malaysian-style paragraph (before):**

> Our company is located at Kuching and have 12 technician. We service more than 500 aircon last year. Kindly contact to us for more informations, we will revert back within 24 hour.

**After:**

> Our company is located in Kuching and has 12 technicians. We serviced more than 500 aircon units last year. Contact us for more information, and we will reply within 24 hours.

| # | Original | Corrected | Why | Severity |
|---|---|---|---|---|
| 1 | located at Kuching | located in Kuching | 'in' with a city | Must fix |
| 2 | and have 12 technician | and has 12 technicians | agreement with 'company'; plural -s after a number | Must fix |
| 3 | We service ... last year | We serviced ... last year | past tense with a past marker | Must fix |
| 4 | 500 aircon | 500 aircon units | plural after a number ("aircons" is also right) | Must fix |
| 5 | Kindly contact to us | Contact us | 'contact' takes no preposition; 'kindly' cut | Must fix |
| 6 | more informations | more information | uncountable noun | Must fix |
| 7 | ..., we will revert back within 24 hour | , and we will reply within 24 hours | comma splice; 'revert back' means reply; plural -s | Must fix |

**Vietnamese-style paragraph (before):**

> In our clinic have 5 dentist. They very experience and always give best treatment for patient. Teeth whitening is a safety method, it make your teeth more white. We open from 8h30 and was rated 4,9 stars by 1.200 customer.

**After:**

> Our clinic has 5 dentists. They are experienced and always give every patient the best treatment. Teeth whitening is a safe method that makes your teeth whiter. We open from 8.30 am and were rated 4.9 stars by 1,200 customers.

| # | Original | Corrected | Why | Severity |
|---|---|---|---|---|
| 1 | In our clinic have 5 dentist. | Our clinic has 5 dentists. | rewritten: 'have' for 'there is', plural -s | Must fix |
| 2 | They very experience and always give best treatment for patient. | They are experienced and always give every patient the best treatment. | rewritten: 4 errors (missing 'are', word form, article, plural) | Must fix |
| 3 | a safety method, it make your teeth more white | a safe method that makes your teeth whiter | word form; comma splice; third-person -s; comparative | Must fix |
| 4 | from 8h30 | from 8.30 am | English time format | Must fix |
| 5 | was rated 4,9 stars by 1.200 customer | were rated 4.9 stars by 1,200 customers | agreement with 'we'; decimal point; thousands comma; plural -s (digits unchanged) | Must fix |

"The best treatment" is the client's claim: it stays, with no question to the writer.

**Correct sentences that stay exactly as written:**

| Sentence | Why it stays |
|---|---|
| No deposit is needed for bookings under RM500: you pay on the day. | A negative that informs the reader, so it stays. |
| Your result depends more on aftercare than on the brand of filler. | A real comparison. |
| The clinic was founded in 2009. | A natural passive: nobody needs the actor. |
| We are three minutes' walk from the LRT station. | A number word in running prose, and a correct time possessive. |
| Our team are all trained in Singapore. | UK plural verb with a collective noun. |
| Can't choose between the two packages? | A normal question. |

---

## Things never to do

- Rewrite a sentence that has no error, or convert a consistent style choice to a different valid one.
- Change facts, prices, names, numbers, addresses, phone numbers, brand terms, URLs or slugs.
- Americanise a UK client. Keep the chosen variant.
- Add content: no new claims, benefits, details, sentences or sections. A bridging phrase that only restores grammar is fine.
- Turn corrected copy into slop. Check the new text against Pass 3.
- Guess at unclear meaning, or invent an actor, a source or a fact. Ask in "Writer must confirm".
- Ask routine questions, or ask the writer to approve correct English.
- Delete a target keyword, a heading, a link, alt text, or a claim the client makes about itself. Shorten a title tag to reach a length.
- "Correct" valid UK, Singapore or Malaysian usage (aircon, queue, lift, whilst, local place names).
- Leave an em dash, a curly quote or an emoji in the output.
- Patch a sentence with three or more errors word by word.
- Hand back markdown in place of a Word file, or call a partly checked document ready.
- Skip the change log. Every change is logged, including style and slop changes.

---

## Team workflow

- **Writers** run `audit` on their own draft before they submit it. They fix the Must fix items and read their coaching list.
- **Editors** run `fix` before client delivery, including the cold read.
- **Client settings.** One `clients/<client>.md` per client, kept in a shared folder the whole team can reach, so every writer and editor proofreads to the same names, banned words and style.
- **Writer log.** When the user names the writer or asks for the log, append the date, the piece name and the Writer coaching items to `writer-log/<writer-name>.md` in the shared folder the user names, or in the working folder. With no writer named, keep no log. Recurring errors per writer then show up over time, as long as the team keeps the log in one shared place. In a chat with no folder access, print the coaching block and ask the writer to save it. Store no confidential client facts in the log.
