#!/usr/bin/env python3
"""check_copy.py - zero-dependency checker for SEO web copy written by non-native writers.

Usage:
    check_copy.py FILE [--variant en-GB|en-US] [--json] [--ignore TERM ...]
                       [--brand NAME ...] [--banned WORD ...] [--no-consistency]
                       [--heading-case sentence|title|keep] [--numbers words|numerals|keep]

Finds leads for a human proofreader: L1 (Vietnamese / Malaysian English) cues,
AI-slop tells, web-style problems and UK/US spelling. Treat every hit as a lead to check.
Severity: must = near-certain error, should = style, flag = look at this (house
preferences are never above flag unless the client config says so).
Works on .md, .txt and .html. Always exits 0. Python 3.9+, standard library only.
"""
import argparse
import datetime
import html as htmllib
import importlib
import json
import os
import re
import sys

PLACEHOLDER = "§"  # masks code spans, URLs, emails: never matches \w

# ---------------------------------------------------------------- input prep

URL_RE = re.compile(r"(?:https?://|www\.)[^\s)>\]]+", re.I)
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
PATH_RE = re.compile(r"(?<![\w:/])/[A-Za-z0-9][\w\-./#]*")
CODE_SPAN_RE = re.compile(r"`[^`\n]*`")
MD_LINK_TARGET_RE = re.compile(r"(?<=\])\([^)\n]*\)")
HTML_TAG_RE = re.compile(r"</?[A-Za-z][^>\n]*>|<!--.*?-->")
LP = r"^\s*(?:[-*+]\s+)?"  # optional list marker (bold markers are removed by mask_line)
SKIP_LABEL_RE = re.compile(
    LP + r"(?:url slug|slug|url|permalink|canonical|focus(?:ed)? keywords?|primary keywords?|secondary keywords?|"
    r"supporting keywords?|target keywords?|keywords?|page name|word count|author|date|schema)\s*:", re.I)
KEYWORD_LABEL_RE = re.compile(LP + r"(?:focus(?:ed)? keywords?|primary keywords?|secondary keywords?|"
                              r"supporting keywords?|target keywords?|keywords?)\s*:", re.I)
PRIMSEC_RE = re.compile(LP + r"(?:primary|secondary)\s*:\s*(.*)$", re.I)
TITLE_LABEL_RE = re.compile(LP + r"(?:meta title|seo title|title tag|page title|title)\s*:\s*(.*)$", re.I)
META_LABEL_RE = re.compile(LP + r"(?:meta description|meta desc|description)\s*:\s*(.*)$", re.I)
HEAD_LABEL_RE = re.compile(LP + r"h([1-6])\s*:\s*(.*)$", re.I)
OTHER_LABEL_RE = re.compile(LP + r"(?:alt(?: text)?|cta|button|caption|subheadline|sub-headline|subhead|tagline|"
                            r"eyebrow|headline)\s*:\s*(.*)$", re.I)
HEAD_TAG_RE = re.compile(r"^\s*(?:#{1,6}\s+)?(?:[-*+]\s+)?\[H([1-6])\]\s*(.*)$", re.I)
P_TAG_RE = re.compile(LP + r"\[P\d*\]\s*(.*)$", re.I)
OTHER_TAG_RE = re.compile(LP + r"\[(?:CTA[^\]]*|BUTTON|TRUST TEXT|CAPTION|ALT|TAGLINE|EYEBROW|BADGE|LABEL)\]\s*(.*)$", re.I)
NOTE_TAG_RE = re.compile(LP + r"\[(?:LAYOUT|DEV NOTE|NOTE|IMAGE|DESIGN)\b", re.I)
INLINE_TAG_RE = re.compile(r"\[(?:BUTTON|CTA[^\]]*|PRIMARY|SECONDARY|LINK)\]\s*", re.I)
SECTION_LINE_RE = re.compile(r"^\s*SECTION\s*:", re.I)
LINK_LINE_RE = re.compile(r"^\s*(?:\[Link\]|/[\w\-/#.]*\s*$|[\w-]+(?:\.[\w-]+)*\.[a-z]{2,}/\S*\s*$)", re.I)
LAYOUT_COLON_RE = re.compile(r"^[^.!?]{1,110}(?:\([^)]*\)|\[[^\]]*\])[^.!?]{0,30}:\s*$")
SEPARATOR_RE = re.compile(r"^\s*[─—\-=_]{10,}\s*$")
ARROW_TAIL_RE = re.compile(r"\s*(?:→|->)\s*\S*\s*$")
CHARS_NOTE_RE = re.compile(r"\s*\(\s*(\d+)\s*(?:chars|characters)\s*\)\s*$", re.I)
CJK_RE = re.compile(r"[⺀-鿿가-힯豈-﫿＀-￯　-〿]+")
LIST_RE = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")
HEAD_RE = re.compile(r"^\s*#{1,6}\s+")


def mask_line(line, is_html):
    line = CODE_SPAN_RE.sub(lambda m: PLACEHOLDER * len(m.group()), line)
    line = MD_LINK_TARGET_RE.sub("", line)
    line = URL_RE.sub(lambda m: PLACEHOLDER * len(m.group()), line)
    line = EMAIL_RE.sub(lambda m: PLACEHOLDER * len(m.group()), line)
    line = PATH_RE.sub(lambda m: PLACEHOLDER * len(m.group()), line)
    line = HTML_TAG_RE.sub(
        lambda m: "" if re.match(r"</?(?:b|i|a|em|strong|span|u|small|mark|sub|sup|abbr|cite|code)\b", m.group(), re.I) else " ", line)
    line = line.replace("**", "").replace("__", "")
    if is_html:
        line = htmllib.unescape(line)
        line = re.sub(r"[ \t]{2,}", " ", line)
    line = line.replace(" ", " ")
    line = CJK_RE.sub(PLACEHOLDER, line)
    return line


def mostly_foreign(line):
    """True when most letters on the line are non-Latin (CJK, Thai, Arabic...)."""
    letters = [c for c in line if c.isalpha()]
    if not letters:
        return False
    latin = sum(1 for c in letters if ord(c) < 0x250 or 0x1e00 <= ord(c) <= 0x1eff)
    return latin * 2 < len(letters)


class BlockList(list):
    skipped_notes = 0
    skipped_foreign = 0


class Block:
    """A unit of text with a map from character offsets to original line numbers."""

    def __init__(self, kind):
        self.kind = kind
        self.text = ""
        self.marks = []  # (offset, line_no)
        self.note_n = None      # number written in a trailing "(58 chars)" note
        self.structural = False  # all-caps heading label: no case rules
        self.tagged = None      # bracket tag the text came from
        self.level = None       # heading level 1 to 6, when known

    def add(self, line_no, text):
        if self.text:
            self.text += " "
        self.marks.append((len(self.text), line_no))
        self.text += text

    def line_at(self, pos):
        line = self.marks[0][1]
        for off, ln in self.marks:
            if off <= pos:
                line = ln
            else:
                break
        return line


def is_all_caps_label(text):
    words = re.findall(r"[A-Za-z][A-Za-z'’-]*", text)
    return bool(words) and len(words) <= 6 and text.upper() == text


def preprocess_html(text):
    """Return (lines, extras). Script/style/pre/code/svg/noscript are blanked with line numbers kept;
    title, meta description and alt/title/placeholder/aria-label values come back as extras."""
    def blank(m):
        return PLACEHOLDER + "\n" * m.group().count("\n")
    text = re.sub(r"<!--.*?-->", lambda m: "\n" * m.group().count("\n"), text, flags=re.S)
    text = re.sub(r"<(script|style|noscript|svg|pre|code)\b.*?</\1\s*>", blank, text, flags=re.S | re.I)
    extras = []

    def line_of(pos):
        return text.count("\n", 0, pos) + 1
    for m in re.finditer(r"<title\b[^>]*>(.*?)</title\s*>", text, flags=re.S | re.I):
        val = re.sub(r"\s+", " ", htmllib.unescape(m.group(1))).strip()
        if val:
            extras.append((line_of(m.start()), "title", val))
    for m in re.finditer(r"<[A-Za-z][^>]*>", text):
        tag = m.group()
        if re.match(r"<meta\b", tag, re.I) and re.search(r"name\s*=\s*[\"']description[\"']", tag, re.I):
            cm = re.search(r"content\s*=\s*(?:\"([^\"]*)\"|'([^']*)')", tag, re.I | re.S)
            if cm:
                val = re.sub(r"\s+", " ", htmllib.unescape(cm.group(1) if cm.group(1) is not None else cm.group(2))).strip()
                if val:
                    extras.append((line_of(m.start()), "meta", val))
            continue
        for am in re.finditer(r"\b(?:alt|title|placeholder|aria-label)\s*=\s*(?:\"([^\"]*)\"|'([^']*)')", tag, re.I | re.S):
            val = re.sub(r"\s+", " ", htmllib.unescape(am.group(1) if am.group(1) is not None else am.group(2))).strip()
            if val:
                extras.append((line_of(m.start() + am.start()), "other", val))
    text = re.sub(r"<title\b[^>]*>.*?</title\s*>", lambda m: "\n" * m.group().count("\n"), text, flags=re.S | re.I)
    # tags that span lines: join them but keep the line count
    def join_tag(m):
        n = m.group().count("\n")
        return re.sub(r"\s*\n\s*", " ", m.group()) + "\n" * n
    text = re.sub(r"<[A-Za-z][^>]*\n[^>]*>", join_tag, text)
    return text.split("\n"), extras


def build_blocks(raw_lines, is_html, extras=()):
    blocks = BlockList()
    para = None
    in_fence = False
    after_kw = False   # the last non-blank line was a keyword label
    pending_other = False  # "Subheadline:" with its value on the next line
    cont = None  # list item that following unindented/indented lines continue

    def flush():
        nonlocal para, cont
        if para and para.text.strip():
            blocks.append(para)
        para = None
        cont = None

    def emit(kind, i, text, tagged=None, level=None):
        nonlocal cont
        flush()
        text = text.strip()
        b = Block(kind)
        b.level = level
        if kind == "list":
            cont = b
        b.tagged = tagged
        if kind in ("title", "meta"):
            nm = CHARS_NOTE_RE.search(text)
            if nm:
                b.note_n = int(nm.group(1))
                text = text[:nm.start()].rstrip()
        else:
            text = CHARS_NOTE_RE.sub("", text)
        if kind == "other":
            text = ARROW_TAIL_RE.sub("", text)
            text = re.sub(r"^▶\s*", "", text)
            text = INLINE_TAG_RE.sub("", text).strip()
        if not text:
            return
        b.add(i, text)
        if kind == "heading" and is_all_caps_label(text):
            b.structural = True
        blocks.append(b)

    for i, raw in enumerate(raw_lines, 1):
        stripped = raw.strip()
        if stripped.startswith("```") or stripped.startswith("~~~"):
            in_fence = not in_fence
            flush()
            continue
        if in_fence:
            continue
        if stripped and mostly_foreign(stripped):
            blocks.skipped_foreign += 1
            flush()
            continue
        line = mask_line(raw.rstrip("\n"), is_html)
        if not line.strip():
            flush()
            continue
        if re.match(r"^\s*(?:-{3,}|\*{3,}|_{3,})\s*$", line) or SEPARATOR_RE.match(line):
            flush()
            continue
        if re.match(r"^\s*\|?[\s:|-]+\|[\s:|-]*$", line):
            flush()
            continue
        # ---- developer notes and structural lines: skipped and counted
        if NOTE_TAG_RE.match(line):
            flush()
            blocks.skipped_notes += 1
            pm = re.search(r"\[P\]\s*", line)
            if pm and line[:pm.start()].count("[") > line[:pm.start()].count("]"):
                emit("para", i, line[pm.end():], "P")  # unclosed note: keep the paragraph that follows
            continue
        if SECTION_LINE_RE.match(line) or LINK_LINE_RE.match(line) or LAYOUT_COLON_RE.match(line.strip()):
            flush()
            blocks.skipped_notes += 1
            continue
        # ---- field labels
        if SKIP_LABEL_RE.match(line):
            flush()
            after_kw = bool(KEYWORD_LABEL_RE.match(line))
            pending_other = False
            continue
        m = PRIMSEC_RE.match(line)
        if m:
            flush()
            val = m.group(1)
            if after_kw or "/mo" in val or re.search(r"\bKD\b", val) or not val.strip():
                continue
        after_kw = False
        if pending_other:
            pending_other = False
            if not HEAD_RE.match(line) and not LIST_RE.match(line):
                emit("other", i, line)
                continue
        m = TITLE_LABEL_RE.match(line)
        if m:
            emit("title", i, m.group(1))
            continue
        m = META_LABEL_RE.match(line)
        if m:
            emit("meta", i, m.group(1))
            continue
        m = HEAD_LABEL_RE.match(line)
        if m:
            emit("heading", i, m.group(2), level=int(m.group(1)))
            continue
        m = HEAD_TAG_RE.match(line)
        if m:
            emit("heading", i, m.group(2), level=int(m.group(1)))
            continue
        m = P_TAG_RE.match(line)
        if m:
            emit("para", i, m.group(1), "P")
            continue
        m = OTHER_TAG_RE.match(line)
        if m:
            emit("other", i, m.group(1), "tag")
            continue
        m = OTHER_LABEL_RE.match(line)
        if m:
            if m.group(1).strip():
                emit("other", i, m.group(1))
            else:
                flush()
                pending_other = True
            continue
        if HEAD_RE.match(line):
            emit("heading", i, HEAD_RE.sub("", line), level=len(re.match(r"\s*(#+)", line).group(1)))
            continue
        if LIST_RE.match(line):
            emit("list", i, LIST_RE.sub("", line))
            continue
        if line.lstrip().startswith("|"):
            flush()
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            for c in cells:
                if c and re.search(r"[A-Za-z]", c):
                    emit("table", i, c)
            continue
        if line.lstrip().startswith(">"):
            line = line.lstrip()[1:].strip()
        line = CHARS_NOTE_RE.sub("", line)
        if cont is not None:
            cont.add(i, line.strip())
            continue
        if para is None:
            para = Block("para")
        para.add(i, line.strip())
    flush()
    for ln, kind, val in extras:
        b = Block(kind)
        nm = CHARS_NOTE_RE.search(val)
        if nm and kind in ("title", "meta"):
            b.note_n = int(nm.group(1))
            val = val[:nm.start()].rstrip()
        b.add(ln, val)
        blocks.append(b)
    if extras:
        blocks.sort(key=lambda b: b.marks[0][1])
    return blocks


ABBR = {"e.g", "i.e", "vs", "dr", "mr", "mrs", "ms", "prof", "sr", "jr", "st", "no", "approx", "inc",
        "ltd", "co", "bhd", "sdn", "pte", "fig", "tel", "ext", "min", "max", "jan", "feb", "mar", "apr",
        "jun", "jul", "aug", "sep", "sept", "oct", "nov", "dec", "est", "dept", "ave", "rd", "blk", "lot",
        "a.m", "p.m", "am", "pm"}
DAYS_MONTHS = {"monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday", "january",
               "february", "march", "april", "may", "june", "july", "august", "september", "october",
               "november", "december"}
SENT_BREAK_RE = re.compile(r"[.!?]+[\"')\]]*\s+(?=[\"'(\[]*[A-Z])")


def split_sentences(text):
    spans = []
    start = 0
    for m in SENT_BREAK_RE.finditer(text):
        prev = text[start:m.start()]
        wm = re.search(r"([A-Za-z.]+)$", prev)
        word = wm.group(1).lower().rstrip(".") if wm else ""
        punct = m.group().strip()
        nxt = re.match(r"[\"'(\[]*([A-Za-z]+)", text[m.end():])
        nxt_word = nxt.group(1).lower() if nxt else ""
        if punct.startswith(".") and wm:
            if word in ABBR and word not in ("a.m", "p.m", "am", "pm", "etc"):
                continue
            if word in ("a.m", "p.m") and nxt_word in DAYS_MONTHS:
                continue
            if len(word) == 1 and wm.group(1).isupper():
                continue
        end = m.start() + len(punct)
        spans.append((start, end))
        start = m.end()
    if start < len(text):
        spans.append((start, len(text)))
    return [(s, e) for s, e in spans if text[s:e].strip()]


# ---------------------------------------------------------------- hit model

SEV_ORDER = {"must": 0, "should": 1, "flag": 2}
GROUP_ORDER = ["L1", "Slop", "Style", "Spelling", "Consistency"]
GROUP_TITLES = {"L1": "L1 cues (Vietnamese / Malaysian English)", "Slop": "AI slop and typography",
                "Style": "Web style", "Spelling": "Spelling variant",
                "Consistency": "Consistency across the document"}

# Hits that judge a whole block, field or sentence are never hidden by --ignore.
WHOLE_IDS = {"STYLE-TITLE-LEN", "STYLE-META-LEN", "STYLE-TITLECASE", "STYLE-HEADING-CASE", "STYLE-HEADING-END",
             "STYLE-LONG-25", "STYLE-LONG-35", "STYLE-EXCLAIM-TOTAL", "SPELL-MIX", "STYLE-CHAR-NOTE",
             "STYLE-HEADING-MIX"}
# Spelling, capital and brand-case rules are also hidden when they merely overlap an ignored term.
OVERLAP_PREFIXES = ("SPELL", "CAP-", "CONF-", "TYPO", "BRAND")


class Collector:
    def __init__(self, ignore):
        self.hits = []
        self.seen = set()
        self.ignore = [t.lower() for t in ignore if t]

    def suppressed(self, block, start, end, rid, whole):
        if whole or rid in WHOLE_IDS or (start <= 0 and end >= len(block.text)):
            return False
        low = block.text.lower()
        overlap = rid.startswith(OVERLAP_PREFIXES)
        for t in self.ignore:
            pos = low.find(t)
            while pos != -1:
                pe = pos + len(t)
                if (pos <= start and end <= pe) or (overlap and pos < end and start < pe):
                    return True
                pos = low.find(t, pos + 1)
        return False

    def add(self, block, start, end, group, rid, sev, msg, sug, whole=False):
        matched = block.text[start:end]
        if self.suppressed(block, start, end, rid, whole):
            return
        key = (block.line_at(start), rid, start if block.kind == "para" else 0, matched)
        if key in self.seen:
            return
        self.seen.add(key)
        a = max(0, start - 28)
        b = min(len(block.text), end + 28)
        excerpt = ("..." if a > 0 else "") + block.text[a:b].replace("\n", " ") + ("..." if b < len(block.text) else "")
        self.hits.append({"line": block.line_at(start), "group": group, "id": rid, "severity": sev,
                          "match": matched, "excerpt": excerpt, "message": msg, "suggestion": sug})


# ---------------------------------------------------------------- rule tables

def R(rid, group, sev, pattern, msg, sug, scope="b", flags=re.I, check=None):
    return {"id": rid, "group": group, "sev": sev, "re": re.compile(pattern, flags), "msg": msg,
            "sug": sug, "scope": scope, "check": check}


MONTH_OR_DAY = r"(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)"
SUBJ_START = r"(?:I|we|they|you|he|she|it)"

# ---- helpers for rule checks. A check(m, text, ctx) returns True (fire), False (skip),
# ---- or "must" / "should" / "flag" to override the severity of the rule.
COMP_STEMS = ("easi|cheap|fast|bigg|larg|small|high|low|long|saf|simpl|quick|strong|clean|new|old|happi|healthi|heavi|"
              "earli|nic|cool|whit|bright|dark|light|warm|cold|deep|wid|thinn|thick|soft|hard|smooth|fresh|soon|tall|"
              "short|loud|quiet|sharp|tight|rich")
ADDRESS_WORDS = {"level", "lot", "no", "unit", "block", "blk", "jalan", "jln", "lorong", "persiaran", "lebuh", "plaza",
                 "menara", "wisma", "bangunan", "kompleks", "the"}
TIME_CUES = {"established", "founded", "started", "opened", "born", "graduated", "launched", "incorporated",
             "registered", "joined", "built", "began", "moved"}
PRICE_CUES = {"price", "prices", "priced", "cost", "costs", "starting", "start", "starts", "capped", "limit", "valued",
              "worth", "sold", "rm", "from", "up", "set", "fee", "fees", "rate", "rates"}
