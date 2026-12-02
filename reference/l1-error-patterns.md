# L1 error patterns: Vietnamese and Malaysian / Sarawak English writers

Use this file in Pass 2 (grammar). Each row gives the pattern, a wrong and a corrected example, the fix rule, and the cue that finds it. "Freq" marks how often the error appears in edited web copy and in learner-corpus studies:

- **F** = frequent. Expect it in most pieces. Check every sentence for it.
- **P** = attested in practice (agency and workplace English). Appears often enough to scan for.
- **R** = rare in edited web copy. Common in chat and speech. Fix when found.

The "Rule id" column names the `check_copy.py` rule that finds the cue. A blank means the checker has no cue and the error needs a human read.

Sections: A Vietnamese. B Malaysian and Sarawak. B2 Malaysian and Singapore lexis. S Shared by both groups. C Top ten. D Fix rules. E Unfamiliar sentences.

Before you log any row here, check `grammar-checklist.md` section 0 (valid English that must not be "corrected").

Never patch a sentence word by word when it holds 3 or more errors. Rewrite the whole sentence in plain English and keep the writer's meaning.

---

## Why these errors happen (short version)

**Vietnamese.** Vietnamese has no verb inflection (no -s, -ed, -ing), no articles, no plural marker on nouns after a number or quantifier, and often drops the verb "to be" before adjectives. Writers carry this over. Result: bare verbs, missing "a/the", missing plural -s, missing "is/are". Vietnamese also puts the adjective after the noun, uses "have" (có) for existence, builds topic-comment sentences, chains verbs with no linker and pairs connectors (Tuy ... nhưng, Vì ... nên). Number formats follow Vietnamese convention: decimal comma, dot for thousands, 8h30 for times.

**Malaysian and Sarawak.** Malaysian English (Manglish) borrows from Malay, Chinese dialects and Tamil. Malay has no tense, no plural -s and no copula before adjectives, so tense, agreement and "is" are lost the same way. Malay and Chinese also pair connectors (Walaupun ... tetapi, 虽然 ... 但是). Spoken particles (lah, lor, mah) and calques (open the light, borrow me) leak into written work. Sarawak writers share these features; some add calques from Iban and local Chinese dialects. The same cues find them. A second source is workplace formulae taken from older business-letter English: "kindly revert", "do the needful", "please be informed".

---

## A. Vietnamese L1 patterns

| # | Freq | Error | Wrong | Corrected | Fix rule | Detect cue | Rule id |
|---|---|---|---|---|---|---|---|
| V1 | F | Tense not marked | Our dentist fix the tooth yesterday. | Our dentist fixed the tooth yesterday. | Match the verb to the time marker. Past marker means past tense. | yesterday, last week/month/year, ago, in 2023 + base verb | L1-TENSE |
| V2 | F | Mixed tense in a paragraph | We install the unit last week and test it today. | We installed the unit last week and tested it today. | Keep one time frame per passage. Switch only when the time changes. | tense switching inside one story or case study | L1-TENSE (partial) |
| V3 | F | Third-person -s dropped | The technician check every filter. | The technician checks every filter. | Singular he/she/it subject takes -s in the present simple. | singular subject + bare verb | L1-3SG |
| V4 | F | Plural -s dropped | We offer many service for home owner. | We offer many services for homeowners. | Plural after many, several, various, two to ten, both. | quantifier + singular noun | L1-QUANT |
| V5 | F | Article omitted | We provide best treatment in town. | We provide the best treatment in town. | Superlatives take "the". A singular countable noun needs a/an/the/my/our. | superlative or singular count noun with no determiner | |
| V6 | F | Wrong or extra article | The regular servicing is important for the safety. | Regular servicing is important for safety. | No "the" before a generic plural or an abstract noun used in general. | "the" before generic plurals and abstract nouns | |
| V7 | F | Subject-verb agreement | Our services includes cleaning. | Our services include cleaning. | The verb agrees with the head noun. The nearest noun does not decide it. | plural subject + -s verb | L1-SVA |
| V8 | F | Missing copula | Our clinic open daily. / The price very low. | Our clinic is open daily. / The price is very low. | Every clause needs a verb. Adjective alone is not a predicate. | subject + adjective, no verb | |
| V9 | P | Adjective after the noun | We sell filter new. | We sell new filters. | English adjectives come before the noun. | noun + adjective | |
| V10 | F | "Have" for "there is/are" | In our clinic have 5 dentists. | There are 5 dentists in our clinic. / Our clinic has 5 dentists. | Existence: there is/are. Possession: subject + has/have. | "In/At X have" at sentence start | L1-THERE-HAVE |
| V11 | F | Missing dummy "it" | Is important to clean aircon. | It is important to clean your aircon. | English needs a subject. Use "It is ... to ...". | statement (no "?") that starts with Is/Was + adjective. "Is your aircon leaking?" is a normal question. | L1-IS-IMPORTANT |
| V12 | F | Preposition errors | Contact to us. / Discuss about it. | Contact us. / Discuss it. | Learn the verb with its preposition. See grammar-checklist.md section 5. | contact to, discuss about, reach to, return back | L1-PREP-* |
| V13 | P | Time and place prepositions | We open in Monday. | We open on Monday. | on + day, in + month/year, at + clock time. | in + weekday; at + month or year | L1-IN-DAY, L1-AT-YEAR |
| V14 | F | Uncountable noun pluralised | informations, advices, equipments, furnitures | information, advice, equipment, furniture | Mass nouns have no plural and take no "a". | word list; a/many + mass noun | L1-UNCOUNT |
| V15 | F | Comma splice or run-on | Our technicians are trained, they arrive on time. | Our technicians are trained. They arrive on time. | Two full clauses need a full stop, semicolon or a conjunction. | comma joining two full clauses | |
| V16 | F | Sentence fragment | Because we use safe materials. | We use safe materials, so the work is safe. | A clause starting Because/Which/Although/When needs a main clause. A short "Because ..." answer under a "Why ...?" heading is fine. | sentence starts Because/Which/Although | |
| V17 | F | Wrong word form | It is a safety method. / We are professionally. / Our staff are professionally friendly. | It is a safe method. / We are professional. / Our staff are professional and friendly. | Use an adjective after "be". An -ly word that stands for a second adjective becomes that adjective, joined with "and". A noun before a noun is often right (safety helmet, luxury condo): change it only when the sense needs the adjective. | -ly after is/are; noun where the adjective is meant | L1-BE-LY |
| V18 | P | Passive errors | The teeth is whitening by laser. | The teeth are whitened by laser. | Passive is be + past participle (-ed/-en). Check agreement of "be". | be + -ing used as a passive | |
| V19 | P | Double marking | able to can; more better | can; better | One modal. One comparison marker. | more + -er; can able to | L1-ABLE-CAN, L1-DOUBLE-COMPARATIVE |
| V20 | P | Calques from Vietnamese | open the aircon; Welcome you come. | turn on the aircon; We welcome you. | Replace with the English collocation. Flag if unsure of intent. | collocation check | L1-CALQUE-OPENCLOSE |
| V21 | P | Pronoun mismatch | Our team do their best to satisfy it. | Our team does its best to help you. | Pronoun matches its antecedent in number and person. (UK "Our team do their best" is also right.) | antecedent mismatch | |
| V22 | F | Question word order | How much it costs? | How much does it cost? | wh-word + do/does/did + subject + base verb. | wh + subject + verb, no auxiliary | |
| V23 | P | Redundancy | return back; revert back; each and every | return; reply (where "revert back" means reply: see M13); each | Cut the word that repeats the meaning. | doubled meaning | L1-REDUND-* |
| V24 | P | Register | Our clinic is so cheap, so you must come. | Our prices are low, so book a visit today. | Web copy is plain and polite. Keep the point and cut the speech connectors. | so/very + overclaim; "so you must" | |
| V25 | P | Confusables | affect/effect, then/than, tooth/teeth, loose/lose | see grammar-checklist.md section 11 | Check homophones and near-spellings against meaning. | homophone check | |
| V26 | F | Topic-comment sentence | This product, the price is cheap. | This product is cheap. / The price of this product is low. | Make the topic the subject, or use "of". | noun phrase + comma + new subject | |
| V27 | P | Serial verbs, no linker | We come check your aircon. / Go buy at our shop. | We come to check your aircon. / Buy at our shop. | Link with "to" or "and". ("Come see our showroom" is informal US English: leave it in a US CTA.) | come/go + base verb | |
| V28 | F | Decimal comma, dot thousands | 4,8 stars; 2.500 customers | 4.8 stars; 2,500 customers | English uses a decimal point and a comma for thousands. Never change the value: ask if unsure. | digit,digit in ratings; digit.ddd in counts or prices | |
| V29 | P | Vietnamese time format | 8h30 to 17h | 8.30 am to 5 pm (UK) / 8:30 a.m. to 5 p.m. (US) | Write clock times in the client variant. | digit + h + digits | |
| V30 | P | Currency after the number | 100$; 500.000 VND | $100; 500,000 VND | Symbol before the number. An ISO code (VND, USD) may follow it. | digits + $ | |
| V31 | P | Numeric date, day first | 02/06/2026 | 2 June 2026 | Write the month as a word so no reader misreads it. Never swap the digits. | dd/mm/yyyy | |
| V32 | R | Title + given name | Contact Ms Lan for a quote. | Contact Ms Lan (keep) or Contact Nguyen Thi Lan. | Vietnamese address forms use the given name. Keep the name as the person uses it. Add to "Writer must confirm" only if the page mixes forms. | Mr/Ms + one name | |
| V33 | P | Final consonant dropped in spelling | custome, produc, servic | customer, product, service | Real words with the last letter lost. Spellcheck finds most. | non-word ending in a vowel or bare consonant | |
| V34 | F | -s added at random | a free consultations; the informations | a free consultation; the information | Singular after a/an/one/every; no -s on mass nouns. | a/an + noun ending -s | |
| V35 | P | "the" before a country or city | the Vietnam; the Ho Chi Minh City | Vietnam; Ho Chi Minh City | Most country and city names take no article (exceptions in grammar-checklist.md section 1). | the + country/city name | |
| V36 | P | "very" for "too" | The room is very hot to sleep. | The room is too hot to sleep in. | "too + adjective + to" means more than is possible. "very" does not carry that. | very + adjective + to-infinitive | |
| V37 | P | "so that" and "therefore" overused | ..., therefore we use HEPA. ..., so that you feel safe. | We use HEPA filters, so the air stays clean. | One connector per sentence; "so" is enough. "So that" means purpose only. | more than one therefore/so that per paragraph | |
| V38 | F | Essay openers and closers | Nowadays, ...; In this modern era; plays an important role; As we all know; Besides,; Moreover, ... Moreover, ...; Last but not least; In a nutshell; To sum up | Start with the point. End with the action. | School-essay frames. Cut them. See ai-phrase-database.md. | phrase list at paragraph start or end | |