YEAR_UNITS = {"per", "units", "unit", "metres", "meters", "m", "mm", "km", "hours", "hrs", "hr", "rpm", "am", "pm", "rm",
              "sq", "sqft", "ml", "kg", "pieces", "items", "people", "customers", "users", "sets", "ringgit", "dollars",
              "points", "pax", "watts", "w", "mah", "pa", "lux", "degrees", "calories", "kcal", "words", "pages"}
FIRST_PERSON = {"we", "i", "our", "us", "my", "i'll", "we'll", "i’ll", "we’ll"}
QWORDS = {"how", "what", "why", "when", "where", "which", "who", "whom", "whose", "if", "whether"}
NOUN_DETS = {"the", "a", "an", "this", "that", "each", "every", "my", "your", "our", "their", "its", "his", "her", "one",
             "another", "tin", "paint", "oil", "spray", "drink", "beer", "watering", "trash", "garbage", "any", "some",
             "no", "last", "next", "free", "good", "pet", "cat", "dog", "milk", "water"}
CONTACT_CUES = {"to", "please", "pls", "kindly", "can", "may", "will", "shall", "should", "must", "could", "would", "you",
                "we", "they", "i", "he", "she", "and", "or", "just", "also", "not", "don't", "doesn't", "hesitate", "have",
                "has", "had", "then", "simply", "now", "us", "let's", "always", "never", "free", "don’t", "doesn’t"}
REQUEST_CUES = {"you", "we", "they", "to", "please", "can", "will", "may", "should", "must", "if", "unless", "i", "he",
                "she", "who", "kindly", "not", "don't", "also", "never", "then", "just", "pls", "could", "would", "shall",
                "let's", "don’t"}
BE_PREV = {"are", "is", "am", "were", "was", "be", "been", "where", "who", "what", "how", "when", "why"}
NOT_PLURAL_S = set(("news series species means sales lens gas bus always perhaps plus canvas bias atlas chaos physics "
                    "mathematics customs premises headquarters works thanks goods this yes its has was does goes says "
                    "bonus status virus campus census focus diabetes economics athletics electronics ethics politics "
                    "aerobics sports arts pants jeans shorts glasses scissors").split())
MOST_OF_OK = set(("the a an all what them us you it his her its our my your their these those this that whom which who "
                  "whose one any both each every such how why when where today yesterday tonight last next him me "
                  "whatever mine yours ours theirs everything everyone").split())
ONE_OF_ADJ_END = re.compile(r"(?:ed|ing|ly|al|ous|ive|ful|ic|able|ible|ary|less|est|ier)$")
ONE_OF_NOUNS = set("""project reason company agency firm restaurant school centre center studio salon contractor builder
designer developer provider retailer manufacturer supplier destination attraction brand place factor thing benefit clinic
service customer owner product option client patient treatment technician tooth person child man woman tip way step type
issue problem solution room unit home house model system filter part cost price method dentist branch package engineer
expert specialist location outlet store review question hotel shop appointment procedure feature advantage tool item area
city business worker plumber electrician hygienist surgeon vehicle van car machine device colour color cafe gym hospital
college university shopfront showroom workshop factory warehouse supplier club firm practice team""".split())
PERSON_NOUNS = set("owner customer client patient technician dentist doctor engineer expert specialist plumber electrician "
                   "worker member user supplier provider".split())
GOT_NEG_PAST = ("went|came|told|took|gave|knew|thought|said|ate|brought|bought|began|ran|wrote|chose|broke|spoke|sent|"
                "heard|taught|caught|understood|forgot|drove|flew|grew|threw|wore|had|got")


def _prev_words(text, pos, n=3):
    return re.findall(r"[A-Za-z0-9'’-]+", text[max(0, pos - 80):pos])[-n:]


def _sent_prefix(text, pos):
    seg = text[:pos]
    last = None
    for last in re.finditer(r"[.!?]+[\"')\]]*\s+", seg):
        pass
    return seg[last.end():] if last else seg


def _not_question(m, text, ctx):
    return not re.search(r"\?[\"')\]]*\s*$", text)


def _init_check(m, text, ctx):
    """'Cannot ...' and 'Got ...' are fine as fragments in lists, tables and labels."""
    if getattr(ctx, "kind", "para") in ("list", "table", "other"):
        return False
    if not _not_question(m, text, ctx):
        return False
    if re.match(r"\s+be\b", text[m.end():]):
        return "flag"  # 'Cannot be shared': a common fragment in terms and conditions
    return True


VERB_S = set(("runs costs takes needs offers includes gets starts lasts covers comes goes uses makes gives holds lets "
              "becomes contains requires provides works sells wants teaches helps shows means looks feels seems keeps "
              "builds brings leaves ends begins fits sets pays plays moves lives stays turns calls asks tells "
              "depends allows ensures involves reaches matters changes").split())


def _revert_check(m, text, ctx):
    low = m.group().lower()
    if low.startswith("revert"):
        return True
    first = low.split()[0]
    tm = re.match(r"\s*([a-z]+(?:\s+this)?)", text[m.end():], re.I)
    nxt = tm.group(1).lower() if tm else ""
    fp = bool(set(w.lower() for w in _prev_words(text, m.start(), 3)) & FIRST_PERSON) or first in ("we'll", "i'll", "we’ll", "i’ll")
    if first in ("kindly", "please", "pls"):
        return True
    if nxt == "back":
        return True if fp else "flag"
    if nxt in ("by", "within", "soon", "soonest", "shortly", "asap", "on this"):
        return True
    if re.match(r"\s*on\s+(?:your|the|our|my|this)\s+(?:appointment|booking|enquiry|inquiry|request|message|question|query|order|application|email|quotation|quote)\b", text[m.end():], re.I):
        return True
    if first == "to":
        return "flag"
    return True if fp else "flag"


def _located_check(m, text, ctx):
    w = m.group(1)
    return w.lower() not in ADDRESS_WORDS and not w[0].isdigit()


def _be_ly_check(m, text, ctx):
    return m.group(1).lower() not in BE_LY_EXCEPT


def _at_year_check(m, text, ctx):
    words = set(w.lower() for w in _prev_words(text, m.start(), 6))
    nxt = re.match(r"\s*([A-Za-z]+)", text[m.end():])
    nxt = nxt.group(1).lower() if nxt else ""
    if words & PRICE_CUES:
        return False
    if words & TIME_CUES:
        return "must"
    if nxt in YEAR_UNITS:
        return False
    return "flag"


def _modal_s_check(m, text, ctx):
    prefix = _sent_prefix(text, m.start())
    toks = re.findall(r"[A-Za-z']+", prefix)
    if not toks:
        return False
    if re.search(r"[,;:(]\s*$", prefix):
        return False
    last = toks[-1].lower()
    return last not in QWORDS and last not in NOUN_DETS


BE_PASSIVE_MUST = set("locate situate base register equip establish commit dedicate satisfy interest relate connect compose".split())
BE_PASSIVE_SOFT = {"what", "all", "step", "key", "goal", "secret", "aim", "idea", "rule", "tip", "thing", "trick", "job",
                   "point", "plan", "answer", "advice", "solution", "simple", "easy", "best", "first", "next", "main"}


def _be_passive_check(m, text, ctx):
    verb = m.group(1).lower()
    prep = m.group(2).lower()
    if verb in BE_PASSIVE_MUST:
        prev = set(w.lower() for w in _prev_words(text, m.start(), 3))
        return "flag" if prev & BE_PASSIVE_SOFT else True
    return False if prep in ("of", "as") else "flag"


def _one_of_check(m, text, ctx):
    noun = m.group(2).lower()
    if noun in STOP_NOUN or noun in ADJ_SKIP or noun in NOT_PLURAL_END_OK:
        return False
    if noun.endswith("s") and not noun.endswith("ss"):
        return False
    if noun in ONE_OF_NOUNS:
        return "must"
    if ONE_OF_ADJ_END.search(noun) or len(noun) < 3:
        return False
    return "flag"


def _every_check(m, text, ctx):
    w = m.group(2).lower()
    if m.group(2)[0].isupper() and getattr(ctx, "kind", "para") != "heading":
        return False  # proper noun or brand ('Every Skincodes formula')
    if w in NOT_PLURAL_S or w in VERB_S or w.endswith(("ss", "us", "is", "ous", "ics")):
        return False
    if re.match(r"['’]", text[m.end():m.end() + 1] or ""):
        return False
    return True


def _most_of_check(m, text, ctx):
    return m.group(1).lower() not in MOST_OF_OK


def _contact_check(m, text, ctx):
    prep = m.group(1).lower()
    prev = _prev_words(text, m.start(), 1)
    obj = re.match(r"\s*([A-Za-z]+)", text[m.end():])
    obj = obj.group(1).lower() if obj else ""
    if prep == "with" and obj not in ("us", "me", "our", "my"):
        return False
    if not prev:
        return True
    pre = _sent_prefix(text, m.start()).strip()
    if not pre:
        return True
    return prev[-1].lower() in CONTACT_CUES


def _request_check(m, text, ctx):
    prev = _prev_words(text, m.start(), 1)
    return bool(prev) and prev[0].lower() in REQUEST_CUES


def _until_day_check(m, text, ctx):
    return "from" not in [w.lower() for w in _prev_words(text, m.start(), 3)]


def _loose_check(m, text, ctx):
    prev = _prev_words(text, m.start(), 1)
    return not (prev and prev[0].lower() in {"a", "an", "the", "very", "too", "so", "quite", "fairly", "rather", "slightly", "more", "less"})


def _your_welcome_check(m, text, ctx):
    prev = _prev_words(text, m.start(), 1)
    return not (prev and prev[0].lower() in {"for", "of", "on", "after", "with", "in", "during", "by", "at", "from",
                                             "appreciate", "enjoyed", "loved", "received", "extend", "thanks", "thank"})


def _onoff_check(m, text, ctx):
    prev = _prev_words(text, m.start(), 1)
    return not (prev and prev[0].lower() in BE_PREV)


def _costumer_check(m, text, ctx):
    return not re.search(r"\bcostumes?\b|theatre|theater|\bfilm\b|cosplay|wardrobe|\bstage\b", text, re.I)


def _complementary_end_check(m, text, ctx):
    return "must" if re.search(r"free|trial|lesson|session|breakfast|class|gift|cost|charge|price|fee|offer|"
                               r"consultation|check|first|book|call|today", text, re.I) else "flag"


def _everyday_check(m, text, ctx):
    prev = _prev_words(text, m.start(), 1)
    return not (prev and prev[0].lower() in {"a", "an", "the", "our", "your", "their", "my", "his", "her", "its", "for", "of", "in", "and", "or", "every"})


def _i_check(m, text, ctx):
    prev = _prev_words(text, m.start(), 1)
    return not (prev and prev[0].lower() in {"step", "section", "chapter", "part", "item", "point", "type", "class", "grade",
                                             "phase", "stage", "article", "clause", "page", "figure", "fig", "table",
                                             "appendix", "no", "number", "vitamin", "plan", "level"})


YEARS_NOUNS_SAFE = ("experience|warranty|guarantee|session|lesson|treatment|trip|workshop|package|programme|program|"
                    "contract|lease|history|training|membership|subscription|coverage|insurance|tenure|delivery|"
                    "turnaround|consultation|appointment|hotline")
# nouns that can also be a verb or the start of the next clause ('after 3 months support ends')
YEARS_NOUNS_AMBIG = ("notice|work|class|course|trial|tour|drive|walk|ride|plan|stay|delay|wait|shift|break|service|"
                     "cleaning|slot|window|period|interval|support")
YEARS_NOUNS = YEARS_NOUNS_SAFE + "|" + YEARS_NOUNS_AMBIG
YEARS_PREPS = {"after", "in", "within", "over", "for", "every", "during", "before", "until", "till", "by", "than", "last",
               "next", "past", "each", "per", "from", "since", "throughout", "of", "at", "on", "about", "around", "every"}
YEARS_CLAUSE_VERBS = {"is", "are", "was", "were", "will", "can", "could", "would", "may", "might", "must", "should",
                      "ends", "end", "starts", "start", "begins", "begin", "resumes", "resume", "includes", "comes",
                      "applies", "costs", "takes", "lasts", "stops", "expires", "has", "have", "does", "did"}


def _years_noun_check(m, text, ctx):
    words = m.group().lower().split()
    if len(words) < 3 or words[0] in ("a", "an", "the") or "-" in words[0]:
        return True
    noun = words[-1]
    if noun not in YEARS_NOUNS_AMBIG.split("|"):
        return True
    prev = _prev_words(text, m.start(), 1)
    nxt = re.match(r"\s+([A-Za-z']+)", text[m.end():])
    if (prev and prev[0].lower() in YEARS_PREPS) or (nxt and nxt.group(1).lower() in YEARS_CLAUSE_VERBS):
        return "flag"
    return True


LET_DET = {"the", "a", "an", "this", "that", "these", "those", "my", "your", "our", "their", "his", "her", "its", "each",
           "every", "all", "any", "some", "no", "one", "two", "three", "another", "other", "school", "work", "bed",
           "town", "church", "court", "hospital", "front", "back", "end", "point", "top", "next", "me", "us", "you",
           "them", "him", "it", "there", "here"}


def _let_to_check(m, text, ctx):
    w = m.group(1)
    if w is None:  # the 'make you to feel' branch
        return True
    wl = w.lower()
    return not (wl in LET_DET or wl.endswith("s"))


MORE_ADJ_AFTER_THAN = set(("cheap fast big small safe clean quick strong nice high low long short tall young old hot cold "
                           "rich soft hard fresh bright dark warm cool white wide thin thick deep loud sharp tight large "
                           "new clear easy busy happy heavy early healthy cheerful clever wise pretty useful practical "
                           "smart reliable convenient comfortable").split())


def _despite_clause_check(m, text, ctx):
    mid = m.group(1).lower().split()
    if any(w in ("that", "which", "who") for w in mid):
        return False
    return not re.match(r"despite\s+the\s+fact\s+that\b", m.group(0), re.I)


def _is_opened_check(m, text, ctx):
    return not re.match(r"\s+by\b", text[m.end():], re.I)


def _if_will_check(m, text, ctx):
    return m.group(1).lower() not in ("excuse", "allow", "permit", "kindly", "please", "bear", "follow")


def _more_adj_check(m, text, ctx):
    tail = text[m.end():]
    t = re.match(r"\s+than\s+([A-Za-z]+)", tail)
    if t:
        return "flag" if t.group(1).lower() in MORE_ADJ_AFTER_THAN else True
    if re.match(r"\s*[\"”')\]]*\s*(?:[.,;:?!]|$)", tail):
        return "flag"
    return False


DO_SING_SKIP = set(("children teeth feet people men women staff team family crew police data media fish sheep deer cattle "
                    "mice geese group committee council board audience public couple majority minority government band "
                    "best own first last next same usual following rest other main whole entire right left others ones "
                    "one").split())


def _do_sing_check(m, text, ctx):
    n = m.group(1).lower()
    return not (n in DO_SING_SKIP or n.endswith("s"))


PEOPLE_PREPS = {"of", "for", "to", "with", "by", "from", "about", "among", "the", "between", "like", "than"}


def _people_sing_check(m, text, ctx):
    prev = _prev_words(text, m.start(), 1)
    if prev and prev[0].lower() in PEOPLE_PREPS:
        return False
    before = text[max(0, m.start() - 40):m.start()]
    if re.search(r"\b(?:each|one|none|either|neither|every one)\s+of\b[^.!?]*$", before, re.I):
        return False
    return True


def _the_place_check(m, text, ctx):
    tail = text[m.end():]
    cm = re.match(r"\s*,\s*(?:and\s+|or\s+)?(?-i:[A-Z])", tail)
    if cm:
        return False  # 'the Singapore, Malaysia and Thailand markets'
    if re.match(r"\s*(?:[.;:!?)\"”']|$|,)", tail):
        return True
    nm = re.match(r"\s+([A-Za-z]+)(\s+(?-i:[A-Z]))?", tail)
    if not nm:
        return False
    w = nm.group(1).lower()
    if w == "to":
        return not nm.group(2)  # 'the Singapore to Kuala Lumpur route'
    return w in {"is", "are", "was", "has", "have", "for", "with", "in", "on", "at", "since", "because", "so", "we",
                 "you", "they", "where", "which"}


NUM_SING_LABELS = {"step", "section", "chapter", "part", "item", "point", "type", "class", "grade", "phase", "stage",
                   "article", "clause", "page", "figure", "fig", "table", "appendix", "no", "number", "plan", "level",
                   "day", "week", "month", "year", "version", "room", "unit", "lot", "block", "tier", "option", "route",
                   "bus", "line", "track", "gate", "exit", "hall", "q", "form", "rule", "rank", "tab"}
NUM_SING_NEXT = {"of", "from", "to", "for", "and", "or", "in", "on", "at", "with", "before", "after", "ago", "later",
                 "earlier", "only", "per", "a", "each", "every"}


def _num_sing_unit_check(m, text, ctx):
    num, unit = m.group(1).lower(), m.group(2).lower()
    if unit == "time" and num == "few":
        return False
    prev = _prev_words(text, m.start(), 1)
    if prev and prev[0].lower() in NUM_SING_LABELS:
        return False
    tail = text[m.end():]
    if re.match(r"\s*[\"”')\]]*\s*(?:[.,;:!?]|$)", tail):
        return True
    nm = re.match(r"\s+([A-Za-z]+)\s*(.{0,30})", tail)
    if not nm or nm.group(1).lower() not in NUM_SING_NEXT:
        return False
    if nm.group(1).lower() in ("and", "or", "to") and re.match(
            r"(?:\d+|" + NUMW + r"|a|an)\s+(?:minute|hour|day|night|week|month|year|time)\b", nm.group(2), re.I):
        return False  # 'a 2 day and 3 night package'
    return True


PRON_CUES = set(("do does did don't doesn't didn't will would can could should shall may might must won't wouldn't "
                 "couldn't shouldn't can't cannot to let lets letting let's make makes made making help helps helped "
                 "helping watch watches watched watching see sees saw seen seeing hear hears heard notice noticed "
                 "have had having has recommend recommends recommended suggest suggests suggested ask asks asked "
                 "insist insists insisted request requests requested demand demands demanded require requires "
                 "required propose proposes proposed prefer prefers preferred important essential vital advise advises "
                 "advised urge urges urged necessary crucial").split())
PRON_OBJ_PREV = set("keep keeps kept leave leaves left get gets got find found feel feels felt want wants wanted like "
                    "wipe wash rinse pull push hold set turn paint cut call consider render".split())
PRON_AMBIG = {"clean", "open", "close", "fit", "last", "mean", "suit", "run", "check"}


def _pron_agree_check(m, text, ctx):
    pron, verb = m.group(1).lower(), m.group(2).lower()
    rest = text[m.start():]
    prefix = _sent_prefix(text, m.start())
    if re.match(r"\W*(?:how|what|where|when|why|who|which)\b", prefix, re.I) and re.match(r"[^.!]*\?", rest):
        return False  # the question rules deal with these
    if not re.sub(r"[\s\"'(\[“‘#>*\-\d.)]+", "", prefix):
        return True  # first word of the sentence
    words = [w.lower() for w in _prev_words(text, m.start(), 3)]
    if any(w in PRON_CUES for w in words):
        return False
    if pron == "it" and words and words[-1] in PRON_OBJ_PREV:
        return False
    if pron == "it" and verb in PRON_AMBIG:
        return "flag"
    return True


def _textspeak_check(m, text, ctx):
    """A following . , ! ? counts only when a space, quote, bracket or the end follows it ('tq.com.my' is a domain)."""
    nxt = text[m.end():m.end() + 2]
    if nxt[:1] in (".", ",", "!", "?") and len(nxt) == 2 and not re.match(r"[\s\"'’”)\]]", nxt[1]):
        return False
    if m.group() == "TQ":
        # all capitals: a brand or code unless it stands alone before punctuation or the end of the line
        return "flag" if re.match(r"\s*(?:[.,!?]|$)", text[m.end():]) else False
    return True


def _thousand_dot_check(m, text, ctx):
    g = m.group(1)
    if g.count(".") == 3:
        return False
    before = text[max(0, m.start() - 12):m.start()]
    after = text[m.end():m.end() + 24]
    cur_b = re.search(r"(?:RM|S?\$|US\$|SGD|USD|MYR|VND|IDR|€|£)\s?$", before)
    cur_a = re.match(r"\s*(?:VND|IDR|USD|SGD|RM|MYR|dong|đ|₫)\b", after, re.I)
    count = re.match(r"\s*(?:sq\.?\s?ft|sqft|sq\.?\s?m|square|customers|clients|people|users|visitors|members|patients|"
                     r"students|employees|projects|products|orders|views|followers|reviews|downloads|subscribers|units|"
                     r"homes|houses|properties|installations|stores|branches|items|pieces|sales|jobs|cases|bookings|"
                     r"appointments|participants|attendees|guests|families|parents|children|kids|vehicles|cars|trees|"
                     r"accounts|pages|keywords|leads|visits|sessions|clicks|impressions|candidates|applicants)\b", after, re.I)
    if cur_b or cur_a or count:
        return "must"
    return "flag"


CAUSATIVE = {"let", "lets", "make", "makes", "made", "help", "helps", "helped", "have", "has", "had", "watch", "watches",
             "see", "sees", "saw", "hear", "hears", "heard", "get", "gets", "got", "keep", "keeps", "kept", "leave",
             "leaves", "left", "feel", "feels", "felt", "bid", "force", "forces", "does", "did", "do", "will", "would",
             "can", "could", "may", "might", "must", "should", "shall", "to", "not", "doesn't", "didn't", "don't", "won't",
             "let's", "doesn’t", "didn’t", "don’t", "won’t", "let’s", "and", "or", "then", "whether"}


def _consist_check(m, text, ctx):
    return "flag" if re.search(r"\b(?:team|company|group|clinic|firm|class)\s+consist", m.group(), re.I) else True


def _all_of_check(m, text, ctx):
    return m.group(1).lower() in PERSON_NOUNS


def _time_h_check(m, text, ctx):
    pre = " ".join(w.lower() for w in _prev_words(text, m.start(), 2))
    post = text[m.end():m.end() + 14]
    if re.search(r"\b(?:from|at|until|till|by|between|open|opens|close|closes|to|before|after)\b", pre) or \
            re.match(r"\s*(?:to|-|until)\s+\d{1,2}h\d\d", post):
        return True
    return "flag"

UNCOUNT = ("informations|advices|equipments|furnitures|feedbacks|softwares|knowledges|evidences|homeworks|"
           "luggages|baggages|machineries|infos|datas|jewelleries|jewelries|sceneries|underwears|clothings|"
           "footwears|cutleries|stationeries|hardwares|slangs|musics|transportations")
DET_BEFORE_STAFFS = set("our your their my his her its the these those all some many several few more other any no each "
                        "every both most various numerous multiple two three four five six seven eight nine ten twelve "
                        "twenty friendly professional experienced trained qualified skilled helpful polite dedicated new "
                        "local courteous knowledgeable certified licensed expert additional extra full part-time "
                        "temporary permanent senior junior our".split())


def _staffs_check(m, text, ctx):
    prev = re.search(r"([A-Za-z0-9-]+)\s+$", text[:m.start()])
    w = prev.group(1).lower() if prev else ""
    return "must" if (w in DET_BEFORE_STAFFS or re.match(r"\d", w)) else "flag"


def _accommodations_check(m, text, ctx):
    return ctx.variant == "en-GB"


L1_RULES = [
    R("L1-UNCOUNT", "L1", "must", r"\b(?:" + UNCOUNT + r")\b",
      "Uncountable noun used as a plural.", "Use the singular: information, advice, equipment, furniture, feedback, software."),
    R("L1-UNCOUNT-ACCOM", "L1", "must", r"\baccommodations\b",
      "'accommodation' is uncountable in British English.", "accommodation", check=_accommodations_check),
    R("L1-UNCOUNT-TRAINING", "L1", "should", r"\btrainings\b",
      "'training' is usually uncountable.", "training sessions (or training)"),
    R("L1-UNCOUNT-VERBABLE", "L1", "flag", r"\b(?:stuffs|rubbishes|traffics|progresses)\b",
      "Plural form of an uncountable noun (fine only as a verb).", "stuff / rubbish / traffic / progress"),
    R("L1-UNCOUNT-STAFFS", "L1", "flag", r"\bstaffs\b",
      "'staff' is already plural (fine only as a verb: 'who staffs the desk').", "staff", check=_staffs_check),
    R("L1-UNCOUNT-RESEARCHES", "L1", "must",
      r"\b(?:many|several|some|these|those|recent|various|numerous|few|past|previous)\s+researches\b",
      "'research' is uncountable.", "research (or 'studies')"),
    R("L1-DAMAGES-TO", "L1", "flag", r"\bdamages\s+to\b",
      "'damages' is a legal term; 'damage to the car' is the usual noun.", "damage to"),
    R("L1-PREP-DISCUSS", "L1", "must", r"\bdiscuss(?:es|ed|ing)?\s+about\b",
      "'discuss' takes no preposition.", "discuss it"),
    R("L1-PREP-MENTION", "L1", "must", r"\bmention(?:s|ed|ing)?\s+about\b",
      "'mention' takes no preposition.", "mention it"),
    R("L1-PREP-EMPHASISE", "L1", "must", r"\bemphasi[sz](?:e|es|ed|ing)\s+on\b",
      "'emphasise' takes no preposition.", "emphasise the point (or 'place emphasis on')"),
    R("L1-PREP-STRESS", "L1", "flag", r"\bstress(?:es|ed|ing)?\s+on\b",
      "Verb 'stress' takes no preposition (noun 'stress on' is fine).", "stress the point"),
    R("L1-PREP-COPE", "L1", "must", r"\bcop(?:e|es|ed|ing)\s+up\b", "Wrong phrasal verb.", "cope with"),
    R("L1-REDUND-RETURN", "L1", "must", r"\b(?:return|returns|returned|returning)\s+back\b",
      "'back' repeats the meaning.", "return"),
    R("L1-REDUND-REVERT", "L1", "must", r"\brevert(?:s|ed|ing)?\s+back\b",
      "'back' repeats the meaning.", "reply (or 'revert' alone in the sense 'go back')"),
    R("L1-REDUND-REPLY", "L1", "must", r"\brepl(?:y|ies|ied|ying)\s+back\b",
      "'back' repeats the meaning.", "reply"),
    R("L1-REDUND-REPEAT", "L1", "must", r"\brepeat(?:s|ed|ing)?\s+again\b",
      "'again' repeats the meaning.", "repeat"),
    R("L1-REDUND-EACH", "L1", "should", r"\beach and every\b", "Doubled meaning.", "each (or every)"),
    R("L1-PREP-ENTER", "L1", "flag", r"\benter(?:s|ed|ing)?\s+into\b",
      "'enter into' is right for agreements, wrong for places and data.", "enter (a room, a code)"),
    R("L1-PREP-COMPRISE", "L1", "must", r"\bcompris(?:e|es|ed|ing)\s+of\b",
      "'comprise' takes no 'of'.", "comprises / is made up of / consists of"),
    R("L1-PREP-CONSIST", "L1", "must", r"\bconsist(?:s|ed|ing)?\s+from\b", "Wrong preposition.", "consists of"),
    R("L1-PREP-APPROACH", "L1", "flag", r"\b(?:we|they|you|to|will|can|should)\s+approach\s+to\b",
      "The verb 'approach' takes no 'to'.", "approach the problem"),
    R("L1-PREP-LACK", "L1", "flag", r"\b(?:lacks\s+of|(?:we|they|you|who|which)\s+lack\s+of)\b",
      "The verb 'lack' takes no 'of' (noun 'lack of' is fine).", "lack experience / a lack of experience"),
    R("L1-PREP-FOCUS", "L1", "must", r"\bfocus(?:es|ed|ing)?\s+in\b", "Wrong preposition.", "focus on"),
    R("L1-REVERT", "L1", "must",
      r"\brevert(?:s|ed|ing)?\s+(?:back\s+)?to\s+(?:you|us|me|him|her|them|the\s+client|the\s+customer)\b"
      r"|\b(?:kindly|please|pls|will|shall|we'll|i'll|to)\s+revert(?:s|ed|ing)?\b"
      r"(?=\s*(?:[.,;:!?)]|$)|\s+(?:by|within|soon|soonest|shortly|asap|once|after|when|with|on\s+this|back)\b"
      r"|\s+on\s+(?:your|the|our|my|this)\s+(?:appointment|booking|enquiry|inquiry|request|message|question|query|order|application|email|quotation|quote)\b)",
      "'revert' means go back to an earlier state, not 'reply'.", "reply / get back to you", check=_revert_check),
    R("L1-FORMULA-KINDLY", "L1", "flag", r"\bkindly\b", "Overformal Malaysian-English formula.", "please (or cut)"),
    R("L1-FORMULA-INFORMED", "L1", "flag", r"\b(?:please|kindly) be (?:informed|advised|noted|reminded)\b", "Overformal formula.", "cut it and state the news"),
    R("L1-FORMULA-NEEDFUL", "L1", "must", r"\bdo the needful\b", "Stock phrase from South Asian and Malaysian English.", "say what needs doing"),
    R("L1-FORMULA-HEREWITH", "L1", "flag", r"\bherewith\b", "Overformal.", "cut it (or 'attached')"),
    R("L1-FORMULA-ENDEAVOUR", "L1", "flag", r"\bendeavou?r(?:s|ed|ing)?\b", "Overformal.", "try"),
    R("L1-CALQUE-OPENCLOSE", "L1", "must",
      r"\b(?:open|opens|opened|opening|close|closes|closed|closing)\s+(?:the |your |all |my |our )?(?:lights?|air-?\s?con|aircon|fans?|tv|television|lamps?)\b",
      "Calque from Malay/Chinese: open/close for switches.", "turn on / turn off"),
    R("L1-CALQUE-BORROW", "L1", "must", r"\bborrow(?:s|ed|ing)?\s+(?:me|us|you|him|her|them)\b",
      "'borrow' means take; 'lend' means give.", "lend me"),
    R("L1-CALQUE-ISIT", "L1", "must", r",\s*is it\s*\?", "Tag question from Malaysian English.", "rewrite as a plain question"),
    R("L1-CALQUE-WHEREGOT", "L1", "must", r"\bwhere got\b", "Manglish.", "Where is there ...? / Is there ...?"),
    R("L1-PARTICLE", "L1", "must", r"\b(?:lah|lor|leh|mah|meh|hor)\b", "Manglish particle.", "delete"),
    R("L1-INIT-GOT", "L1", "flag", r"^(?:Got)\b", "Sentence starts with 'Got' and no subject.", "We have ... / There is ...", scope="s", check=_init_check),
    R("L1-INIT-CANNOT", "L1", "must", r"^(?:Cannot|Can't|Cant)\b", "Sentence starts with 'Cannot' and no subject.", "You cannot ...", scope="s", check=_init_check),
    R("L1-ALREADY", "L1", "flag", r"\balready\s*[.!?]", "Clause-final 'already' used as a perfect marker.", "use the present perfect: We have finished.", flags=re.I),
    R("L1-IS-IMPORTANT", "L1", "must",
      r"^(?:Is|Was)\s+(?:very\s+|also\s+|so\s+|quite\s+)?(?:a\s+)?(?:important|necessary|possible|better|easy|difficult|good|best|recommended|advisable|hard|essential|vital|useful|helpful|must)\b",
      "Missing dummy subject 'It'.", "It is important to ...", scope="s", check=_not_question),
    R("L1-DOUBLE-COMPARATIVE", "L1", "must",
      r"\b(?:more|most)\s+(?:better|best|worse|worst|(?:" + COMP_STEMS + r")(?:er|est))\b",
      "Double comparative or superlative.", "better / easier (no 'more')"),
    R("L1-ABLE-CAN", "L1", "must", r"\b(?:able to can|can able to|can able)\b", "Double modal.", "can / is able to"),
    R("L1-THE-DAY", "L1", "flag", r"\bthe\s+" + MONTH_OR_DAY + r"\b", "Article before a day name (fine only for a specific day).", "Monday to Friday"),
    R("L1-IN-DAY", "L1", "must", r"\bin\s+" + MONTH_OR_DAY + r"s?\b", "Wrong preposition with a weekday.", "on Monday"),
    R("L1-LOCATED-AT", "L1", "flag", r"\blocated\s+at\s+((?-i:[A-Z])[\w'’-]*)",
      "Use 'in' with a city, town or district ('located in Kuching'). Keep 'at' for a street address or a building.",
      "located in Kuching", check=_located_check),
    R("L1-BE-LY", "L1", "flag",
      r"\b(?:is|are|was|were|am|be)\s+(?:(?:very|so|too|quite|really|extremely|highly|fairly|more|most)\s+)?([a-z]{3,}ly)\s*(?:[.,;:!?)]|$|and\b|or\b|but\b)",
      "Adverb used where an adjective is needed.", "use the adjective: professional, not professionally", check=_be_ly_check),
    R("L1-LY-ADJ", "L1", "should",
      r"\b(?:is|are|was|were|am|be)\s+professionally\s+(?:ready|friendly|helpful|kind|polite|fast|quick|happy|available|reliable|careful|good|nice|efficient|responsive)\b",
      "'professionally' before an adjective usually stands for a second adjective.",
      "professional and friendly; or drop it: ready to help"),
    R("L1-AT-YEAR", "L1", "must", r"\bat\s+(?:19[89]\d|20[0-3]\d)\b",
      "'at' before a year.", "in 2026", check=_at_year_check),
    R("L1-PLURAL-IRREG", "L1", "must", r"\b(?:childrens|mens|womens|teeths|feets|mices|womans)\b",
      "Irregular plural doubled.", "children, men, women, teeth, feet, mice, woman"),
    R("L1-PEOPLES", "L1", "flag", r"\bpeoples\b",
      "'peoples' is right for ethnic groups or nations; for persons use 'people'.", "people"),
    R("L1-MODAL-VERB-S", "L1", "must",
      r"\b(?-i:should|can|could|will|would|must|may|might|shall)\s+(?:not\s+)?(?:has|" + "|".join(v + "s" for v in "install fix repair replace clean check offer provide use ensure make take give help inspect test recommend handle include need want arrive work perform deliver visit call explain remove treat apply book contact get see come go find".split()) + r")\b"
      r"|\b(?:does|did|don'?t|doesn'?t|didn'?t)\s+(?:not\s+)?(?:has|" + "|".join(v + "s" for v in "install fix repair replace clean check offer provide use ensure make take give help inspect test recommend handle include need want arrive work perform deliver visit call explain remove treat apply book contact get see come go find".split()) + r")\b",
      "Verb after a modal or 'do' takes no -s.", "use the base form: can visit, does not offer", check=_modal_s_check),
    R("L1-PERFECT-BASE", "L1", "must",
      r"\b(?:have|has|had)\s+(?:serve|provide|install|replace|deliver|perform|receive|inspect|arrive|finish)\b",
      "Base verb after 'have/has/had': participle needed.", "have served / has provided"),
]

DET_OBJ = r"(?:the|a|an|your|our|their|my|his|her|its|this|that|these|those|you|us|them|it|him|me|all|any|some|more|every|each|new|both)"
GER_MUST = ("provide|install|remove|replace|ensure|deliver|inspect|renovate|upgrade|purchase|arrange|maintain|prepare|"
            "select|assemble|obtain|receive|achieve|improve|reduce|increase|avoid|create|make|take|give|get|buy")
ON_OFF_OBJ = (r"(?:(?:the|your|our|my|its)\s+(?:main\s+)?(?:air-?\s?con(?:ditioner)?|aircon|lights?|lamps?|fans?|tv|"
              r"television|power|switch(?:es)?|heater|computer|laptop|machine|engine|device|appliances?|gas|water|"
              r"supply|electricity|breaker|taps?)|it\s+back)\b")
NUMW = r"(?:[2-9]|\d{2,}|two|three|four|five|six|seven|eight|nine|ten|twelve|fifteen|twenty|thirty|forty|fifty)"
CUR = r"(?:RM|S?\$|US\$|SGD|USD|VND|MYR)"