---

## B. Malaysian and Sarawak L1 patterns

| # | Freq | Error | Wrong | Corrected | Fix rule | Detect cue | Rule id |
|---|---|---|---|---|---|---|---|
| M1 | F | Subject-verb agreement | The technicians was late. | The technicians were late. | Verb agrees with the head noun. | plural noun + was/is | L1-SVA |
| M2 | F | Tense | We service your aircon yesterday. | We serviced your aircon yesterday. | Past marker means past tense. | past adverb + base verb | L1-TENSE |
| M3 | F | Articles | the specifications of unit | the specifications of the unit | Singular countable nouns need a determiner. | singular count noun, no determiner | |
| M4 | F | Prepositions | located at Kuching; discuss about | located in Kuching; discuss | in + city, town, country. at + a point or address. | at + city name | L1-LOCATED-AT, L1-PREP-DISCUSS |
| M5 | F | Missing copula | Our clinic very clean. | Our clinic is very clean. | Add is/are. | subject + adverb + adjective, no verb | |
| M6 | F | -ed or -s dropped | fix price; He ask. | fixed price; He asks. | Participle adjectives take -ed. Third person takes -s. | participle adjective without -ed | |
| M7 | F | "Already" as perfect marker | We finish already. | We have finished. | Use the present perfect. | clause-final "already" after a base verb | L1-ALREADY |
| M8 | R | Particles | lah, lor, mah, hor, leh, meh | delete | Particles carry tone in speech and add nothing in print. | whole-word match | L1-PARTICLE |
| M9 | P | "Can" as a full clause | Can book online. / Cannot refund. | You can book online. / Refunds are not available. | Add a subject. ("Can't decide?" is a normal question.) | statement starting Can/Cannot with no subject | L1-INIT-CANNOT |
| M10 | P | "Got" for have or there is | Got 3 branches in Sibu. | We have 3 branches in Sibu. | Add a subject and use have/there are. | sentence starts with Got | L1-INIT-GOT |
| M11 | P | Clause-final emphatic "one" | This unit very quiet one. | This unit is very quiet. | Delete the emphatic "one" and add the verb. "the best one" and "this one" (standing for a noun) are correct English. | "one" after an adjective at clause end, with no noun it stands for | |
| M12 | R | "Is it" tag | You want discount, is it? | Would you like a discount? | Write a plain question. | ", is it?" | L1-CALQUE-ISIT |
| M13 | P | "Revert" meaning "reply" | Kindly revert by Friday. | Please reply by Friday. | "Revert" means go back to a former state. | revert not followed by "to" | L1-REVERT |
| M14 | P | Business-letter formulae | kindly, do the needful, please be informed, please be advised | cut, or say the action | State the request and the deadline. | phrase list | L1-FORMULA-* |
| M15 | P | "Send" for "take" or "drop off" | We send you to the airport. | We take you to the airport. | send = cause to go; take = go with. "We send a technician to your home" is right. | send + you/me/the customer + to + place | |
| M16 | P | Open/close for switches | Close the light. | Turn off the light. | Switch on/off, turn on/off. | open/close + light/fan/aircon/tap | L1-CALQUE-OPENCLOSE |
| M17 | P | "Borrow" for "lend" | Borrow me your card. | Lend me your card. | borrow = take; lend = give. | borrow me/us/you | L1-CALQUE-BORROW |
| M18 | P | "Follow" for "accompany" | Our engineer will follow you. | Our engineer will go with you. | follow = go behind. | flag for the writer | |
| M19 | P | Extra particle in verbs | cope up, emphasise on, stress on (verb), return back, discuss about, mention about, request for (verb) | cope with, emphasise, stress, return, discuss, mention, request | Check the dictionary entry for the verb. Nouns keep theirs: "a stress on", "a request for". | verb + particle list | L1-PREP-* |
| M20 | R | Reduplication | big big house | very large house | Use one adjective or an intensifier. | repeated word | L1-DOUBLED |
| M21 | F | Uncountable plurals | equipments, furnitures, informations | equipment, furniture, information | Mass nouns have no plural. | word list | L1-UNCOUNT |
| M22 | R | Reflexive misuse | Contact myself. | Contact me. | Use the object pronoun. | reflexive after contact/call | |
| M23 | P | Overformal register | Kindly be advised that we shall endeavour to revert. | We will reply soon. | Plain verbs, short sentences. | kindly, herewith, be informed, endeavour | L1-FORMULA-* |
| M24 | R | "Where got" / "how come" | Where got discount? | Is there a discount? | Write a plain question. | "where got" | L1-CALQUE-WHEREGOT |
| M25 | F | Question word order | What time you open? | What time do you open? | Add do/does/did. | wh + subject + verb, no auxiliary | |
| M26 | R | Loanwords and calques | alamak, jalan-jalan | plain English (or keep a place name) | Flag for the writer if it might be intentional local colour. | flag | |
| M27 | P | Local lexis | see table B2 | see table B2 | Replace local grammar and idiom. Keep local nouns the reader uses. | B2 word list | |