NEW_RULES = [
    # ---- 2a sentence structure
    R("L1-ALTHOUGH-BUT", "L1", "must", r"^[\"'(\[]*(?:although|though|even\s+though|even\s+if)\b[^,.;:!?]*,\s*(?:but|yet)\b",
      "'although' and 'but' do not go together in one sentence.", "Although we are small, we handle every project carefully.", scope="s"),
    R("L1-BECAUSE-SO", "L1", "must",
      r"^[\"'(\[]*(?:because|since)\b[^,.;:!?]*,\s*so\s+(?:you|we|i|it|they|he|she|the|our|your|their|my|this|these|those|there|everyone|all)\b",
      "'because' and 'so' do not go together in one sentence.", "Because our price is fixed, you will not pay extra.", scope="s"),
    R("L1-DESPITE-OF", "L1", "must", r"\bdespite\s+of\b", "'despite' takes no 'of'.", "despite the rain / in spite of the rain"),
    R("L1-AM-AGREE", "L1", "must", r"\b(?:am|is|are|was|were|be|been|being)\s+(?:not\s+)?(?:agree|disagree)\b",
      "'agree' is a verb and needs no 'be'.", "I agree / they disagree"),
    R("L1-BE-BASE-STATIVE", "L1", "must",
      r"\b(?:is|am|are|was|were)\s+(?:not\s+)?(?:depend|belong|consist|exist|happen|occur|rely)\b",
      "'be' plus a base verb: the verb needs no 'be'.", "depends / belongs / consists / exists / happens"),
    R("L1-PASSIVE-INTRANS", "L1", "must",
      r"\b(?:was|were|is|are|be|been)\s+(?:(?:not|also|already)\s+)?(?:happened|occurred|arrived|died|disappeared|appeared|vanished|existed|remained|stayed|fallen)\b(?!\s+at\b)",
      "Intransitive verb used in the passive.", "happened / occurred / arrived (no 'was')"),
    R("L1-BE-BASE-PASSIVE", "L1", "must",
      r"\b(?:is|are|was|were|be|am)\s+(?:(?:also|now|well|fully|all)\s+)?(locate|situate|base|register|equip|establish|commit|dedicate|satisfy|interest|relate|connect|compose|"
      r"design|make|build|use|train|test|cover|schedule|require|need|expect|allow|divide|involve|concern)\s+"
      r"(in|at|on|with|to|by|of|for|from|into|as)\b",
      "Passive needs the past participle ('-ed' form).", "is located in / are registered with / are trained in",
      check=_be_passive_check),
    R("L1-WAS-FOUND-YEAR", "L1", "flag", r"\b(?:was|were)\s+found\s+(?:in|on|at)\s+(?:19|20)\d\d\b",
      "'found' means discover; 'founded' means start a company.", "was founded (same year, same words, with '-ed')"),
    R("L1-ONE-OF-SING", "L1", "must",
      r"\bone\s+of\s+(?:the|our|my|your|their|his|her|its|these|those|this|that)\s+((?:[A-Za-z-]+\s+){0,3}?)([A-Za-z-]+)"
      r"(?=\s+(?:in|at|on|for|that|who|which|is|are|was|were|to|with|and|by|near|across|from)\b|\s*[,.;:!?)]|\s*$)",
      "'one of' needs a plural noun.", "one of the best clinics in Kuching", scope="s", check=_one_of_check),
    R("L1-EVERY-PLURAL", "L1", "must", r"\b(every|each|another)\s+([a-z]{3,}s)\b",
      "'every', 'each' and 'another' take a singular noun.", "every customer / each item / another question",
      check=_every_check),
    R("L1-MOST-OF-BARE", "L1", "must", r"\bmost\s+of\s+((?-i:[a-z])[a-z'’]*)",
      "'most of' needs 'the' or 'my' before the noun.", "most of the homeowners / most homeowners", check=_most_of_check),
    R("L1-VERB-OBJ-PATTERN", "L1", "must",
      r"\b(?:explain|explains|explained|explaining|describe|describes|described|describing)\s+(?:you|me|us)\b(?!\s+(?:as|to)\b)",
      "'explain' and 'describe' do not take a person directly.", "explain the process to you / describe the problem to us"),
    R("L1-VERB-OBJ-PATTERN", "L1", "must", r"\bmention(?:s|ed|ing)?\s+(?:me|us|you|him|her)\s+about\b",
      "'mention' takes no person and no 'about'.", "mention it to me"),
    R("L1-VERB-OBJ-PATTERN", "L1", "must", r"\bsuggest(?:s|ed|ing)?\s+(?:you|me|us|him|her|them)\s+to\b",
      "'suggest' does not take 'person + to'.", "suggest you book early / recommend you to book"),
    R("L1-LOOK-FORWARD-BASE", "L1", "must",
      r"\blook(?:s|ed|ing)?\s+forward\s+to\s+(?:hear|serve|see|speak|talk|meet|receive|assist|welcome|discuss|read|get|have|be|do"
      r"|work(?=\s+(?:with|together)\b)|help(?=\s+(?:you|them|your|our|with|us)\b))\b",
      "'look forward to' takes an -ing form.", "look forward to hearing from you"),
    R("L1-COMMITTED-TO-BASE", "L1", "must",
      r"\b(?:commit(?:ted|s)?|dedicat(?:ed|es)|devot(?:ed|es))\s+to\s+(?:provide|give|help|deliver|ensure|offer|serve|make|bring|create|build|achieve|maintain|support|satisfy|keep|do|be|take|produce|supply|improve|assist|protect|find)\b",
      "'committed to' takes an -ing form.", "committed to providing"),
    R("L1-AUX-PAST", "L1", "must",
      r"\b(?:(?:did|does|do)\s+not|didn'?t|doesn'?t|don'?t)\s+(?:" + GOT_NEG_PAST + r")\b(?![-\w])"
      r"|\b(?:we|they|he|she|it|you|i|who)\s+(?:did|does)\s+(?:" + GOT_NEG_PAST.replace("|had|got", "") + r")\b(?![-\w])",
      "After 'do/does/did' the verb stays in the base form.", "did not go / does not come / did not tell"),
    R("L1-PERFECT-PAST", "L1", "must",
      r"\b(?:has|have|had)\s+(?:(?:not|never|already|just|also)\s+)?(?:went|did|came|saw|took|gave|wrote|chose|began|broke|ran|drank|sang|swam|spoke|stole|drove|flew|grew|knew|threw|wore|ate|fell|forgot|rode)\b(?![-\w])",
      "After 'has/have/had' use the past participle.", "has gone / have seen / has taken"),
    R("L1-PREP-GERUND", "L1", "must", r"\b(?:by|before|after|without)\s+(?:" + GER_MUST + r")\s+" + DET_OBJ + r"\b",
      "After a preposition the verb needs '-ing'.", "by providing / before installing / after removing"),
    R("L1-PREP-GERUND", "L1", "flag",
      r"\b(?:in|of|for|about|at|from)\s+(?:provide|renovate|replace|assemble|obtain|achieve|improve|reduce|avoid|create|inspect|deliver)\s+[a-z]+",
      "After a preposition the verb needs '-ing'.", "experience in renovating houses"),
    R("L1-ON-OFF-VERB", "L1", "must",
      r"\b(?:we|you|i|they|please|pls|kindly|let's)\s+(?:on|off)\s+" + ON_OFF_OBJ,
      "'on' and 'off' are not verbs.", "turn on / turn off", check=_onoff_check),
    R("L1-ON-OFF-VERB", "L1", "must",
      r"^off\s+(?:the|all|your)\s+(?:main\s+)?(?:lights?|fans?|aircon|air-?\s?con|power|tv|switch|computer|appliances?|devices?|taps?|gas|water)\b",
      "'off' is not a verb.", "Turn off the lights", scope="s"),
    R("L1-N-YEARS-NOUN", "L1", "must",
      r"\b(?:a|an)\s+" + NUMW + r"\s+(?:years|months|weeks|days|hours|minutes)\b(?!['’])(?=\s+\w)"
      r"|\b" + NUMW + r"\s+(?:years|months|weeks|days|hours|minutes)\s+(?:" + YEARS_NOUNS + r")\b"
      r"|\b\d+-(?:years|months|weeks|days)\b"
      r"|\b(?:a|an|the)\s+" + NUMW + r"\s+(?:years|months)\s+old\b",
      "A number plus a time unit before a noun needs the singular with a hyphen, or 'of'.",
      "a 5-year warranty / a 3-hour session / 20 years' experience / 20 years of experience",
      check=_years_noun_check),
    R("L1-HOW-LONG-TIME", "L1", "must", r"\bhow\s+long\s+time\b", "'how long' already means 'how much time'.", "How long does it take?"),
    R("L1-CONTACT-WITH", "L1", "must", r"\bcontact(?:s|ed|ing)?\s+(with|to)\b",
      "'contact' used as a verb takes no preposition.", "contact us", check=_contact_check),
    R("L1-REQUEST-FOR-VERB", "L1", "must", r"\b(?:request|requested|requesting)\s+for\b",
      "The verb 'request' takes no 'for' (the noun 'a request for' is fine).", "request a quote", check=_request_check),
    R("L1-UNTIL-RANGE", "L1", "must",
      r"\b" + CUR + r"\s?\d[\d,.]*\s*(?:k|m|million)?\s+until\s+" + CUR + r"?\s?\d"
      r"|\b\d+\s+until\s+\d+\s+(?:weeks?|days?|months?|years?|hours?|minutes?|units?|people|pax|per\s?cent|%)",
      "A range of amounts uses 'to', not 'until'.", "RM35,000 to RM50,000 / 2 to 3 weeks"),
    R("L1-UNTIL-RANGE", "L1", "must", r"\b" + MONTH_OR_DAY + r"\s+until\s+" + MONTH_OR_DAY + r"\b",
      "A range of days uses 'to'.", "Monday to Friday", check=_until_day_check),
    R("L1-IF-COMPARE", "L1", "must", r"\bif\s+compare\s+(?:with|to)\b", "Wrong form after 'if'.", "If you compare ... / Compared with ..."),
    R("L1-IF-COMPARE", "L1", "flag", r"\bif\s+compared\s+(?:with|to)\b", "Check the clause: 'If compared' is stiff.", "Compared with ..."),
    R("L1-IF-COMPARE", "L1", "flag", r"^compare\s+(?:with|to)\b", "Sentence starts with a bare 'compare'.", "Compared with last year, ...", scope="s"),
    R("L1-BY-OURSELF", "L1", "must", r"\b(?:ourself|theirselves|theirself|hisself|ourselfs|yourselfs|themselfs)\b",
      "Wrong reflexive pronoun.", "ourselves / themselves / himself"),
    R("L1-BY-OURSELF", "L1", "flag", r"\bthemself\b", "'themself' is accepted for one person only in some styles.", "themselves"),
    R("L1-TEXTSPEAK", "L1", "must",
      r"(?<![\d\-/@.])(?-i:\b(?:pls|plz|tq|thx|thnx|tmr|tmrw|bcos|bcoz|gonna|wanna|gotta|ur|u|ppl|abt|rgds|tks|thks|luv"
      r"|Pls|Plz|Thx|Thnx|Tq|Tks|Thks|Tmr|Tmrw|Rgds|TQ)\b)(?![-\w/@])",
      "Text-message spelling.", "write the full word", check=_textspeak_check),
    # ---- 2b confusables and typos
    R("CONF-ITS", "L1", "must", r"\bit['’]s\s+own\b", "'it's' means 'it is'. The possessive is 'its'.", "its own"),
    R("CONF-ITS", "L1", "must", r"\bits\s+(?:a|an|not|been)\b(?![-\w])", "'its' is possessive. 'It is' is 'it's'.", "it's a / it's not / it's been"),
    R("CONF-ITS", "L1", "must",
      r"\bits\s+(?:important|necessary|possible|essential|vital|recommended|advisable|better|best|easy|easier|hard|difficult|okay|ok|fine|true|clear|obvious|likely|unlikely|safe|safer|worth)\s+(?:to|that|if)\b",
      "'its' is possessive. 'It is' is 'it's'.", "it's important to"),
    R("CONF-ITS", "L1", "must", r"\bits\s+worth\s+(?:it|the|every|a|an|\d|considering|checking|doing|noting|trying|buying|visiting)\b",
      "'its' is possessive. 'It is' is 'it's'.", "it's worth it"),
    R("CONF-YOUR-WELCOME", "L1", "must",
      r"\byour\s+welcome(?=\s*[.!?,;]|\s*$|\s+(?:to|here|any|anytime|back|again)\b)",
      "'your' is possessive. 'You are' is 'you're'.", "You're welcome", check=_your_welcome_check),
    R("CONF-THERE-OWN", "L1", "must", r"\btheir\s+(?:is|are|was|were)\b|\bthere\s+own\b",
      "'their' (belonging to them) and 'there' (place) are mixed up.", "there is / there are / their own"),
    R("CONF-THEN-THAN", "L1", "must",
      r"\b(?:cheaper|better|rather|other|higher|lower|bigger|faster|larger|smaller|greater|worse|easier|longer|shorter|stronger|older|newer|quicker|healthier|safer|simpler|cleaner)\s+then\b",
      "'then' is about time. Comparisons use 'than'.", "cheaper than / better than"),
    R("CONF-THEN-THAN", "L1", "must",
      r"\b(?:more|less|fewer)\s+then\s+(?:\d|a\b|one|two|three|four|five|six|seven|eight|nine|ten|twenty|thirty|fifty|hundred|half|double|once|twice|enough|just|\$|RM)",
      "'then' is about time. Comparisons use 'than'.", "more than 10 years"),
    R("CONF-AFFECT-EFFECT", "L1", "must", r"\b(?:a|an|the|its|their|our|your|no)\s+affects?\b",
      "'affect' is the verb; the noun is 'effect'.", "a positive effect"),
    R("CONF-AFFECT-EFFECT", "L1", "must",
      r"\b(?:positive|negative|adverse|great|big|major|huge|lasting|visible|immediate|long-term|bad|good|harmful|cooling|calming|strong|direct|significant|noticeable)\s+affects?\b",
      "'affect' is the verb; the noun is 'effect'.", "a positive effect"),
    R("CONF-AFFECT-EFFECT", "L1", "must",
      r"\bside\s+affects\b(?=\s*(?:[.,;:!?)]|$)|\s+(?:of|include|including|such|like|may|can|are|or|and|that|could|might|from|to|when)\b)",
      "'affect' is the verb; the noun is 'effect'.", "side effects"),
    R("CONF-AFFECT-EFFECT", "L1", "must",
      r"\b(?:will|would|can|could|may|might|should|shall|must|does\s+not|doesn'?t|do\s+not|don'?t|did\s+not|didn'?t)\s+effects?\s+(?:your|our|their|its|you|us|them|it|how)\b",
      "'effect' is the noun; the verb is 'affect'.", "will affect your skin"),
    R("CONF-AFFECT-EFFECT", "L1", "flag", r"\bto\s+effect\s+(?:your|our|their|its|you|us|them|it|how)\b",
      "Check: 'to effect' means to bring about. 'To affect' means to influence.", "to affect your skin"),
    R("CONF-ADVICE-ADVISE", "L1", "must",
      r"\b(?:will|would|can|could|shall|should|may|might|to|please|pls|kindly|must|we|i|they|you|let\s+us|let\s+me)\s+advice\b",
      "'advice' is the noun; the verb is 'advise'.", "we will advise you"),
    R("CONF-ADVICE-ADVISE", "L1", "must",
      r"\b(?:our|your|my|their|his|her|its|free|more|expert|professional|good|best|the|for|of|medical|legal|financial|helpful|sound|wise|this|valuable|useful)\s+advise\b",
      "'advise' is the verb; the noun is 'advice'.", "free advice"),
    R("CONF-LOOSE-LOSE", "L1", "must",
      r"\bloose\s+(?:weight|money|customers?|clients?|sales|revenue|profits?|interest|trust|motivation|hope|control|pounds|kilos|kg|inches|belly)\b"
      r"|\bloose\s+(?:your|their|our|his|her|my)\b",
      "'loose' means not tight. The verb is 'lose'.", "lose weight / lose money", check=_loose_check),
    R("CONF-QUITE-QUIET", "L1", "must",
      r"\b(?:very|extra|super|too|so)\s+quite\b|\ba\s+quite\s+(?:place|room|street|area|neighbourhood|neighborhood|corner|spot|environment|atmosphere|night|home|office|zone|villa|resort|beach|village|town|moment|location|setting|life)\b"
      r"|\b(?:runs?|running|ran|works?|working|is|are|was|were|stays?|remains?|operates?|operating|sounds?|keeps?)\s+quite\s*(?:[.!?]|$)",
      "'quite' means fairly; 'quiet' means making little noise.", "very quiet / a quiet place"),
    R("CONF-COMPLIMENTARY", "L1", "must",
      r"\bcomplementary\s+(?:breakfast|lunch|dinner|meals?|drinks?|coffee|tea|snacks?|consultations?|trials?|lessons?|sessions?|classes|class|wi-?fi|parking|gifts?|upgrades?|quotes?|quotations?|assessments?|screening|shuttle|delivery|installation|checks?|inspections?|estimates?|evaluations?)\b",
      "'complementary' means going well together. 'Complimentary' means free.", "complimentary breakfast"),
    R("CONF-COMPLIMENTARY", "L1", "must", r"\b(?:is|are)\s+complementary\s*(?:[.!?]|$)",
      "'complementary' means going well together. 'Complimentary' means free.", "complimentary", check=_complementary_end_check),
    R("CONF-STATIONERY", "L1", "must",
      r"\bstationary\s+(?:shop|store|supplies|items|products|brand|needs|cupboard|cabinet|drawer|list|section|aisle)\b"
      r"|\b(?:office|school|printed|company|corporate|branded|luxury|custom|wedding|business)\s+stationary\b",
      "'stationary' means not moving. Paper and pens are 'stationery'.", "stationery"),
    R("CONF-PREMISE", "L1", "must",
      r"\b(?:our|your|their|my|his|her|its|business|commercial|retail|office|shop|store|factory|clinic|company)\s+premise\b(?!\s+(?:that|of|is|was)\b)",
      "A building and its grounds are 'premises'.", "our premises"),
    R("CONF-EVERYDAY", "L1", "must",
      r"\beveryday(?=\s*[.!?;]|\s+(?:through|from|at|in|with|by|until|except|between|before|after|via|on)\b)",
      "'everyday' is an adjective. The adverb is 'every day'.", "every day", check=_everyday_check),
    R("CONF-ANYTIME", "L1", "must", r"\bat\s+anytime\b", "Write 'at any time'.", "at any time"),
    R("CONF-COULD-OF", "L1", "must", r"\b(?:could|should|would|must|might)\s+of\b(?!\s+course\b)",
      "'could of' is a mishearing of 'could have'.", "could have"),
    R("CONF-SUPPOSE-TO", "L1", "must", r"\b(?:is|are|was|were|am|be)\s+suppose\s+to\b", "'supposed to' needs '-ed'.", "supposed to"),
    R("TYPO-MASSAGE", "L1", "must",
      r"\b(?:send|sent|sending|drop|dropped|dropping|leave|leaving|left)\s+(?:us|me|him|her|them)?\s*(?:a\s+)?(?:\w+\s+)?massage\b"
      r"|\b(?:whatsapp|wechat|telegram|text|sms|voice|email)\s+massages?\b"
      r"|\bmassag(?:e|es|ed|ing)\s+(?:us|me)\b"
      r"|\bmassag(?:e|es|ed|ing)\s+(?:our|the)\s+(?:sales\s+team|customer\s+service|team|staff|admin|office|hotline)\b",
      "'massage' (body treatment) used for 'message'.", "message"),
    R("TYPO-COSTUMER", "L1", "must", r"\bcostumers?\b", "'costumer' is someone who makes costumes.", "customer", check=_costumer_check),
    R("TYPO-PUBIC", "L1", "flag",
      r"\bpubic\s+(?:holidays?|transport|schools?|places?|parks?|areas?|toilets?|restrooms?|health|domain|relations|speaking|library|access|notice|sector|bank|opinion|image|safety|interest|funding|events?|spaces?)\b|\bopen\s+to\s+the\s+pubic\b",
      "'pubic' is a body term. Did you mean 'public'?", "public"),
    # ---- 2d additions
    R("L1-PRON-AGREE", "L1", "must", r"\b(?:we|you|they)\s+(?:has|is)\b|\bI\s+(?-i:has)\b",
      "Subject and verb do not agree.", "we have / they are", scope="s"),
    R("L1-PRON-AGREE", "L1", "must",
      r"\b(it|he|she)\s+(take|need|cost|include|provide|offer|help|work|require|come|go|show|give|ensure|become|allow|mean|"
      r"cover|contain|depend|use|seem|look|feel|make|have|bring|do|want|clean|check|keep|get|start|open|close|run|arrive|"
      r"call|send|save|let|leave|last|fit|suit)\b(?![-\w'’])",
      "Third-person subject needs the verb with -s.", "it takes / it needs / she has / she brings", check=_pron_agree_check),
    R("L1-LET-TO", "L1", "must",
      r"\b(?:let|lets|letting)\s+(?:you|us|them|him|her|me)\s+to\s+(?-i:([a-z][a-z'’-]*))\b"
      r"|\b(?:make|makes|made|making)\s+(?:you|us|them|him|her|me)\s+to\s+(?:feel|look|be|become|have|think|want|smile|"
      r"laugh|love|enjoy|understand|believe|know|see|stay|keep|save|pay|wait|come|go|do|get|buy|choose|sleep|relax|"
      r"worry|work)\b",
      "'let' and 'make' take the bare verb: no 'to'.", "lets you pay later / makes you feel calm", check=_let_to_check),
    R("L1-MORE-ADJ", "L1", "must",
      r"\bmore\s+(?:cheap|fast|big|small|safe|clean|quick|strong|nice|high|low|long|short|tall|young|old|hot|cold|rich|"
      r"soft|hard|fresh|bright|dark|warm|cool|white|wide|thin|thick|deep|loud|sharp|tight|large|new|clear|easy|busy|"
      r"happy|heavy|early|healthy)\b",
      "A short adjective takes '-er', not 'more'.", "cheaper than / easier / whiter", check=_more_adj_check),
    R("L1-DESPITE-OF", "L1", "must", r"\bdespite\s+of\b",
      "'despite' is never followed by 'of'.", "despite / in spite of"),
    R("L1-DESPITE-CLAUSE", "L1", "should",
      r"\bdespite\s+(?:the|our|your|my|his|her|their|its|this|that)\s+((?:[\w'’-]+\s+){1,3}?)(?:is|are|was|were|has|have|had)\b",
      "'despite' takes a noun or -ing form, not a full clause.", "although + clause, or despite + noun",
      check=_despite_clause_check),
    R("L1-VERY-VERB", "L1", "must",
      r"\bvery\s+(?:like|likes|love|loves|recommend|recommends|appreciate|appreciates|enjoy|enjoys|hope|hopes|thank|agree|agrees)\b(?!-)",
      "'very' does not go directly before a verb.", "like it very much / really like / highly recommend"),
    R("L1-IS-OPENED", "L1", "should",
      r"(?:\b(?:is|are|am)\s+|['’](?:re|s)\s+)opened\s+(?:daily|every|everyday|from|until|till|on|at|24|seven|7|throughout|all|"
      r"monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b",
      "A state is 'open', not 'opened'.", "open", check=_is_opened_check),
    R("L1-IF-WILL", "L1", "should",
      r"^(?:if|when|once|before|after|until|as\s+soon\s+as)\s+(?:you|we|they|he|she|it|I|(?:our|your|the)\s+[\w'’-]+)\s+will\s+([\w'’-]+)",
      "Use the present tense after if/when/once.", "use the present tense after if/when: If you book ...",
      scope="s", check=_if_will_check),
    R("L1-NO-NEED", "L1", "must", r"\b(?:you|we|they|I)\s+no\s+need\b",
      "'no need' needs a verb: 'do not need'.", "You do not need to prepare anything. / There is no need to prepare anything."),
    R("L1-PEOPLE-SING", "L1", "must",
      r"\b(?:many|most|some|these|those|few|several|more|other|two|three|four|five|six|seven|eight|nine|ten|\d+)\s+people\s+"
      r"(?:is|was|has|does|isn't|wasn't|doesn't|needs|wants|thinks|likes|loves|prefers|chooses|uses|knows|says)\b",
      "'people' is plural: it takes a plural verb.", "Many people are busy / most people think", check=_people_sing_check),
    R("L1-THE-PLACE", "L1", "must",
      r"\bthe\s+(?-i:(?:Ho Chi Minh City|Johor Bahru|Kuala Lumpur|Da Nang|Singapore|Malaysia|Vietnam|Indonesia|Thailand|"
      r"Japan|China|Korea|India|Australia|Sarawak|Sabah|Kuching|Miri|Sibu|Bintulu|Penang|Johor|Selangor|Melaka|Ipoh|"
      r"Hanoi|Saigon))\b",
      "No 'the' before the name of a country or city.", "in Singapore / from Kuching", check=_the_place_check),
    R("L1-NUM-SING-UNIT", "L1", "must",
      r"(?<![\d.,:/$-])\b(\d{2,}|[2-9]|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|"
      r"fifteen|sixteen|seventeen|eighteen|nineteen|twenty|many|several|few)\s+(minute|hour|day|week|month|year|time)\b(?![-'’])",
      "Plural needed after a number: the unit takes -s.", "within 24 hours / 3 years ago / two times a week",
      check=_num_sing_unit_check),
    R("L1-QUESTION-ORDER", "L1", "should",
      r"^[^A-Za-z]*(?:Q\s*[:.)]\s*)?"
      r"(?:how\s+(?:much|long|often|many\s+[a-z]+|far|soon)|what\s+time|how|what|where|when|why)\s+"
      r"(?:it|you|we|they|i|(?:the|your|our|this|that)\s+[a-z]+)\s+"
      r"(?!(?:do|does|did|is|are|was|were|am|has|have|had)(?:n't|\s+not)?\b)[a-z]+\b[^?]*\?[\"'”’)]*\s*$",
      "A question needs do/does/did or is/are before the subject. As a heading without a question mark, the statement order is fine.",
      "How much does it cost? / What time do you open?", scope="s"),
    R("L1-DO-SING", "L1", "flag",
      r"^[^A-Za-z]*Do\s+(?:your|the|this|that|our|my)\s+([a-z]+)\s+"
      r"(?:need|want|have|include|require|cost|work|leak|fit|suit|take|use|apply|come|make|help|hurt|look|feel|smell|show|"
      r"matter|mean|belong|seem|get|go|run|start|stop|break|last|offer|provide|taste|sound|cause|contain|keep|become|"
      r"allow|ensure|cover|clean|drip|damage|attract|bother)\b[^?]*\?[\"'”’)]*\s*$",
      "'Do' goes with a plural subject. A singular subject takes 'does'.", "Does your sofa need deep cleaning?",
      scope="s", check=_do_sing_check),
    R("L1-CONSIST-SING", "L1", "must",
      r"\b(?:our|the|this|each|a|your)\s+(?:[a-z]+\s+)?(?:set|package|kit|range|course|programme|program|menu|series|plan|service|treatment|system|product|list|team|company|group|clinic|firm|class)\s+consist\s+of\b",
      "Singular subject with 'consist'.", "consists of", check=_consist_check),
    R("L1-ALL-OF-OWNER", "L1", "must",
      r"\b(?:all|both)\s+of\s+the\s+(?:[a-z]+\s+)?([a-z]+)\s+(?:is|was|has|does)\b",
      "'all of the' needs a plural noun and verb.", "all of the owners were", check=_all_of_check),
    R("L1-THERE-HAVE-MANY", "L1", "must",
      r"\bthere\s+(?:have|has)\s+(?:a|an|many|some|several|no|lots|plenty|\d+|two|three|four|five|six|seven|eight|nine|ten)\b",
      "'there have' should be 'there is/are'.", "There are many ..."),
    R("L1-WORKING-DAY", "L1", "must",
      r"\b(?:[2-9]|\d{2,})\s+(?:working|business|calendar|public|full|extra|additional)\s+(?:day|week|month|year|hour|minute)\b(?!s)",
      "Plural needed after a number.", "3 working days"),
    R("L1-CAN-OR-NOT", "L1", "must", r"\bcan\s+or\s+(?:not|cannot)\b", "Manglish pattern.", "Can you ...? / whether you can"),
    R("L1-MISSING-BE", "L1", "must",
      r"^(?:our|the|this|my|your)\s+(?:[a-z-]+\s+){0,3}?(?:clinic|shop|store|office|branch|centre|center|restaurant|outlet|studio|salon|showroom|factory|workshop|school|hotel|gym|pharmacy|cafe|website)\s+open\s+(?:daily|every|on|from|until|at|24|seven|\d|monday|tuesday|wednesday|thursday|friday|saturday|sunday|weekdays|weekends|all|during|between|round|throughout)\b",
      "Missing 'is'.", "Our clinic is open daily", scope="s"),
    R("TYPO-FROM-FORM", "L1", "must",
      r"\bform\s+(?:\d{1,2}(?:[.:]\d\d)?\s*(?:am|pm)\b|\d{1,2}\s+(?:to|until)\b|" + MONTH_OR_DAY + r"\b)",
      "'form' typed for 'from'.", "from"),
    R("L1-EACH-OF-PLURAL", "L1", "must",
      r"\beach\s+of\s+(?:the|our|my|your|their|his|her|these|those)\s+(?:[a-z]+\s+){0,2}?[a-z]{3,}s\s+(?:hold|make|need|offer|provide|work|take|get|give|come|go|use|include|require|keep|run|bring|carry|receive)\b",
      "'each' takes a singular verb.", "each of our coaches holds"),
    R("L1-EACH-OF-PLURAL", "L1", "flag",
      r"\beach\s+of\s+(?:the|our|my|your|their|his|her|these|those)\s+(?:[a-z]+\s+){0,2}?[a-z]{3,}s\s+(?:have|are|were|do)\b",
      "'each' takes a singular verb in careful writing ('each of the coaches has').", "has / is / was / does"),
]


BE_LY_EXCEPT = {"friendly", "likely", "early", "daily", "weekly", "monthly", "yearly", "quarterly", "lovely",
                "costly", "only", "elderly", "lively", "lonely", "orderly", "ugly", "silly", "holy", "family",
                "supply", "apply", "reply", "fly", "july", "italy", "unlikely", "unfriendly", "deadly", "timely",
                "likely", "curly", "jolly", "bubbly", "hourly", "nightly", "fortnightly", "kindly", "cowardly",
                "motherly", "heavenly", "bodily", "measly", "overly", "rely", "multiply", "imply", "comply",
                "ally", "belly", "bully", "dally", "rally", "tally", "anomaly", "assembly", "monopoly"}

# ---- slop

AI_WORDS = [
    r"delv(?:e|es|ed|ing)", r"leverag(?:e|es|ed|ing)", r"harness(?:es|ed|ing)?", r"fostering|foster(?:s|ed)?",
    r"bolster(?:s|ed|ing)?", r"elevat(?:e|es|ed|ing)", r"unleash(?:es|ed|ing)?", r"unlock(?:s|ed|ing)?",
    r"embark(?:s|ed|ing)?", r"navigat(?:e|es|ed|ing)", r"underscor(?:e|es|ed|ing)", r"showcas(?:e|es|ed|ing)",
    r"streamlin(?:e|es|ed|ing)", r"facilitat(?:e|es|ed|ing)", r"empower(?:s|ed|ing|ment)?",
    r"robust(?:ness)?", r"pivotal", r"crucial(?:ly)?", r"vital(?:ly)?", r"paramount", r"intricate",
    r"multifaceted", r"nuanced?", r"holistic(?:ally)?", r"seamless(?:ly)?", r"comprehensive(?:ly)?",
    r"vibrant", r"bustling", r"meticulous(?:ly)?", r"groundbreaking", r"cutting-edge", r"transformative",
    r"invaluable", r"unparalleled", r"tapestry", r"landscape", r"realm", r"testament", r"synergy",
    r"interplay", r"beacon", r"cornerstone", r"paradigm", r"ethos", r"plethora", r"myriad",
    r"furthermore", r"moreover", r"additionally", r"notably", r"ultimately", r"arguably",
    r"revolutioni[sz](?:e|es|ed|ing)", r"game[- ]chang(?:er|ing)", r"state-of-the-art", r"world-class",
    r"top-notch", r"supercharg(?:e|es|ed|ing)", r"spearhead(?:s|ed|ing)?", r"unwavering", r"captivating",
    r"breathtaking", r"endeavou?rs?", r"treasure trove", r"ever-evolving", r"ever-changing", r"in the realm",
    r"boasts?", r"nestled", r"renowned", r"must-visit", r"stands? as a testament", r"plays? a (?:vital|pivotal|crucial) role",
]
AI_WORD_RE = re.compile(r"\b(?:" + "|".join(AI_WORDS) + r")\b", re.I)

THROAT = [
    r"in today'?s (?:fast-paced|digital|modern|competitive|busy)?\s*(?:world|age|era|landscape|market)",
    r"in the ever-(?:evolving|changing)", r"in the (?:world|realm) of", r"imagine a world", r"imagine this",
    r"picture this", r"have you ever wondered", r"let'?s (?:dive|delve|explore|take a closer look)",
    r"when it comes to", r"it'?s (?:worth|important to) (?:noting|note|remember)",
    r"it is (?:worth noting|important to note|important to remember)", r"needless to say",
    r"at the end of the day", r"in conclusion", r"look no further", r"nestled in the heart",
    r"in this article,? we (?:will|'ll)", r"at its core", r"in essence", r"embark on a journey",
    r"the possibilities are endless", r"only time will tell",
    r"that being said", r"here'?s the (?:thing|kicker)",
]
THROAT_RE = re.compile(r"\b(?:" + "|".join(THROAT) + r")", re.I)

CHATBOT = [
    r"as an ai(?: language model)?", r"i hope this (?:helps|email finds you well)", r"great question",
    r"\bcertainly!", r"feel free to (?:reach out|ask|contact)", r"let me know if", r"as of my last knowledge",
    r"based on the information provided", r"i'?m sorry, but", r"here'?s a (?:breakdown|possible)", r"of course!",
]
CHATBOT_RE = re.compile("|".join(CHATBOT), re.I)
# a pasted lead-in line: opener + (revised|updated|...) + (article|content|...), both present in the line
CHATBOT_LINE_RE = re.compile(r"^\W*(?:sure[!,]|of course!|absolutely!|here is|here's|here are|below is)", re.I)
CHATBOT_ADJ_RE = re.compile(r"\b(?:revised|updated|rewritten|improved|optimi[sz]ed|seo-optimi[sz]ed|polished|final|"
                            r"requested(?:\s+version)?)\b", re.I)
CHATBOT_NOUN_RE = re.compile(r"\b(?:article|content|copy|page|draft|blog|text|post|requested\s+version)\b", re.I)
WHETHER_RE = re.compile(r"\bwhether you(?:'re| are) an? [^.]{1,60}? or an? ", re.I)
PLAY_ROLE_RE = re.compile(r"\bplay(?:s|ed|ing)?\s+an?\s+(?:important|vital|crucial|key|significant|major|essential|big)\s+role\b", re.I)
HONESTLY_RE = re.compile(r"(?:^|(?<=[.!?]\s))(?:honestly|to be honest|frankly|truth be told),", re.I)

NEG_PIVOT = r"(?:it'?s|it\s+is|this\s+is|that'?s|that\s+is|they'?re|they\s+are|we'?re|you'?re)"
ANTITHESIS = [
    ("not-just-but", r"\bnot\s+just\b[^.!?]{0,120}?\bbut\b"),
    ("not-only-but", r"\bnot\s+only\b[^.!?]{1,140}?\bbut\s+(?:also|even)\b"),
    ("not-just-its", r"\bnot\s+(?:just|only)\s+(?:about\s+)?[^.!?]{1,80}?,\s*(?:it'?s|it\s+is|this\s+is|they'?re)\b"),
    ("its-not-its", r"\b(?:it'?s|it\s+is|this\s+is|that'?s|that\s+is|there'?s)\s+not\b[^.!?]{0,110}?[.,;:]\s*(?:it'?s|it\s+is|this\s+is|that'?s|that\s+is|but|instead|rather)\b"),
    ("isnt-its", r"\b(?:isn'?t|is\s+not|aren'?t|are\s+not|wasn'?t|doesn'?t|does\s+not|don'?t)\b[^.!?]{0,110}?[.,;:]\s*" + NEG_PIVOT + r"\b"),
    ("isnt-just", r"\b(?:isn'?t|is\s+not|aren'?t|are\s+not|wasn'?t)\s+(?:just|only|merely|simply)\b"),
    ("more-than-just", r"\bmore\s+than\s+just\b"),
    ("doesnt-just", r"\b(?:doesn'?t|does\s+not|don'?t|do\s+not|didn'?t)\s+just\b"),
    ("not-about", r"\b(?:isn'?t|is\s+not|aren'?t)\s+about\b[^.!?]{0,80}?[.,;]\s*(?:it'?s|it\s+is|this\s+is)\s+about\b"),
    ("less-more", r"\bless\s+about\b[^.!?]{0,60}\bmore\s+about\b|\bnot\s+so\s+much\b[^.!?]{0,60}\bas\b"),
    ("no-no-just", r"\bno\s+\w+,\s+no\s+\w+,?\s+just\b"),
    ("not-because", r"\bnot\s+because\b[^.!?]{0,80}?,?\s*but\s+because\b"),
]
EMOJI_RE = re.compile("[\U0001F300-\U0001FAFF\U00002600-\U00002712\U00002715-\U000027BF\U00002B50\U00002B55\U0001F000-\U0001F2FF️]")

# ---- style

DAY_RE = MONTH_OR_DAY
GOV_PHRASES = [
    # house preferences: flag at most
    ("STYLE-IN-ORDER-TO", "flag", r"\bin order to\b", "Wordy (house preference).", "to"),
    ("STYLE-UTILISE", "flag", r"\butili[sz](?:e|es|ed|ing|ation)\b", "Inflated verb (house preference).", "use"),
    ("STYLE-EG-IE", "flag", r"(?<![\w.])(?:e\.g\.?|i\.e\.?|eg|ie)(?![\w])", "Latin abbreviation (house preference).", "for example / that is (or rewrite)"),
    ("STYLE-ETC", "should", r"\b(?:for example|such as|including)\b[^.!?]{0,100}\betc\b", "'etc' after 'for example' repeats the idea.", "drop 'etc'"),
    ("STYLE-DOUBLE-SPACE", "should", r"(?<=\S)  +(?=\S)", "Double space.", "single space"),
    ("STYLE-SPACE-BEFORE-COLON", "should", r"(?<=\w)\s+:(?=\s|$)(?<!\d\s:)", "Space before a colon.", "remove the space"),
]
# real errors with punctuation: must
PUNCT_RULES = [
    ("PUNCT-DOUBLE", "must", r"!{2,}|\?{2,}|,{2,}|(?<![.\d])\.\.(?![.\d])", "Doubled punctuation mark.", "use one"),
    ("PUNCT-DOUBLE", "flag", r"[?!]{2,}(?<![?]{2})(?<![!]{2})", "'?!' combination.", "use one mark"),
    ("PUNCT-SPACE-BEFORE", "must", r"(?<=[A-Za-z])\s+[,;?!](?=\s|$)|(?<=[A-Za-z])\s+\.(?=\s|$)", "Space before punctuation.", "remove the space"),
    ("PUNCT-NO-SPACE-AFTER", "must",
     r"(?<=[A-Za-z]),(?=[A-Za-z])|(?<=[a-z]{2})\.(?=[A-Z][a-z])|\b(?:Dr|Mr|Mrs|Ms|Prof)\.(?=[A-Z][a-z])|(?<=[a-z])[?!](?=[A-Z][a-z])",
     "Missing space after punctuation.", "add a space"),
]

# ---- spelling: (UK stem, US stem, suffixes) and explicit pairs

ISE_STEMS = ("optimis organis recognis realis specialis customis personalis prioritis summaris categoris minimis "
             "maximis emphasis standardis finalis authoris apologis criticis modernis sanitis digitalis monetis "
             "localis visualis memoris stabilis characteris harmonis capitalis normalis penalis utilis").split()
ISE_SUFFIX = ["e", "es", "ed", "ing", "ation", "ations", "er", "ers"]
OUR_STEMS = ("colour favour behaviour neighbour honour labour flavour humour rumour harbour vapour odour "
             "savour armour tumour").split()
OUR_SUFFIX = ["", "s", "ed", "ing", "ful", "less", "ite", "ites"]
EXPLICIT = [
    ("analyse", "analyze"), ("analyses", "analyzes"), ("analysed", "analyzed"), ("analysing", "analyzing"),
    ("centre", "center"), ("centres", "centers"), ("centred", "centered"), ("centring", "centering"),
    ("litre", "liter"), ("litres", "liters"), ("theatre", "theater"), ("theatres", "theaters"),
    ("fibre", "fiber"), ("fibres", "fibers"), ("calibre", "caliber"),
    ("defence", "defense"), ("offence", "offense"), ("pretence", "pretense"),
    ("travelled", "traveled"), ("travelling", "traveling"), ("traveller", "traveler"), ("travellers", "travelers"),
    ("cancelled", "canceled"), ("cancelling", "canceling"), ("cancellation", "cancelation"),
    ("labelled", "labeled"), ("labelling", "labeling"), ("modelled", "modeled"), ("modelling", "modeling"),
    ("counsellor", "counselor"), ("counselling", "counseling"), ("fuelled", "fueled"), ("fuelling", "fueling"),
    ("levelled", "leveled"), ("signalled", "signaled"), ("marvellous", "marvelous"),
    ("jewellery", "jewelry"), ("enrol", "enroll"), ("enrols", "enrolls"), ("enrolment", "enrollment"),
    ("enrolments", "enrollments"), ("fulfil", "fulfill"), ("fulfils", "fulfills"), ("fulfilment", "fulfillment"),
    ("instalment", "installment"), ("instalments", "installments"), ("skilful", "skillful"), ("wilful", "willful"),
    ("paediatric", "pediatric"), ("paediatrician", "pediatrician"), ("anaesthetic", "anesthetic"),
    ("anaesthesia", "anesthesia"), ("oestrogen", "estrogen"), ("orthopaedic", "orthopedic"),
    ("gynaecology", "gynecology"), ("haemoglobin", "hemoglobin"), ("diarrhoea", "diarrhea"),
    ("leukaemia", "leukemia"), ("anaemia", "anemia"), ("anaemic", "anemic"), ("manoeuvre", "maneuver"),
    ("encyclopaedia", "encyclopedia"), ("programme", "program"), ("programmes", "programs"),
    ("grey", "gray"), ("tyre", "tire"), ("tyres", "tires"), ("kerb", "curb"), ("aluminium", "aluminum"),
    ("mould", "mold"), ("plough", "plow"), ("sceptic", "skeptic"), ("sceptical", "skeptical"),
    ("ageing", "aging"), ("acknowledgement", "acknowledgment"), ("catalogue", "catalog"),
    ("catalogues", "catalogs"), ("dialogue", "dialog"), ("analogue", "analog"), ("storey", "story building"),
    ("sulphur", "sulfur"), ("draught", "draft"), ("artefact", "artifact"), ("artefacts", "artifacts"),
    ("cosy", "cozy"), ("doughnut", "donut"), ("aeroplane", "airplane"), ("pyjamas", "pajamas"),
    ("speciality", "specialty"), ("maths", "math"), ("mum", "mom"), ("whilst", "while"),
    ("judgement", "judgment"), ("paralyse", "paralyze"), ("cheque", "check (payment)"),
]
# explicit pairs where the UK form is fully accepted in both writing norms are marked by suffix "~"
# (skipped for en-US flagging of UK form because the US form is also accepted in UK usage): none here.
SPELL_UK_ONLY_SKIP = {"whilst", "maths", "mum", "judgement", "storey", "cheque"}  # only flagged for en-US, not mixing
SPELL_US_SKIP_IN_UK = {"program", "story building", "check (payment)", "while", "math", "mom", "judgment", "draft"}


def build_spelling():
    uk_to_us = {}
    for stem_uk, stem_us in [(s, s[:-1] + "z") for s in ISE_STEMS]:
        for suf in ISE_SUFFIX:
            uk_to_us[stem_uk + suf] = stem_us + suf
    for s in OUR_STEMS:
        us = s.replace("our", "or")
        for suf in OUR_SUFFIX:
            uk_to_us[s + suf] = us + suf
    for uk, us in EXPLICIT:
        uk_to_us[uk] = us
    uk_to_us.pop("analyses", None)  # same word in both variants as a noun plural
    uk_to_us.pop("analyzes", None)
    for k in ("emphasis",):
        uk_to_us.pop(k, None)
    return uk_to_us


UK_TO_US = build_spelling()
US_TO_UK = {}
for _uk, _us in UK_TO_US.items():
    if " " in _us or "(" in _us:
        continue
    US_TO_UK[_us] = _uk