In edited web copy the realistic Malaysian errors are M1 to M7, M13, M14, M16, M21, M23 and M27. Particles and "got/can/cannot" starters appear more in chat, email and social captions. Check for them in FAQ answers and CTAs, where writers drift into speech.

---

## B2. Malaysian and Singapore lexis (M27)

"Keep" = fine for a local audience when the client's own site uses it. "Fix" = replace it when it carries the local meaning shown.

Most of these are ordinary English words as well. Change one only when it carries the local meaning in the second column. In its standard meaning it stays: "stay at our hotel", "keep the receipt", "follow the steps", "send us a photo", "next time you visit", "the last time we serviced it", "revert to the old settings".

| Word | Local meaning | Write | Status |
|---|---|---|---|
| revert | reply | reply, get back to you | Fix |
| kindly | please | please, or cut | Fix in web copy |
| do the needful | do what is needed | name the action | Fix |
| prepone | bring forward | bring forward, move earlier | Fix |
| outstation | out of town | out of town, outside [city] | Keep (local) |
| handphone | mobile phone | mobile phone, mobile | Keep (local) |
| last time | formerly, in the past | in the past, before, previously | Fix |
| next time | in future, later | in future, later | Fix |
| stay | live | live ("I live in Miri") | Fix ("stay" = a short visit) |
| fetch | give a lift, pick up | pick up, drive | Fix |
| send | drop off, take | drop off, take | Fix (M15) |
| follow | go with | go with, come with | Fix (M18) |
| keep | put away | put away, store | Fix |
| on / off (as verbs) | switch on, switch off | turn on, turn off | Fix |
| open / close the light | switch on, switch off | turn on, turn off | Fix (M16) |
| cum | and also | showroom-cum-office | Valid English when hyphenated between two nouns: add the hyphens and keep it. Write "showroom and office" only if the client settings ask for it |
| chop | stamp | company stamp | Fix |
| photostat | photocopy | photocopy, copy | Fix |
| MC | medical certificate | medical certificate (MC) on first use | Keep after first use |
| off day | day off | day off, rest day ("an off day" = a bad day) | Fix |
| on leave | on holiday from work | on leave | Keep (standard English) |
| bungalow | detached house, any height | detached house, or keep | Keep (local property copy; UK reader reads one storey) |
| shophouse, shop lot | shop with living space above | keep | Keep |
| tapau | takeaway | takeaway (UK), takeout (US) | Fix ("takeaway" is standard) |
| pax | people, guests | people, guests | Keep in menus, bookings, packages; "people" in body copy |
| the same (pronoun) | it, them | it, them | Fix ("Please sign and return the same.") |
| as per | as, according to | as, in line with | Fix in web copy (fine in contracts) |
| with regards to | about | about, regarding, with regard to | Fix |
| avail (the offer) | use, take up | take up, use ("avail yourself of" is formal) | Fix |
| upgradation, updation | upgrade, update | upgrade, update | Fix |
| enthu | keen | keen, enthusiastic | Fix |
| can / cannot (as a reply) | yes / no | Yes, you can. / No, we do not. | Fix |
| got | have, there is | have, there is | Fix (M10) |
| also can | can also | can also | Fix |
| is it? (tag) | really?, right? | plain question | Fix (M12) |
| already (completed) | have done | present perfect | Fix (M7) |
| until now | so far, to date | so far, to date ("until now" means the state has ended) | Fix |
| since young | since childhood | since childhood, from a young age | Fix |