US_TO_UK.pop("while", None)
US_TO_UK.pop("math", None)
US_TO_UK.pop("mom", None)
US_TO_UK.pop("draft", None)
US_TO_UK.pop("check", None)
US_TO_UK.pop("program", None)   # computer program is correct in UK English
US_TO_UK.pop("programs", None)
US_TO_UK.pop("judgment", None)  # accepted in UK law writing
US_TO_UK.pop("story", None)
SPELL_UK_RE = re.compile(r"\b(" + "|".join(sorted(map(re.escape, UK_TO_US), key=len, reverse=True)) + r")\b", re.I)
SPELL_US_RE = re.compile(r"\b(" + "|".join(sorted(map(re.escape, US_TO_UK), key=len, reverse=True)) + r")\b", re.I)
LICENCE_NOUN_RE = re.compile(r"\b(?:a|the|your|our|their|valid|driving|business|software|operating|trade|professional|this|that|no)\s+(license|licenses)\b", re.I)
LICENCE_US_RE = re.compile(r"\b(licence|licences)\b", re.I)
PRACTISE_RE = re.compile(r"\b(practise|practised|practising)\b", re.I)

# ---- a / an

ACRO_AS_WORD = {"HEPA", "NASA", "NATO", "UNESCO", "SERP", "SERPS", "SWOT", "PIN", "SIM", "LAN", "WAN", "RAM", "ROM",
                "SAAS", "LASER", "RADAR", "SCUBA", "NIMBY", "FIFA", "LEGO", "ISO", "SEA"}
ACRO_EITHER = {"FAQ", "FAQS", "URL", "URLS", "SQL", "NASDAQ"}
HISTORIC_OK = {"historic", "historical", "historically", "hotel"}


def vowel_sound(word):
    """Return True (vowel sound), False (consonant sound) or None (unsure)."""
    w = word.strip("'’-")
    if not w:
        return None
    lw = w.lower()
    if re.match(r"\d", w):
        m = re.match(r"\d+", w)
        num = m.group()
        if num[0] == "8" or num in ("11", "18"):
            return True
        if len(num) == 4 and num[:2] in ("11", "18"):
            return None
        return False
    m = re.match(r"([A-Z]{2,})(?:\d|s\b|$|-)", w)
    if m and (w.isupper() or re.match(r"[A-Z]{2,}(?:\d|-)", w)):
        a = m.group(1)
        if a in ACRO_AS_WORD:
            return False
        if a in ACRO_EITHER:
            return None
        return a[0] in "AEFHILMNORSX"
    if len(w) == 1 and w.isupper():
        return w in "AEFHILMNORSX"
    if lw in HISTORIC_OK:
        return None
    if re.match(r"(hour|honest|honou?r|heir)", lw):
        return True
    if re.match(r"uni(?!m|n|d)|use|usu|util|uti|ute|euro|eul|eun|ewe|one(?!r)|once|ubiq|uran|ufo|uku|unan", lw):
        return False
    return lw[0] in "aeiou"


A_AN_RE = re.compile(r"(?<![\w'’-])(a|an)\s+([A-Za-z0-9][A-Za-z0-9'’-]*)", re.I)
A_AN_SKIP_NEXT = {"and", "or", "to", "of", "in", "on", "at", "the", "a", "an", "for", "with", "by", "as", "is"}

# ---- sentence cues

THERE_HAVE_RE = re.compile(
    r"^(?:In|At|Within|Inside|On|Near|Around)\s+([^,.;:!?]{1,60}?)\s+(?:have|has)\s+(?:a|an|\d+|many|several|some|two|three|four|five|six|seven|eight|nine|ten|one|more|no)\b",
    re.I)
SUBJECT_END = {"we", "i", "you", "they", "he", "she", "it", "who", "which", "that", "also", "all", "both", "not", "always", "now"}

PAST_MARK_RE = re.compile(
    r"\byesterday\b|\blast\s+(?:week|month|year|night|time|" + DAY_RE + r")\b|\bago\b|\bin\s+((?:19|20)\d\d)\b|\bearlier this (?:week|month|year)\b",
    re.I)
BASE_VERBS = ("install fix repair service replace clean test check complete finish start call visit buy send order book "
              "change meet make do come go see take get give pay offer provide use ask help inspect arrive work perform "
              "deliver open close move join receive build launch win become begin bring find have say tell treat remove "
              "examine whiten scale").split()
SUBJECTS = (r"(?:we|i|they|he|she|you|it|team|technicians?|dentists?|doctors?|engineers?|customers?|patients?|"
            r"clients?|company|clinic|staff|plumbers?|electricians?|owners?)")
PAST_VERB_RE = re.compile(r"\b" + SUBJECTS + r"\s+(?:(?:also|just|only|always|then|quickly|already)\s+)?(" + "|".join(BASE_VERBS) + r")\b", re.I)
FUTURE_RE = re.compile(r"\b(?:will|would|going to|plan(?:s|ning)? to|shall|can|could|may|might|should|must|let(?:'s| us))\b", re.I)

THIRD_SING = ("check install fix repair clean offer provide use ensure make take give help inspect test replace recommend "
              "handle include need want arrive work perform deliver come go do have are were visit call explain examine "
              "remove treat apply feel know tell show").split()
# verbs that are also nouns ('clinic visit', 'customer service check'): only flagged when an object follows
THIRD_SING_AMBIG = ("check fix repair clean offer use help test handle need want work visit call show treat apply "
                    "feel").split()
THIRD_SING_RE = re.compile(
    r"\b(?:the|our|this|each|every|a|one|your|my)\s+(?:[a-z]+\s+)?(?:technician|dentist|doctor|engineer|clinic|customer|patient|"
    r"specialist|expert|client|surgeon|plumber|electrician|hygienist|owner|manager|writer)\s+(?:(?:"
    + "|".join(v for v in THIRD_SING if v not in THIRD_SING_AMBIG) + r")\b|(?:" + "|".join(THIRD_SING_AMBIG)
    + r")\b(?=\s+(?:the|a|an|your|our|their|my|his|her|its|this|that|these|those|all|each|every|any|some|many|most)\b))", re.I)
COLLECTIVE_RE = re.compile(r"\b(?:the|our|this|each|every|my|your)\s+(?:team|company|staff|group|management)\s+(" + "|".join(THIRD_SING[:30]) + r"|do)\b", re.I)
def _third_form(v):
    return {"are": "is", "were": "was", "have": "has", "do": "does", "go": "goes"}.get(
        v, v + ("es" if v.endswith(("s", "x", "ch", "sh")) else "s"))


COLLECTIVE_SING_RE = re.compile(
    r"\b(?:the|our|this|each|every|my|your)\s+(team|company|staff|group|management)\s+(?:"
    + "|".join(sorted(set(_third_form(v) for v in THIRD_SING[:30]))) + r")\b", re.I)
PLURAL_SUBJ_RE = re.compile(
    r"\b(?:our|the|these|those|all|many|both|their|your)\s+(?:[a-z]+\s+)?([a-z]{4,}s)\s+(includes|provides|offers|is|has|was|does|comes|ensures|makes|helps|uses|costs|takes|requires|depends|needs|works|looks|gives|means|covers|contains)\b",
    re.I)
PLURAL_NOT = {"canvas", "atlas", "bias", "chaos", "christmas", "asbestos", "cosmos", "pancreas", "news", "series", "species", "means", "always", "perhaps", "plus", "this", "status", "focus", "bonus", "its",
              "analysis", "diabetes", "physics", "mathematics", "athletics", "electronics", "economics", "wireless",
              "business", "process", "address", "class", "glass", "success", "access", "stress", "progress", "lens",
              "gas", "bus", "yes", "thus", "famous", "serious", "various", "previous", "previous", "numerous",
              "obvious", "nervous", "anxious", "delicious", "precious", "curious", "ladies"}

STOP_NOUN = set("""the our your my their its his her this that these those a an of in on at to for with and or but from by as are
is was were be been have has had can will would could should may might must do does did not no also more most other others such new
same each every any some only just over around about across day days year years week weeks night time once way over per than then
when where who which what how why if so too very all both few many several various numerous multiple one two three four five six seven
eight nine ten it we you they he she i us them him there here up out off down into onto upon within without between among under after
before during since until while because although though however moreover furthermore therefore thus hence still yet already again
always never often sometimes usually really quite rather pretty good great best better big small large long short high low early late
local major minor common popular free special additional further key main regular professional certified experienced modern quality
different various similar certain particular specific important necessary possible available suitable reliable affordable cheap fast
natural total whole real full ready sure open closed hot cold cool fresh clean dirty safe easy hard simple clear""".split())
ADJ_SKIP = set("""new other different good great best more local major small large big common popular free special additional
further key main regular professional certified experienced modern high quality similar certain particular specific
important necessary possible available suitable reliable affordable cheap fast natural simple clear safe easy popular
common useful helpful useful excellent top leading trained qualified licensed skilled friendly happy satisfied loyal
existing current recent previous past future old young busy typical own extra single separate individual specialised
specialized separate tiny huge""".split())
COMMON_NOUNS = set("""service customer owner product option client patient treatment technician tooth person child man woman
benefit reason tip way step type issue problem solution room unit home house brand model system filter part cost price
method dentist branch clinic package engineer expert specialist location outlet store review question hotel shop
appointment procedure feature advantage tool item item area city company business worker staff-member plumber
electrician hygienist surgeon supplier provider vehicle van car machine device colour color""".split())
INSTANT_SINGULAR_IRREG = {"person": "people", "child": "children", "man": "men", "woman": "women", "tooth": "teeth", "foot": "feet"}
NOT_PLURAL_END_OK = set("people children men women teeth feet staff data media police mice sheep fish deer criteria phenomena".split())
FOLLOW_OK = set("of for in at to on and or with that which who are is was were from by you we our your can will have has offered available near across around as".split())
QUANT_RE = re.compile(
    r"\b(many|several|various|numerous|multiple|few|both|all|two|three|four|five|six|seven|eight|nine|ten)\s+"
    r"((?:[A-Za-z]+\s+){0,2}?)([A-Za-z]+)\b(?=(\s+[A-Za-z]+|\s*[,.;:!?)]|\s*$))", re.I)
DIGIT_QUANT_RE = re.compile(r"\b(?:[2-9]|\d{2,})\s+([A-Za-z]+)\b(?=(\s+[A-Za-z]+|\s*[,.;:!?)]|\s*$))")
DIGIT_NOUNS = set("dentist technician branch clinic customer patient service product option package treatment engineer expert "
                  "specialist location outlet store brand reason tip benefit home owner vehicle van".split())


def check_quant(coll, block, s_off, sentence):
    for m in QUANT_RE.finditer(sentence):
        q = m.group(1).lower()
        mid = m.group(2).split()
        noun_word = m.group(3)
        words = mid + [noun_word]
        # skip adjectives between the quantifier and the noun
        idx = 0
        while idx < len(words) - 1 and words[idx].lower() in ADJ_SKIP:
            idx += 1
        if idx != len(words) - 1:
            if words[idx].lower() not in STOP_NOUN and words[idx].lower() not in ADJ_SKIP:
                noun = words[idx]
                nxt_tok = words[idx + 1].lower()
            else:
                continue
        else:
            noun = words[-1]
            nxt_tok = None
        ln = noun.lower()
        if ln in STOP_NOUN or ln in NOT_PLURAL_END_OK:
            continue
        if ln.endswith("s") and not ln.endswith("ss"):
            continue
        if q in ("all", "both") and ln.endswith("ss"):
            continue
        if q in ("all", "both") and re.search(r"\b(?:are|is|were|was|be|been|we|they|you|it|these|those|them|us|who|which|that)\s*$",
                                              sentence[:m.start()], re.I):
            continue
        if re.search(r"(?:ed|ing|ly|al|ous|ive|ful|ic|able|ible|ary|less)$", ln):
            continue
        if nxt_tok is None:
            tail = sentence[m.end(3):]
            tm = re.match(r"\s+([A-Za-z]+)", tail)
            if tm and tm.group(1).lower() not in FOLLOW_OK:
                continue
        elif nxt_tok not in FOLLOW_OK:
            continue
        sev = "must" if ln in COMMON_NOUNS or ln in INSTANT_SINGULAR_IRREG else "flag"
        if q in ("all", "both") and ln not in PERSON_NOUNS and ln not in INSTANT_SINGULAR_IRREG:
            continue  # 'all treatment', 'all service' are mass uses
        plural = INSTANT_SINGULAR_IRREG.get(ln, ln + "s")
        start = s_off + m.start()
        end = s_off + m.end(3) if nxt_tok is None else s_off + m.start() + len(m.group(0))
        coll.add(block, start, end, "L1", "L1-QUANT", sev,
                 "Singular noun after a quantifier ('%s %s'): plural -s missing?" % (m.group(1), noun),
                 "use the plural: %s" % plural)
    for m in DIGIT_QUANT_RE.finditer(sentence):
        ln = m.group(1).lower()
        if ln in DIGIT_NOUNS:
            tail = sentence[m.end(1):]
            tm = re.match(r"\s+([A-Za-z]+)", tail)
            if tm and tm.group(1).lower() not in FOLLOW_OK:
                continue
            coll.add(block, s_off + m.start(), s_off + m.end(1), "L1", "L1-QUANT", "must",
                     "Singular noun after a number above one: plural -s missing?", "use the plural: %ss" % ln)


# ---------------------------------------------------------------- runners

def _run_check(rule, m, text, ctx):
    """Return the severity to use, or None to drop the hit."""
    if not rule["check"]:
        return rule["sev"]
    res = rule["check"](m, text, ctx)
    if res is True:
        return rule["sev"]
    if res in ("must", "should", "flag"):
        return res
    return None


def apply_rules(coll, block, rules, sentences, ctx, text=None):
    """text is the (apostrophe-normalised) text to scan; offsets match block.text."""
    text = block.text if text is None else text
    for rule in rules:
        if rule["scope"] == "s":
            for s, e in sentences:
                for m in rule["re"].finditer(text[s:e]):
                    sev = _run_check(rule, m, text[s:e], ctx)
                    if sev is None:
                        continue
                    coll.add(block, s + m.start(), s + m.end(), rule["group"], rule["id"], sev, rule["msg"], rule["sug"])
        else:
            for m in rule["re"].finditer(text):
                sev = _run_check(rule, m, text, ctx)
                if sev is None:
                    continue
                coll.add(block, m.start(), m.end(), rule["group"], rule["id"], sev, rule["msg"], rule["sug"])


class Ctx:
    def __init__(self, variant="en-GB", heading_case="keep", numbers="keep", banned=(), brand=()):
        self.variant = variant
        self.heading_case = heading_case
        self.numbers = numbers
        self.banned = list(banned or [])
        self.brand = list(brand or [])


DAY_MONTH_LOWER = ("monday|tuesday|wednesday|thursday|friday|saturday|sunday|january|february|april|june|july|"
                   "september|october|november|december")
BRAND_FIX = [
    ("WhatsApp", r"Whatsapp|whatsapp|[Ww]hats\s+[Aa]pp", "must"),
    ("YouTube", r"Youtube|youtube", "must"),
    ("TikTok", r"Tiktok|tiktok|[Tt]ik\s+[Tt]ok", "must"),
    ("LinkedIn", r"Linkedin|linkedin", "must"),
    ("iPhone", r"Iphone|iphone|IPhone", "must"),
    ("PayPal", r"Paypal|paypal", "must"),
    ("WeChat", r"Wechat|wechat", "must"),
    ("JavaScript", r"Javascript|javascript", "must"),
    ("WordPress", r"Wordpress|wordpress", "must"),
    ("GitHub", r"Github|github", "must"),
    ("eBay", r"Ebay|ebay", "must"),
    ("Facebook", r"facebook", "must"),
    ("Instagram", r"instagram", "must"),
    ("Wi-Fi", r"Wifi|wifi|WiFi|Wi-fi|wi-fi", "should"),
    ("Google", r"google", "flag"),
]
BRAND_GUARD_B = r"(?<![@/#\w.-])"
BRAND_GUARD_A = r"(?![\w/-]|\.[a-z])"
CAP_FMT_RULES = [
    R("CAP-DAY-MONTH", "Style", "must", r"(?-i:\b(?:" + DAY_MONTH_LOWER + r")\b)(?![.\-@/]\w)",
      "Day and month names take a capital letter.", "Monday / January"),
    R("CAP-I", "Style", "must", r"(?<![\w.()'’/\-])(?-i:i)(?=\s|$|['’](?:m|ve|ll|d)\b)",
      "The pronoun 'I' is always a capital letter.", "I", check=_i_check),
] + [
    R("CAP-BRAND", "Style", sev, BRAND_GUARD_B + r"(?:" + alts + r")" + BRAND_GUARD_A,
      "Brand written wrongly. Write it '%s'." % good, good, flags=0)
    for good, alts, sev in BRAND_FIX
] + [
    R("FMT-THOUSAND-DOT", "Style", "flag", r"(?<![\w.,])([1-9]\d{0,2}(?:\.\d{3})+)(?!\d|\.\d|,\d)",
      "A full stop used as a thousands separator? English uses a comma (2,500).", "2,500", check=_thousand_dot_check),
    R("FMT-DECIMAL-COMMA", "Style", "must",
      r"(?<![\d,.])\d{1,2},\d{1,2}(?![\d,])(?=\s*%|\s*(?:stars?|km|kg|mm|cm|ml|litres?|liters?|million|billion|percent|out\s+of|hours?|hrs|years?|sq)\b)"
      r"|\b(?:RM|S?\$|US\$)\s?\d{1,3},\d{1,2}(?![\d,])"
      r"|\b(?:rated|rating|score|scored)\s+\d,\d\b",
      "A comma used as a decimal point. English uses a full stop (4.8).", "4.8 stars / 2.5 km / 1.5 million"),
    R("FMT-TIME-H", "Style", "must", r"\b(?:[01]?\d|2[0-3])h[0-5]\d\b",
      "Time written in French style (8h30).", "8.30 am / 5 pm", check=_time_h_check),
    R("FMT-TIME-H", "Style", "flag",
      r"\b(?:from|at|until|till|by|between)\s+(?:[1-9]|1\d|2[0-3])h\b(?!\d)|\b(?:[1-9]|1\d)h\s+(?:to|-|until)\s+(?:[1-9]|1\d|2[0-3])h\b",
      "If this is a time, write 8 am to 5 pm.", "8 am to 5 pm"),
    R("FMT-CURRENCY-AFTER", "Style", "must", r"(?<![\w$.,])\d[\d,]*(?:\.\d+)?\s?\$(?!\w)",
      "Currency symbol after the number.", "$100"),
    R("FMT-CURRENCY-AFTER", "Style", "flag", r"(?<![\w.,$])\d[\d,]*(?:\.\d+)?\s?(?:RM|MYR|SGD|USD)\b",
      "Currency code after the number: the symbol or code normally goes first.", "RM500"),
]

TYPO_PHRASES = [
    (r"\bfree\s+trail\b", "free trial"), (r"\bbare\s+with\s+(?:us|me|our)\b", "bear with us"),
    (r"\bsneak\s+peaks?\b", "sneak peek"), (r"\bfor\s+sell\b", "for sale"),
    (r"\bpeace\s+of\s+advice\b", "piece of advice"), (r"\bpiece\s+of\s+mind\b", "peace of mind"),
    (r"\bbreak\s+(?:pads?|discs?|fluid|calipers?|shoes|rotors?)\b", "brake"),
    (r"\bweb\s+sight\b", "web site / website"), (r"\bin\s+tact\b(?!\s+and)", "intact"),
    (r"\balot\b", "a lot"), (r"\batleast\b", "at least"), (r"\baswell\b", "as well"),
    (r"\bincase\s+of\b", "in case of"), (r"\binfact\b", "in fact"), (r"\binorder\s+to\b", "in order to / to"),
    (r"\bupto\b", "up to"), (r"\beventhough\b", "even though"), (r"\beverytime\b", "every time"),
    (r"\beachother\b", "each other"), (r"\bthankyou\b", "thank you"), (r"\bnoone\b", "no one"),
    (r"\babit\b", "a bit"), (r"\bofcourse\b", "of course"),
    (r"\b(?:dont|doesnt|cant|isnt|didnt|wont|thats|youre|wouldnt|couldnt|shouldnt|wasnt|werent|havent|hasnt|hadnt|arent)\b",
     "add the apostrophe (don't, can't, that's, you're)"),
]
TYPO_RES = [(re.compile(p, re.I), s) for p, s in TYPO_PHRASES]

SPELL_COMMON_TEXT = """
accomodation:accommodation accomodate:accommodate acomodate:accommodate recieve:receive recieved:received seperate:separate
seperately:separately definately:definitely definate:definite definitly:definitely occured:occurred occuring:occurring
occurence:occurrence occurrance:occurrence untill:until wich:which becuase:because goverment:government
enviroment:environment enviornment:environment neccessary:necessary necessary:necessary necesary:necessary nessecary:necessary
neccesary:necessary begining:beginning beggining:beginning beleive:believe belive:believe buisness:business
bussiness:business calender:calendar collegue:colleague comittee:committee commited:committed convinient:convenient
embarass:embarrass excelent:excellent exellent:excellent existance:existence experiance:experience expierence:experience
familar:familiar finaly:finally foriegn:foreign freind:friend garantee:guarantee gaurantee:guarantee garentee:guarantee
hygene:hygiene hygine:hygiene immediatly:immediately immediatley:immediately independant:independent knowlege:knowledge
knowlegde:knowledge maintainance:maintenance maintenence:maintenance maintanance:maintenance managment:management
noticable:noticeable occassion:occasion ocassion:occasion oppurtunity:opportunity payed:paid prefered:preferred
priviledge:privilege proffesional:professional profesional:professional publically:publicly questionaire:questionnaire
reccomend:recommend recomend:recommend recomended:recommended refered:referred relevent:relevant relavant:relevant
resturant:restaurant restaurent:restaurant succesful:successful successfull:successful sucessful:successful
suprise:surprise suprised:surprised tommorow:tomorrow tommorrow:tomorrow tomorow:tomorrow truely:truly
unfortunatly:unfortunately usefull:useful wierd:weird writting:writing adress:address adresses:addresses
appartment:apartment licenced:licensed licencing:licensing basicly:basically benifit:benefit catagory:category cheif:chief competative:competitive
completly:completely concious:conscious critisize:criticise curiousity:curiosity dissapoint:disappoint
dissapointed:disappointed dissappointed:disappointed disapointed:disappointed effecient:efficient efficent:efficient
equiptment:equipment equiptments:equipment facinating:fascinating gratefull:grateful happend:happened harrass:harass
heigth:height hieght:height intresting:interesting lenght:length lisence:licence mantain:maintain millenium:millennium
minumum:minimum neigbour:neighbour oftenly:often paralell:parallel permanant:permanent persue:pursue posession:possession
potatos:potatoes prefering:preferring profesion:profession realy:really recomendation:recommendation religous:religious
remeber:remember repitition:repetition responsability:responsibility rythm:rhythm saftey:safety sence:sense
similiar:similar sincerly:sincerely speach:speech strenght:strength succes:success sucess:success suceed:succeed
temperture:temperature temprature:temperature tendancy:tendency therefor:therefore thier:their threshhold:threshold
togather:together tounge:tongue transfered:transferred tryed:tried usualy:usually vaccum:vacuum visable:visible
wether:whether wellcome:welcome whereever:wherever withing:within woud:would yeild:yield
acheive:achieve accross:across agressive:aggressive apparant:apparent arguement:argument beautifull:beautiful
brillant:brilliant comming:coming comparision:comparison desparate:desperate diffrent:different dissapear:disappear
enterance:entrance especialy:especially excercise:exercise exagerate:exaggerate explaination:explanation fourty:forty
futher:further guidence:guidance inteligent:intelligent interupt:interrupt libary:library medecine:medicine
offical:official orignal:original overal:overall peice:piece percieve:perceive perfomance:performance
personel:personnel plesant:pleasant pronounciation:pronunciation propably:probably reciept:receipt refrence:reference
resistence:resistance scedule:schedule supercede:supersede tatoo:tattoo unecessary:unnecessary unneccessary:unnecessary
vegatable:vegetable vehical:vehicle wensday:wednesday wednsday:wednesday ammount:amount annouce:announce anual:annual
aquire:acquire attendence:attendance availible:available avaliable:available awsome:awesome boundry:boundary
cieling:ceiling comfortible:comfortable compatable:compatible congradulations:congratulations consistant:consistent
desciption:description discription:description familly:family feburary:february febuary:february gaurd:guard
importent:important incidently:incidentally insurence:insurance intrest:interest irresistable:irresistible
kindergarden:kindergarten knowledgable:knowledgeable liesure:leisure maintenace:maintenance miscellanous:miscellaneous
nuisence:nuisance persistant:persistent posible:possible possibilty:possibility practicle:practical
prefference:preference presense:presence quanity:quantity rediculous:ridiculous sandwhich:sandwich sentance:sentence
stomache:stomach sufficent:sufficient tecnology:technology temperture:temperature definetly:definitely
"""
SPELL_COMMON = {}
for _pair in SPELL_COMMON_TEXT.split():
    _w, _r = _pair.split(":")
    if _w != _r:
        SPELL_COMMON[_w] = _r
SPELL_COMMON_RE = re.compile(r"\b(" + "|".join(sorted(map(re.escape, SPELL_COMMON), key=len, reverse=True)) + r")\b", re.I)
SENT_ABBR = (ABBR | {"etc", "jln", "lor", "dr", "mr", "mrs", "ms", "bhd", "sdn", "pte", "ltd"}) - {"am", "pm"}
NUM_WORD_UNIT_RE = re.compile(
    r"\b(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|fifteen|twenty|thirty|forty|fifty|sixty|"
    r"seventy|eighty|ninety|hundred)\s+(?:per\s?cent|percent|ringgit|dollars?|cents|sen|kilomet(?:re|er)s?|kilograms?|"
    r"met(?:re|er)s?|centimet(?:re|er)s?|millimet(?:re|er)s?|lit(?:re|er)s?|degrees|years\s+old)\b", re.I)
NUM_WORD_RE = re.compile(r"\b(?:two|three|four|five|six|seven|eight|nine|ten)\b", re.I)
NUM_DIGIT_RE = re.compile(r"(?<![\w.,$#/:-])[1-9](?![\w.,%:/-])")
NUM_DIGIT_UNIT_AFTER = re.compile(
    r"\s*(?:%|per\s?cent|am|pm|a\.m|p\.m|km|kg|mm|cm|m\b|ml|l\b|sq|rm|ringgit|dollars?|cents|years?|months?|weeks?|days?|"
    r"hours?|minutes?|seconds?|x\b|st\b|nd\b|rd\b|th\b|star|stars|g\b|mins?|hrs?|pax|people|\+)", re.I)
NUM_DIGIT_BEFORE = {"level", "step", "no", "number", "page", "part", "chapter", "grade", "room", "unit", "block", "rm",
                    "version", "v", "figure", "fig", "table", "section", "tier", "plan", "stage", "phase", "class",
                    "week", "day", "month", "year", "top", "category", "item", "option", "type", "size", "model"}


def proper_noun_use(text, m):
    """True when a UK/US spelling match is part of a proper name or an all-caps label."""
    w = m.group(1)
    if w.isupper() and len(w) > 1:
        return True
    if not w[0].isupper():
        return False
    pre = text[:m.start()]
    if not re.search(r"\w", pre) or re.search(r"[.!?]\s*$", pre):
        return False
    return bool(re.match(r"\s+[A-Z][a-z]+", text[m.end():]) or re.search(r"[A-Z][a-z]+\s+$", pre))


def heading_style(coll, text):
    """Return 'title', 'sentence' or None (not enough words to tell)."""
    if not text or text.upper() == text:
        return None
    words = re.findall(r"[A-Za-z][A-Za-z'’-]*", text)
    small = {"a", "an", "the", "of", "in", "on", "to", "for", "and", "or", "at", "by", "vs", "with", "from", "as", "is"}
    rest = [w for w in words[1:] if w.lower() not in small and len(w) >= 2 and not coll_ignored(coll, w)]
    if len(rest) < 2:
        return None
    frac = sum(1 for w in rest if w[0].isupper()) / len(rest)
    if frac >= 0.75:
        return "title"
    if frac <= 0.34:
        return "sentence"
    return None


NUM_FIXED_BEFORE_RE = re.compile(r"\b(?:no|number|one\s+or|two\s+or|three\s+or)\s+$", re.I)
NUM_FIXED_AFTER_RE = re.compile(
    r"\s*(?:or\s+(?:two|three|four|five|six|seven|eight|nine|ten)\b|another\b|and\s+only\b|more\b|such\b|size\s+fits\b|"
    r"at\s+a\s+time\b|by\s+one\b|of\b|[-\u2010\u2011]\s*(?:off|stop|way)\b)", re.I)


def _num_fixed_expr(text, start, end):
    """A number word inside a fixed expression (no two, one by one, number one, one-off ...)."""
    word = text[start:end].lower()
    before, after = text[:start], text[end:]
    if NUM_FIXED_BEFORE_RE.search(before):
        if word == "one" and re.search(r"\b(?:no|number)\s+$", before, re.I):
            return True
        if word != "one" and re.search(r"\b(?:no|one\s+or|two\s+or|three\s+or)\s+$", before, re.I):
            return True
    if re.search(r"\bnumber\s+$", before, re.I) or (word == "one" and re.search(r"\bone\s+by\s+$", before, re.I)):
        return True
    return bool(NUM_FIXED_AFTER_RE.match(after))


def check_extra(coll, block, ctx, text, sentences):
    """Rules that need more than a table row. text is the apostrophe-normalised block text."""
    kind = block.kind
    # lowercase sentence starts (running paragraphs only)
    if kind == "para" and block.tagged in (None, "P"):
        t = text
        fm = re.match(r"[a-z][\w'’-]*", t)
        if fm and not re.match(r"[a-z][A-Z]", t) and not re.match(r"[a-z]\.", t) and not re.match(r"i(?:['’]\w+)?\b", t) \
                and not (fm.group().lower() == "by" and len(t.split()) <= 8):  # a byline
            coll.add(block, 0, fm.end(), "Style", "CAP-SENT-START", "must",
                     "Sentence starts with a lowercase letter.", "Capitalise '%s'." % fm.group())
        for m in re.finditer(r"([.!?])([\"')\]]*)\s+([\"'(\[]*)([a-z][\w'’-]*)", t):
            p = m.start(1)
            if (p > 0 and t[p - 1] == ".") or m.group(2):
                continue
            wm = re.search(r"([A-Za-z.]+|\d+)$", t[:p])
            prev = wm.group(1).lower().rstrip(".") if wm else ""
            if m.group(1) == "." and (prev in SENT_ABBR or prev.isdigit() or "." in prev
                                      or (len(prev) == 1 and wm.group(1).isupper())):
                continue
            nw = m.group(4)
            if re.match(r"[a-z][A-Z]", nw) or re.match(r"i(?:['’]\w+)?$", nw) or nw.lower() in ("iphone", "ipad", "ios", "ebay", "macos", "icloud"):
                continue
            if re.match(r"[a-z]\.[a-z]", t[m.start(4):m.start(4) + 4]):
                continue
            coll.add(block, m.start(4), m.end(4), "Style", "CAP-SENT-START", "must",
                     "Sentence starts with a lowercase letter.", "Capitalise '%s'." % nw)
    apply_rules(coll, block, CAP_FMT_RULES, sentences, ctx, text)
    for rx, sug in TYPO_RES:
        for m in rx.finditer(text):
            coll.add(block, m.start(), m.end(), "L1", "TYPO-PHRASE", "must", "Typo or run-together phrase.", sug)
    for m in SPELL_COMMON_RE.finditer(text):
        coll.add(block, m.start(), m.end(), "Spelling", "SPELL-COMMON", "must",
                 "Misspelling of '%s'." % SPELL_COMMON[m.group(1).lower()], SPELL_COMMON[m.group(1).lower()])
    if ctx.variant == "en-GB":
        for m in re.finditer(r"\bcancelation(?:s)?\b", text, re.I):
            coll.add(block, m.start(), m.end(), "Spelling", "SPELL-COMMON", "must", "British spelling is 'cancellation'.", "cancellation")
    for term in ctx.banned:
        for m in re.finditer(r"(?<!\w)" + re.escape(term) + r"(?!\w)", text, re.I):
            coll.add(block, m.start(), m.end(), "Style", "CLIENT-BANNED", "must", "The client does not use this word.", "remove or replace it")
    for term in ctx.brand:
        for m in re.finditer(r"(?<!\w)" + re.escape(term) + r"(?!\w)", text, re.I):
            if m.group() != term:
                coll.add(block, m.start(), m.end(), "Spelling", "BRAND-CASE", "should",
                         "Client spelling is '%s'." % term, term, whole=True)
    # numbers: house preference unless the client config asks for one style
    if kind in ("para", "list", "other", "meta", "title", "heading", "table"):
        for m in NUM_WORD_UNIT_RE.finditer(text):
            coll.add(block, m.start(), m.end(), "Style", "NUM-SPELT-UNIT", "flag",
                     "Spelt-out number with a price, measurement or percentage.", "use numerals (5 per cent, RM10, 3 km)")
    if kind in ("para", "list") and ctx.numbers == "numerals":
        for m in NUM_WORD_RE.finditer(text):
            if NUM_WORD_UNIT_RE.match(text, m.start()) or _num_fixed_expr(text, m.start(), m.end()):
                continue
            coll.add(block, m.start(), m.end(), "Style", "NUM-STYLE", "should",
                     "Small number spelt out; the chosen style is numerals.", "use the numeral")
    if kind in ("para", "list") and ctx.numbers == "words":
        for m in NUM_DIGIT_RE.finditer(text):
            if NUM_DIGIT_UNIT_AFTER.match(text, m.end()):
                continue
            prev = re.search(r"([A-Za-z]+)\.?\s+$", text[:m.start()])
            if prev and prev.group(1).lower() in NUM_DIGIT_BEFORE:
                continue
            coll.add(block, m.start(), m.end(), "Style", "NUM-STYLE", "should",
                     "Small number as a numeral; the chosen style is words.", "spell it out")


ASK_WORD_RE = re.compile(r"(?:ask\w*|recommend\w*|suggest\w*|insist\w*|request\w*|require\w*|demand\w*|propos\w*|"
                         r"prefer\w*|advis\w*|urg\w*|important|essential|vital|necessary|crucial)", re.I)


def _after_ask_that(sent, pos):
    """True when the words just before pos hold 'that' after a verb or adjective of asking (subjunctive)."""
    toks = [w.group().lower() for w in re.finditer(r"[A-Za-z'’-]+", sent[:pos])][-8:]
    return any(t == "that" and any(ASK_WORD_RE.fullmatch(x) for x in toks[:i]) for i, t in enumerate(toks))


SAME_PAST = set("set put cut hit let cost shut read spread quit hurt beat bet fit cast burst split upset".split())
TENSE_MUST_VERBS = sorted(set(v for v in BASE_VERBS if v not in SAME_PAST and v not in ("have", "do")) | set(
    "introduce add expand hire grow relocate serve create develop establish extend welcome appoint sign upgrade "
    "renovate organise organize host run sell hold lose keep leave show".split()))
TENSE_START_RE = re.compile(
    r"^[\"'(\[]*(?:yesterday|last\s+(?:week|month|year|night|" + DAY_RE + r")|in\s+((?:19|20)\d\d)|"
    r"(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten|a|an|several|a\s+few|many)\s+(?:years?|months?|weeks?|days?)\s+ago)"
    r"\s*,?\s+", re.I)
TENSE_SUBJ_VERB_RE = re.compile(
    r"(?:(?P<pron>we|i|they|he|she|it)|(?P<np>(?:our|the|my)(?:\s+[A-Za-z-]+){0,2}?))\s+"
    r"(?:(?:also|just|only|always|then|quickly|already|finally)\s+)?(?P<verb>" + "|".join(TENSE_MUST_VERBS) + r")\b", re.I)
TENSE_NP_FOLLOW = {"a", "an", "the", "our", "their", "my", "his", "her", "its", "this", "that", "these", "those", "some",
                   "many", "all", "to", "in", "on", "at", "with", "for", "from", "and", "or", "up", "out", "over", "early",
                   "again", "now", "us", "you", "them", "it", "more", "new", "every", "each", "any", "two", "three"}


def _tense_check(coll, block, s, sent):
    if FUTURE_RE.search(sent):
        return
    # MUST: the sentence opens with a past-time marker, then a subject and a base-form verb
    sm = TENSE_START_RE.match(sent)
    if sm and (sm.group(1) is None or int(sm.group(1)) < datetime.date.today().year):
        vm = TENSE_SUBJ_VERB_RE.match(sent, sm.end())
        if vm:
            tail = re.match(r"\s*([A-Za-z]+|\d+)?", sent[vm.end():])
            nxt = (tail.group(1) or "").lower() if tail else ""
            clause_end = bool(re.match(r"\s*(?:[.,;:!?)]|$)", sent[vm.end():]))
            if vm.group("pron") or clause_end or nxt in TENSE_NP_FOLLOW or nxt.isdigit():
                coll.add(block, s + vm.start("verb"), s + vm.end("verb"), "L1", "L1-TENSE", "must",
                         "Past-time marker ('%s') opens the sentence but the verb ('%s') is in the base form."
                         % (sm.group().strip(" ,\"'(["), vm.group("verb")),
                         "use the past tense: introduced / finished / opened")
                return
    # FLAG: a marker anywhere, with a base-form verb in the same clause (a time marker does not cross ', and/but/so')
    bounds = [0] + [m.end() for m in re.finditer(r",\s+(?:and|but|so)\s+", sent)] + [len(sent)]
    for a, b in zip(bounds, bounds[1:]):
        clause = sent[a:b]
        pm = PAST_MARK_RE.search(clause)
        if not pm:
            continue
        yr = pm.group(1)
        if yr is not None and int(yr) >= datetime.date.today().year:
            continue
        for vm in PAST_VERB_RE.finditer(clause):
            verb = vm.group(1).lower()
            if verb == "have":
                nxt = re.match(r"\s+([A-Za-z]+|\d+)", clause[vm.end():])
                if not nxt or not (nxt.group(1).lower() in TENSE_NP_FOLLOW or nxt.group(1).isdigit()):
                    continue  # 'have' plus a participle: present perfect
            coll.add(block, s + a + vm.start(), s + a + vm.end(), "L1", "L1-TENSE", "flag",
                     "Past-time marker ('%s') with a base-form verb ('%s'): tense not marked?" % (pm.group(0), vm.group(1)),
                     "use the past tense (or present perfect)")
            break