---

## S. Shared by both groups

| # | Freq | Error | Wrong | Corrected | Fix rule | Detect cue | Rule id |
|---|---|---|---|---|---|---|---|
| S1 | F | Double connector | Although the price is low, but the quality is high. / Because it rains, so we close. / Even it is old, but it works. | Although the price is low, the quality is high. / Because it rains, we close. / Even though it is old, it works. | One connector per pair of clauses. Drop "but" or "so". | Although/Though/Because/Even ... but/so | |
| S2 | P | Double subject or resumptive pronoun | My sister she works at the clinic. / The package that you bought it | My sister works at the clinic. / The package that you bought | Drop the extra pronoun. | noun + pronoun subject; relative clause + it/them at end | |
| S3 | F | Relative pronoun missing | There are many people use this service. | Many people use this service. / There are many people who use this service. | Add who/that, or drop "There are". | there is/are + noun + finite verb | |
| S4 | F | Subject missing | Is very important to... / Can book online. / Hope you enjoy. (in body copy) | It is very important to... / You can book online. / We hope you enjoy it. | Add the subject. "Hope to see you soon!" as a sign-off and "Need a quote?" as a question are fine. | see V11, M9; statement starting with a verb | |
| S5 | F | Word-for-word question | How long time? / Do your bathroom leaking? / You are open on Sunday? / Why you should choose us? | How long? / Is your bathroom leaking? / Are you open on Sunday? / Why choose us? or Why you should choose us (no "?") | Questions invert the auxiliary. An indirect-question heading takes no "?". | statement word order + "?"; "how long time" | |
| S6 | P | Stacked which/that clauses | We use HEPA filters which trap dust which causes allergies that affect children. | We use HEPA filters. They trap dust that causes allergies in children. | Split after the first clause. | 2+ which/that clauses in one sentence | |
| S7 | P | "compare" without subject or form | If compare with last year... / Compare to last year, sales rose. | Compared with last year... / Compared to last year, sales rose. | Use "Compared with/to" or add a subject ("If you compare..."). | sentence-initial "If compare", "Compare to" | |
| S8 | F | Base verb after preposition "to" | We look forward to hear from you. / committed to provide | We look forward to hearing from you. / committed to providing | "to" after look forward, committed, dedicated, devoted, used, object, key, when it comes is a preposition: -ing follows. See grammar-checklist.md section 5. | these phrases + to + base verb | |
| S9 | F | Person object after suggest, explain, describe, mention, say | Our consultant will explain you every option. / I suggest you to book. / He mentioned me the price. / She said me. | Our consultant will explain every option to you. / I suggest that you book. / I suggest booking. / He mentioned the price to me. / She told me. | These verbs take "to + person". "recommend you to book" is accepted in UK English only (grammar-checklist.md section 0). | verb + me/you/us/him/her + noun or to-verb | |
| S10 | F | let/make + to; allow/enable + base | let you to choose / make you to feel / allow you choose | let you choose / make you feel / allow you to choose | let and make take the base verb; allow, enable, permit take "to". "help you choose" and "help you to choose" are both right. | let/make + object + to; allow/enable + object + base verb | |
| S11 | P | Intransitive verb made passive | It was happened last year. / The problem is occurred. / was arrived / was died | It happened last year. / The problem occurred. / arrived / died | happen, occur, exist, arrive, die, appear have no passive. | was/is + happened, occurred, existed, arrived, died | |
| S12 | F | "be" + base or stative verb | The price is depend on size. / It is belong to us. / I am agree. / The shop is locate in Miri. / Our units are design for... | depends on / belongs to / I agree. / is located / are designed | Drop "be" before an active verb. Passive needs the past participle. | is/are/am + base verb | |
| S13 | P | "found" for "founded" | The company was found in 2010. | The company was founded in 2010. | found (set up) / founded; find / found (discover). Check the sense. | was found in + year | |
| S14 | F | Base verb after a preposition | experience in renovate houses / by provide / before install | experience in renovating houses / by providing / before installing | Preposition + -ing. | in/by/before/after/for/without + base verb | |
| S15 | P | Wrong participle or form after an auxiliary | has went; have did; did not went; can provides | has gone; have done; did not go; can provide | have + past participle; did + base; modal + base. See grammar-checklist.md section 2. | have/did/modal + wrong form | |
| S16 | F | -ed / -ing adjectives | I am interesting in this. / very satisfy / our experience team / a relax massage | interested / very satisfied / our experienced team / a relaxing massage | -ed = how a person feels; -ing = what causes it. | interesting in; very + base verb; experience + noun | |
| S17 | F | one of the + singular | one of the best clinic | one of the best clinics | "one of the" takes a plural noun. | one of the + singular noun | |
| S18 | F | every/each/another + plural | every customers; another services | every customer; another service | Singular noun after every, each, another ("another 10 units" is right). | every/each/another + -s noun | |
| S19 | F | most of / all of / both with the wrong noun | most of customers; all of customer; both option | most customers / most of our customers; all customers; both options | "most of" and "all of" need the/our/these; "both" takes a plural. | most of/all of + bare noun; both + singular | |
| S20 | F | a/an with mass nouns | a staff, an advice, a good news, a feedback | a staff member, some advice, good news, feedback | Mass nouns take no a/an. "a staff of 12" and "a feedback form" are right. See grammar-checklist.md section 4. | a/an + mass noun | L1-UNCOUNT |
| S21 | F | Mass nouns pluralised in business English | staffs, stuffs, trainings, researches, contents (web content), infos | staff, stuff, training sessions, research, content, information | No -s. "contents" is right for a list of what is inside ("table of contents"). | word list | L1-UNCOUNT |
| S22 | F | Time and measure compounds | 20 years experience; 2-years warranty; a 5 years old boy; 3 days trip; RM5 per feet | 20 years' experience or 20 years of experience; 2-year warranty; a 5-year-old boy; a 3-day trip; RM5 per foot | Before a noun the measure is singular and hyphenated. See grammar-checklist.md section 4. | number + years/days + noun | |
| S23 | P | Double comparative or superlative | more better; most cheapest | better; cheapest | One marker only. | more/most + -er/-est | L1-DOUBLE-COMPARATIVE |
| S24 | P | more + one-syllable adjective | more cheap; more clean | cheaper; cleaner | One-syllable adjectives take -er. Some two-syllable ones take either ("more common", "commoner"): leave those. | more + one-syllable adjective | |
| S25 | R | Textspeak | pls, tq, tmr, ytd, u, ur, thx | please, thank you, tomorrow, yesterday, you, your, thanks | Write the word in full. | word list | |
| S26 | P | Lower case where capitals belong | i, monday, june, kuching; lower-case sentence start | I, Monday, June, Kuching | See grammar-checklist.md section 13. | lower-case "i"; day, month and place names | |
| S27 | P | Brand casing | Whatsapp, Youtube, Tiktok, Linkedin, Iphone, wifi, Paypal, Wordpress | WhatsApp, YouTube, TikTok, LinkedIn, iPhone, Wi-Fi, PayPal, WordPress | Write the brand as the brand writes it. See grammar-checklist.md section 13. | word list | |
| S28 | P | Doubled or spaced punctuation | today!! / price , / service.We | today! / price, / service. We | One mark, no space before, one space after. See grammar-checklist.md section 12. | !! ?? ; space before , . ; no space after a full stop | |
| S29 | P | Real-word typos | costumer, pubic, manger, form (for from) | customer, public, manager, from | See the real-word typo table in grammar-checklist.md section 11. | read for meaning | |
| S30 | F | "opened" for the state "open" | Our shop is opened daily from 9 am. / We are opened on public holidays. | Our shop is open daily from 9 am. / We are open on public holidays. | "Open" is the adjective for the state. "Opened" is the past of the action ("The branch was opened in 2019" is correct). | is/are opened + a time, a day or "daily" | L1-IS-OPENED |
| S31 | F | he and she mixed up for one person | Ms Lim leads the team. He has 12 years' experience. | Ms Lim leads the team. She has 12 years' experience. | Malay "dia" and spoken Chinese "ta" mark no gender, so he and she get mixed. Match the pronoun to the person's title (Mr, Ms, Mdm, Encik, Puan) or to the other pronouns on the page. If the page gives no such sign, keep the text and ask in "Writer must confirm": never decide from the name alone. | he/she/his/her after a named person; both he and she for one person | |
| S32 | F | "despite" with a clause, or "despite of" | Despite the unit is old, it still cools well. / Despite of the rain, we arrived on time. | Although the unit is old, it still cools well. / Despite the rain, we arrived on time. | "Despite" takes a noun or an -ing form, never a clause and never "of". ("In spite of" keeps its "of".) | despite + subject + verb; despite of | L1-DESPITE-OF, L1-DESPITE-CLAUSE |
| S33 | F | "will" after if, when, before, until | If you will book before Friday, you will get 10% off. / When our technician will arrive, we will message you. | If you book before Friday, you will get 10% off. / When our technician arrives, we will message you. | After if, when, before, after, until and as soon as, the present tense carries the future. | if/when/before/until/as soon as + subject + will | L1-IF-WILL |
| S34 | F | "very" before a verb | Our customers very like the new package. / We very recommend this treatment. | Our customers like the new package very much. / We highly recommend this treatment. | "Very" goes with adjectives and adverbs. With a verb use "very much", "really" or "highly". | very + verb | L1-VERY-VERB |

---

## C. The ten errors that annoy native-speaker clients most

Fix these first. A client who sees one of them in the first paragraph stops reading closely.

1. Articles dropped in body copy ("We offer best service in town"). A title tag or button label written as a label may drop them ("Best dental clinic in Kuching"); a heading drops them only when the client's style allows label headings.
2. Plural -s dropped ("many service").
3. Tense not marked in blogs and case studies.
4. Third-person -s dropped ("our technician check"). UK English allows a plural verb after a collective noun ("our team provide"): that is correct, so leave it and keep the piece consistent.
5. informations, equipments, advices, staffs.
6. contact to us, discuss about, return back.
7. Overformal phrases: kindly, please be informed, do the needful, revert.
8. Comma splices and run-ons.
9. "Have" or "got" for "there is".
10. Missing copula ("The price very low").

---

## D. Fix rules by situation

**One sentence, one error.** Patch it. Change only the broken word and keep the writer's words.

**One sentence, three or more errors.** Rewrite the sentence plainly. Keep every fact. Example:

- Original: "In our clinic have 5 dentist, they very experience and always give best treatment for patient."
- Rewrite: "Our clinic has 5 dentists. They are experienced and always give every patient the best treatment."

**Unclear meaning.** Do not guess. Keep the original and add the sentence to "Writer must confirm" with a direct question ("Do you mean the unit is serviced yearly, or every six months?").