def check_block(coll, block, ctx):
    variant = ctx.variant
    ctx.kind = block.kind
    text = block.text
    ntext = text.replace("’", "'").replace("‘", "'")  # same length: offsets stay valid
    sentences = split_sentences(text)
    kind = block.kind

    # --- L1 table rules (new rules included)
    apply_rules(coll, block, L1_RULES + NEW_RULES, sentences, ctx, ntext)
    check_extra(coll, block, ctx, ntext, sentences)

    # --- sentence-level custom rules
    for s, e in sentences:
        sent = text[s:e]
        sl = sent.strip()
        if kind in ("para", "list", "table", "other", "title", "meta", "heading"):
            # quantifier + singular
            check_quant(coll, block, s, sent)
            # there-is cue
            m = THERE_HAVE_RE.match(sent)
            if m:
                last = m.group(1).split()[-1].lower() if m.group(1).split() else ""
                if last not in SUBJECT_END and " we " not in " " + m.group(1).lower() + " ":
                    coll.add(block, s, s + m.end(), "L1", "L1-THERE-HAVE", "must",
                             "'have' used for 'there is/are' (Vietnamese and Malay pattern).", "There are 12 technicians in our company.")
            # past marker + base verb
            _tense_check(coll, block, s, sent)
            # third-person -s
            for m in THIRD_SING_RE.finditer(sent):
                if _after_ask_that(sent, m.start()):
                    continue  # subjunctive: 'We ask that every client arrive early.'
                coll.add(block, s + m.start(), s + m.end(), "L1", "L1-3SG", "must",
                         "Singular subject with a bare or plural verb: third-person -s missing.", "checks / installs / is")
            for m in COLLECTIVE_RE.finditer(sent):
                if THERE_HAVE_RE.match(sent):
                    continue
                if variant == "en-US":
                    coll.add(block, s + m.start(), s + m.end(), "L1", "L1-COLLECTIVE", "flag",
                             "Collective noun with a plural verb: American English takes a singular verb.",
                             "the team provides ... its")
                else:  # UK English accepts it; judged across the whole document in file_level_checks
                    if not hasattr(coll, "coll_plural"):
                        coll.coll_plural, coll.coll_sing = {}, {}
                    coll.coll_plural.setdefault(m.group().split()[1].lower(), []).append((block, s + m.start(), s + m.end()))
            if variant != "en-US":
                for m in COLLECTIVE_SING_RE.finditer(sent):
                    if not hasattr(coll, "coll_plural"):
                        coll.coll_plural, coll.coll_sing = {}, {}
                    coll.coll_sing.setdefault(m.group(1).lower(), []).append((block, s + m.start(), s + m.end()))
            for m in PLURAL_SUBJ_RE.finditer(sent):
                if m.group(1).lower() in PLURAL_NOT or m.group(1).lower() in VERB_S or m.group(1).lower().endswith(("ss", "us", "is")):
                    continue
                if re.search(r"\b(?:what|whatever|how|why|where|whether|all|that|which)\s*$", sent[:m.start()], re.I):
                    continue
                if re.search(r"\b(?:each|one|either|neither|none|every one) of\s*$", sent[:m.start()], re.I):
                    continue
                coll.add(block, s + m.start(), s + m.end(), "L1", "L1-SVA", "must",
                         "Plural subject with a singular verb ('%s %s'): agreement." % (m.group(1), m.group(2)),
                         "match the verb to the plural subject")
            # a / an
            if sl and any(c.islower() for c in sl):
                for m in A_AN_RE.finditer(sent):
                    art = m.group(1)
                    nxt = m.group(2)
                    if nxt.lower() in A_AN_SKIP_NEXT:
                        continue
                    if art[0].isupper() and m.start() != len(sent) - len(sent.lstrip()):
                        continue
                    vs = vowel_sound(nxt)
                    if vs is None:
                        continue
                    if art.lower() == "a" and vs:
                        coll.add(block, s + m.start(), s + m.end(), "L1", "L1-A-AN", "must",
                                 "'a' before a vowel sound ('%s')." % nxt, "an %s" % nxt)
                    elif art.lower() == "an" and not vs:
                        coll.add(block, s + m.start(), s + m.end(), "L1", "L1-A-AN", "must",
                                 "'an' before a consonant sound ('%s')." % nxt, "a %s" % nxt)
            # sentence length
            if kind in ("para", "list"):
                words = [w for w in re.split(r"\s+", sent.strip()) if re.search(r"[A-Za-z0-9" + PLACEHOLDER + "]", w)]
                n = len(words)
                if n > 40:
                    # at most three of these per document; file_level_checks adds one summary for the rest
                    if getattr(coll, "long_seen", 0) < 3:
                        coll.add(block, s, min(e, s + 60), "Style", "STYLE-LONG-35", "flag",
                                 "Sentence is %d words (over 40): may be hard to read." % n,
                                 "split into two or three sentences", whole=True)
                    else:
                        if not getattr(coll, "long_extra", 0):
                            coll.long_extra_at = (block, s, min(e, s + 60))
                        coll.long_extra = getattr(coll, "long_extra", 0) + 1
                    coll.long_seen = getattr(coll, "long_seen", 0) + 1

    # --- doubled words
    for m in re.finditer(r"\b([A-Za-z]{1,})\s+\1\b", text, re.I):
        w = m.group(1).lower()
        if w in ("had", "that"):
            continue
        func = w in {"the", "a", "an", "to", "of", "in", "on", "at", "and", "or", "is", "are", "we", "you", "our", "your",
                     "for", "with", "can", "will", "it", "be", "by", "as", "if", "so", "do", "this", "from", "us"}
        coll.add(block, m.start(), m.end(), "L1", "L1-DOUBLED", "must" if func else "flag",
                 "Repeated word ('%s')." % m.group(), "delete the repeat" if func else "typo, or reduplication (big big): use one word or 'very'")

    # --- global regex lists (block scope)
    for rid, sev, pat, msg, sug in GOV_PHRASES:
        for m in re.finditer(pat, text, re.I):
            coll.add(block, m.start(), m.end(), "Style", rid, sev, msg, sug)
    for rid, sev, pat, msg, sug in PUNCT_RULES:
        for m in re.finditer(pat, text):
            coll.add(block, m.start(), m.end(), "Style", rid, sev, msg, sug)
    for m in re.finditer(r"\s&\s", text):
        before = re.search(r"(\S+)$", text[:m.start()])
        after = re.match(r"\s&\s(\S+)", text[m.start():])
        if before and after and before.group(1)[:1].isupper() and after.group(1)[:1].isupper() and kind not in ("title",):
            continue
        coll.add(block, m.start(), m.end(), "Style", "STYLE-AMPERSAND", "flag", "'&' in running text (house preference).", "and")

    # --- slop
    text = ntext
    anti_spans = []
    for key, pat in ANTITHESIS:
        for m in re.finditer(pat, text, re.I):
            if any(m.start() < e2 and m.end() > s2 for s2, e2 in anti_spans):
                continue
            anti_spans.append((m.start(), m.end()))
            coll.add(block, m.start(), m.end(), "Slop", "SLOP-ANTITHESIS", "must",
                     "Antithesis tic (%s): the number-one AI tell." % key, "state the real claim directly; drop the negated half")
    for m in AI_WORD_RE.finditer(text):
        coll.add(block, m.start(), m.end(), "Slop", "SLOP-AIWORD", "should",
                 "AI-flavoured word.", "plain word (see ai-phrase-database.md, category 4)")
    for m in THROAT_RE.finditer(text):
        coll.add(block, m.start(), m.end(), "Slop", "SLOP-THROAT", "should", "Throat-clearing or stock opener/closer.", "cut it and state the point")
    for m in WHETHER_RE.finditer(text):
        coll.add(block, m.start(), m.end(), "Slop", "SLOP-THROAT", "flag",
                 "Stock opener if the list is padding; fine if these are the real customer types.",
                 "keep it if the list names the real customer types; cut it if it is padding")
    for m in CHATBOT_RE.finditer(text):
        coll.add(block, m.start(), m.end(), "Slop", "SLOP-CHATBOT", "must", "Chatbot artefact.", "delete")
    cm = CHATBOT_LINE_RE.match(text)
    if cm and CHATBOT_NOUN_RE.search(text) and CHATBOT_ADJ_RE.search(text):
        coll.add(block, 0, cm.end(), "Slop", "SLOP-CHATBOT", "must", "Chatbot artefact: a pasted lead-in line.", "delete")
    for m in PLAY_ROLE_RE.finditer(text):
        coll.add(block, m.start(), m.end(), "Slop", "SLOP-PLAY-ROLE", "should",
                 "Stock phrase ('plays an important role').", "say what it does: Cleaning keeps allergens out of the air.")
    for m in HONESTLY_RE.finditer(text):
        coll.add(block, m.start(), m.end(), "Slop", "SLOP-HONESTLY", "should",
                 "Sentence opener that implies the rest was less than honest.", "delete the opener and state the point")
    for m in re.finditer("—|―|(?<=\\w) -- (?=\\w)", text):
        coll.add(block, m.start(), m.end(), "Slop", "SLOP-EMDASH", "must", "Em dash.", "comma, colon, full stop or parentheses")
    for m in re.finditer(r"\s–\s", text):
        if re.search(r"(?:\d|am|pm|a\.m\.|p\.m\.)$", text[:m.start()], re.I) and re.match(r"\d", text[m.end():]):
            coll.add(block, m.start(), m.end(), "Slop", "SLOP-ENDASH-RANGE", "flag", "Spaced en dash in a range (house preference).",
                     "use 'to' (9 am to 6 pm) if the style guide says so")
            continue
        coll.add(block, m.start(), m.end(), "Slop", "SLOP-ENDASH", "must", "Spaced en dash used as punctuation.", "comma, colon or full stop")
    for m in re.finditer(r"(?<=\d)–(?=\d)", text):
        coll.add(block, m.start(), m.end(), "Slop", "SLOP-ENDASH-RANGE", "flag", "En dash in a range (house preference).", "use 'to' (500 to 900) if the style guide says so")
    for m in re.finditer("[‘’“”]", block.text):
        coll.add(block, m.start(), m.end(), "Slop", "SLOP-CURLY", "must", "Curly quote.", "straight quote")
    for m in EMOJI_RE.finditer(text):
        coll.add(block, m.start(), m.end(), "Slop", "SLOP-EMOJI", "must", "Emoji.", "delete")

    # --- headings
    if kind == "heading":
        tail = text.rstrip()
        if not block.structural and ((tail.endswith(".") and not tail.endswith("...")) or tail.endswith(":")):
            coll.add(block, 0, len(text), "Style", "STYLE-HEADING-END", "should",
                     "Heading ends with a %s." % ("colon" if tail.endswith(":") else "full stop"), "remove the final punctuation", whole=True)
    if kind == "heading" and not block.structural and ctx.heading_case in ("sentence", "title"):
        st = heading_style(coll, text)
        if st and st != ctx.heading_case:
            coll.add(block, 0, len(text), "Style", "STYLE-HEADING-CASE", "should",
                     "%s uses %s case; the chosen style is %s case." % ("Title" if kind == "title" else "Heading", st, ctx.heading_case),
                     "capitalise the first word and proper nouns only" if ctx.heading_case == "sentence" else "capitalise the main words",
                     whole=True)
    if kind == "title":
        n = len(text.strip())
        if n > 65:
            coll.add(block, 0, len(text), "Style", "STYLE-TITLE-LEN", "flag",
                     "Title is %d characters; search results show about 60." % n,
                     "keep it as written; give the SEO lead its length and one shorter option in the notes", whole=True)
        elif n > 60:
            coll.add(block, 0, len(text), "Style", "STYLE-TITLE-LEN", "flag",
                     "Title is %d characters (may truncate above 60)." % n, "check the SERP preview", whole=True)
    if kind == "meta":
        n = len(text.strip())
        if n > 160:
            coll.add(block, 0, len(text), "Style", "STYLE-META-LEN", "flag",
                     "Meta description is %d characters (aim for 120 to 160)." % n,
                     "keep it; put a shorter draft in the notes for the SEO lead", whole=True)
        elif 0 < n < 120:
            coll.add(block, 0, len(text), "Style", "STYLE-META-LEN", "flag",
                     "Meta description is %d characters (aim for 120 to 160)." % n,
                     "keep it; put a fuller draft in the notes for the SEO lead", whole=True)
    if kind in ("title", "meta") and block.note_n is not None and block.note_n != len(text.strip()):
        coll.add(block, 0, len(text), "Style", "STYLE-CHAR-NOTE", "should",
                 "The note says %d characters; the text is %d. Update the note." % (block.note_n, len(text.strip())),
                 "correct the count", whole=True)

    if variant == "en-GB":
        for m in re.finditer(r"(?<![\w.])[ap]\.m\b\.?", text, re.I):
            coll.add(block, m.start(), m.end(), "Style", "STYLE-AMPM", "flag",
                     "Dotted a.m./p.m.", "am / pm (default; follow the client config)")

    # --- spelling
    if variant == "en-GB":
        for m in SPELL_US_RE.finditer(text):
            w = m.group(1).lower()
            if proper_noun_use(text, m):
                continue
            coll.add(block, m.start(), m.end(), "Spelling", "SPELL-US", "must", "US spelling in an en-GB piece.", US_TO_UK[w])
        for m in LICENCE_NOUN_RE.finditer(text):
            coll.add(block, m.start(1), m.end(1), "Spelling", "SPELL-LICENCE", "must", "'license' as a noun in en-GB.", "licence (noun); license is the verb")
    else:
        for m in SPELL_UK_RE.finditer(text):
            w = m.group(1).lower()
            if proper_noun_use(text, m):
                continue
            coll.add(block, m.start(), m.end(), "Spelling", "SPELL-UK", "must", "UK spelling in an en-US piece.", UK_TO_US[w])
        for m in LICENCE_US_RE.finditer(text):
            coll.add(block, m.start(), m.end(), "Spelling", "SPELL-LICENCE", "must", "'licence' in en-US.", "license")
        for m in PRACTISE_RE.finditer(text):
            coll.add(block, m.start(), m.end(), "Spelling", "SPELL-PRACTISE", "must", "'practise' is UK only.", "practice")


def coll_ignored(coll, word):
    w = word.lower()
    return any(t == w for t in coll.ignore)


def file_level_checks(coll, blocks, ctx):
    variant = ctx.variant
    for noun, plural_uses in getattr(coll, "coll_plural", {}).items():
        sing_uses = coll.coll_sing.get(noun)
        if sing_uses:
            pb, ps, pe = plural_uses[0]
            sb, ss, se = sing_uses[0]
            coll.add(pb, ps, pe, "L1", "L1-COLLECTIVE", "flag",
                     "'%s' takes a plural verb on line %d and a singular verb on line %d: keep one choice."
                     % (noun, pb.line_at(ps), sb.line_at(ss)),
                     "the %s provides ... its (or) the %s provide ... their, everywhere" % (noun, noun))
    extra = getattr(coll, "long_extra", 0)
    if extra:
        blk, st, en = coll.long_extra_at
        coll.add(blk, st, en, "Style", "STYLE-LONG-35", "flag",
                 "%d more sentence%s in the piece run over 40 words." % (extra, "" if extra == 1 else "s"),
                 "split the longest ones", whole=True)
    # exclamation marks total (house preference: flag only)
    count = 0
    for b in blocks:
        for m in re.finditer("!", b.text):
            count += 1
            if count == 3:
                coll.add(b, m.start(), m.end(), "Style", "STYLE-EXCLAIM-TOTAL", "flag",
                         "More than 2 exclamation marks in the piece.", "keep the count low; let facts carry the energy", whole=True)
    # headings that mix Title Case and sentence case (one flag for the document)
    if ctx.heading_case == "keep":
        # compare within one heading level only (an H1 in Title Case over sentence-case H2s is normal);
        # 'Meta title:' and 'Title:' lines are not headings
        by_level = {}
        for b in blocks:
            if b.kind == "heading" and not b.structural:
                st = heading_style(coll, b.text)
                if st:
                    by_level.setdefault(b.level, []).append((b, st))
        for level in sorted(by_level, key=lambda v: (v is None, v)):
            styles = by_level[level]
            n_title = sum(1 for _, s in styles if s == "title")
            n_sent = sum(1 for _, s in styles if s == "sentence")
            if n_title >= 2 and n_sent >= 2:
                first = styles[0][0]
                coll.add(first, 0, len(first.text), "Style", "STYLE-HEADING-MIX", "flag",
                         "%d headings of the same level use Title Case and %d use sentence case: pick one."
                         % (n_title, n_sent),
                         "choose one style for all headings of that level", whole=True)
    # mixed spelling: detect both UK-only and US-only forms present (all hits already collected)
    uk_forms = set()
    us_forms = set()
    for b in blocks:
        for m in SPELL_UK_RE.finditer(b.text):
            if m.group(1).lower() not in SPELL_UK_ONLY_SKIP and not proper_noun_use(b.text, m):
                uk_forms.add((m.group(1).lower(), b, m.start(), m.end()))
        for m in SPELL_US_RE.finditer(b.text):
            if not proper_noun_use(b.text, m):
                us_forms.add((m.group(1).lower(), b, m.start(), m.end()))
    if uk_forms and us_forms:
        minority = us_forms if variant == "en-GB" else uk_forms
        w, b, s, e = sorted(minority, key=lambda t: t[1].marks[0][1])[0]
        others = sorted({t[0] for t in (uk_forms | us_forms)})
        coll.add(b, s, e, "Spelling", "SPELL-MIX", "must",
                 "Piece mixes UK and US spelling (%s)." % ", ".join(others[:6]), "use one variant throughout (%s)" % variant)


def analyse(raw_text, variant="en-GB", is_html=False, ignore=(), brand=(), banned=(),
            heading_case="keep", numbers="keep"):
    """Run every check on raw file text. Returns (hits, skipped_notes, skipped_foreign)."""
    ctx = Ctx(variant, heading_case, numbers, banned, brand)
    extras = ()
    if is_html:
        raw_lines, extras = preprocess_html(raw_text)
    else:
        raw_lines = raw_text.splitlines()
    blocks = build_blocks(raw_lines, is_html, extras)
    coll = Collector(list(ignore or []) + list(brand or []))
    for b in blocks:
        check_block(coll, b, ctx)
    file_level_checks(coll, blocks, ctx)
    return coll.hits, blocks.skipped_notes, blocks.skipped_foreign


def run_consistency(raw_text, brand, ignore):
    """Merge hits from scripts/consistency.py when it exists. Any failure is silent."""
    try:
        here = os.path.dirname(os.path.abspath(__file__))
        if here not in sys.path:
            sys.path.insert(0, here)
        mod = importlib.import_module("consistency")
        found = mod.find_inconsistencies(raw_text, brands=brand or None, ignore=ignore or None)
        out = []
        for d in found or []:
            sev = d.get("severity", "flag")
            out.append({"line": int(d.get("line", 0)), "group": "Consistency", "id": str(d.get("id", "CONSISTENCY")),
                        "severity": sev if sev in SEV_ORDER else "flag", "match": str(d.get("excerpt", "")),
                        "excerpt": str(d.get("excerpt", "")), "message": str(d.get("message", "")),
                        "suggestion": str(d.get("suggestion", ""))})
        return out, True
    except Exception:
        return [], False


def main():
    ap = argparse.ArgumentParser(description="Check SEO web copy for L1 errors, AI slop, style and spelling variant.")
    ap.add_argument("file")
    ap.add_argument("--variant", default="en-GB", choices=["en-GB", "en-US"])
    ap.add_argument("--json", action="store_true", help="print hits as JSON")
    ap.add_argument("--ignore", nargs="*", default=[], metavar="TERM", help="terms to never flag (brand names, keywords)")
    ap.add_argument("--brand", nargs="*", default=[], metavar="NAME", help="exact client spellings of brand and product names")
    ap.add_argument("--banned", nargs="*", default=[], metavar="WORD", help="words or phrases the client bans")
    ap.add_argument("--no-consistency", action="store_true", help="skip the cross-document consistency check")
    ap.add_argument("--heading-case", default="keep", choices=["sentence", "title", "keep"],
                    help="heading style the client wants (default keep: only flag a mix)")
    ap.add_argument("--numbers", default="keep", choices=["words", "numerals", "keep"],
                    help="small-number style the client wants (default keep: no hit)")
    args = ap.parse_args()
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    try:
        with open(args.file, "r", encoding="utf-8", errors="replace") as fh:
            raw_text = fh.read()
    except Exception as exc:  # exit 0 always
        print("Could not read %s: %s" % (args.file, exc))
        print("MUST: 0  SHOULD: 0  FLAG: 0")
        return 0
    is_html = args.file.lower().endswith((".html", ".htm"))
    try:
        hits, skipped_notes, skipped_foreign = analyse(
            raw_text, args.variant, is_html, args.ignore, args.brand, args.banned, args.heading_case, args.numbers)
    except Exception as exc:  # never crash: report and exit 0
        print("check_copy could not finish on %s: %s" % (args.file, exc))
        print("MUST: 0  SHOULD: 0  FLAG: 0")
        return 0
    groups = [g for g in GROUP_ORDER if g != "Consistency"]
    if not args.no_consistency:
        extra, ran = run_consistency(raw_text, args.brand, args.ignore)
        if ran:
            hits = hits + extra
            groups.append("Consistency")
    hits = sorted(hits, key=lambda h: (h["line"], SEV_ORDER[h["severity"]], h["id"]))
    counts = {"must": 0, "should": 0, "flag": 0}
    for h in hits:
        counts[h["severity"]] += 1
    if args.json:
        print(json.dumps(hits, ensure_ascii=False, indent=2))
        return 0
    print("check_copy: %s  variant=%s  (every hit is a lead to check)" % (args.file, args.variant))
    for g in groups:
        gh = [h for h in hits if h["group"] == g]
        c = {s: sum(1 for h in gh if h["severity"] == s) for s in ("must", "should", "flag")}
        print("\n== %s: %d hits (must %d, should %d, flag %d)" % (GROUP_TITLES[g], len(gh), c["must"], c["should"], c["flag"]))
        for h in gh:
            print("L%d: \"%s\"  [%s/%s] %s \u2192 %s" % (h["line"], h["excerpt"], h["id"], h["severity"], h["message"], h["suggestion"]))
    print()
    if skipped_notes:
        print("Skipped %d developer-note lines." % skipped_notes)
    if skipped_foreign:
        print("Skipped %d lines in another language." % skipped_foreign)
    print("MUST: %d  SHOULD: %d  FLAG: %d" % (counts["must"], counts["should"], counts["flag"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