**Keyword phrases.** Target keywords are often ungrammatical ("aircon service kuching", "best dentist in kuching"). Keep the exact keyword in the title tag, H1 and meta description where it reads naturally. In body copy use the smallest grammatical change that keeps the keyword's words in order ("aircon service in Kuching"). Add a line to "Notes for the SEO lead".

**Non-blocking points.** Slug typos, keyword notes and edited customer quotes go to "Notes for the SEO lead", not "Writer must confirm".

**House preferences.** Numerals or words under ten, heading case, the serial comma, "9 am" or "9am", sentence length and Latin abbreviations follow the client settings. With no setting, a consistent draft keeps its own style. Format errors (V28 to V31) are still errors.

**Passive voice.** Change a passive to an active only when the page says who acts and the active reads as naturally. Leave a passive whose actor is unknown, obvious or beside the point. Never invent an actor.

**Local terms.** Aircon, shophouse, shop lot, landed property, wet kitchen, hawker centre, kopitiam, MRT, HDB, condo, taman, kampung, Gawai and place names are correct as written. Do not translate or "correct" them. Capitalise place names and brand names; leave their spelling alone. Local grammar and idiom are fixed: see table B2.

**Do not over-correct.** Singapore, Malaysian and British English accept "aircon", "lift", "queue", "flat", "mobile". Do not change valid local or UK usage into US usage. See grammar-checklist.md section 0.

---

## E. Spotting an L1 pattern in an unfamiliar sentence

Ask these in order:

1. Does it have a subject and a finite verb? (Fragments, missing "is", missing "it".)
2. Does the verb show the right time and the right person? (Tense, -s.)
3. Does every countable noun have a determiner or a plural? (Articles, plurals.)
4. Does each preposition match its verb or adjective? (contact to, located at, look forward to hear.)
5. Does it pair two connectors or repeat the subject? (Although ... but, My sister she.)
6. Does it sound like speech or a business letter from 1980? (Particles, kindly, revert.)
7. If a sentence still sounds odd, read it aloud and ask: would a native writer say it this way?

If the answer to 7 is no, name what is wrong before you change it. A reader would stumble or misread: rewrite it plainly and log the reason. The meaning itself is unclear: keep it and add it to "Writer must confirm". It is correct and you would only phrase it differently: leave it.
