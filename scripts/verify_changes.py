#!/usr/bin/env python3
"""verify_changes.py - compares ORIGINAL copy with CORRECTED copy after a proofread.

Usage:
    verify_changes.py ORIGINAL CORRECTED [--keyword "phrase" ...] [--brand NAME ...] [--json]

Lists every difference in the things a proofreader must not change by accident: numbers, phone numbers,
emails, links, headings, slug and keyword lines, keyword counts, names, length, and leftovers such as
em dashes. Each section prints OK or a list of CHECK lines (something to explain or undo) and info lines
(worth a glance, not counted). The last line is "FIDELITY: n items to explain".

Inputs: .md, .txt or .html. A .docx is read through docx_extract.extract_items(); when that is not
possible the script asks for a text or markdown export. Always exits 0. Python 3.9+, standard library only.
"""
import argparse
import difflib
import json
import os
import re
import sys
from collections import Counter, OrderedDict

# ---------------------------------------------------------------- reading

def read_text(path):
    """Returns (text, linemap, links). For a .docx the linemap maps each text line to its paragraph
    number and links holds the Word hyperlinks as (url, anchor text, paragraph number)."""
    if path.lower().endswith(".docx"):
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import docx_extract  # may fail: caller handles
        items = docx_extract.extract_items(path)
        lines, linemap, links = [], {}, []
        for it in items:
            txt = it.get("text", "")
            if not txt.strip():
                continue
            style = str(it.get("style", ""))
            m = re.match(r"Heading (\d)", style)
            prefix = ""
            if m:
                prefix = "#" * int(m.group(1)) + " "
            elif style == "Title":
                prefix = "# "
            for k, part in enumerate(txt.split("\n")):
                lines.append((prefix if k == 0 else "") + part)
                linemap[len(lines)] = it.get("index")
            lines.append("")
            for lk in it.get("links", []) or []:
                links.append((str(lk.get("url", "")).strip(), re.sub(r"\s+", " ", str(lk.get("text", ""))).strip(), it.get("index")))
        return "\n".join(lines), linemap, links
    with open(path, "r", encoding="utf-8") as fh:
        return fh.read(), None, []


def loc(d, ln):
    """Place name for messages: L12 for text files, p12 (paragraph number) for Word files."""
    if d.linemap is not None and ln in d.linemap:
        return "p%s" % d.linemap[ln]
    return "L%d" % ln


# ---------------------------------------------------------------- patterns

URL_RE = re.compile(r"(?:https?://|www\.)[^\s)>\]\"'<]+", re.I)
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
MD_LINK_RE = re.compile(r"(?<!!)\[([^\]]*)\]\(\s*([^)\s]+)(?:\s+\"[^\"]*\")?\s*\)")
HTML_LINK_RE = re.compile(r"<a\b[^>]*?\bhref\s*=\s*[\"']([^\"']+)[\"'][^>]*>(.*?)</a>", re.I | re.S)
TAG_STRIP_RE = re.compile(r"</?[A-Za-z][^>]*>")
LEAD_TAG_RE = re.compile(r"^\s*(?:\[[A-Z][A-Z0-9 /_.+-]{0,30}\]\s*)+")
NOTE_LINE_RE = re.compile(r"^\s*\[(?:layout|dev note|note|image)\s*:", re.I)
LIST_MARK_RE = re.compile(r"^(\s*)(?:[-*+]|\d+[.)])\s+")
MD_HEAD_RE = re.compile(r"^\s*(#{1,6})\s+(.*?)\s*#*\s*$")
LABEL_HEAD_RE = re.compile(r"^\s*(?:[-*]\s*)?\**\s*H([1-6])\s*\**\s*:\s*\**\s*(.*)$", re.I)
TAG_HEAD_RE = re.compile(r"^\s*\**\[H([1-6])\]\**\s*(.*)$")
INLINE_HTAG_RE = re.compile(r"^\s*\[H([1-6])\]\s*")
HTML_HEAD_RE = re.compile(r"^\s*<h([1-6])\b[^>]*>(.*?)</h\1>\s*$", re.I)

PROTECTED_RE = re.compile(
    r"^\s*(?:[-*>]\s*)?\**\s*(url slug|slug|url|canonical(?: url)?|focus(?:ed)? keywords?|focus keyphrase|"
    r"primary keywords?|secondary keywords?|supporting keywords?|target keywords?|keywords?|primary|secondary)"
    r"\s*\**\s*:\s*\**\s*(.*)$", re.I)
KEYWORD_LABELS = {"focus keyword", "focused keyword", "focus keywords", "focused keywords", "focus keyphrase",
                  "primary keyword", "primary keywords", "secondary keyword", "secondary keywords",
                  "supporting keyword", "supporting keywords", "target keyword", "target keywords", "keyword",
                  "keywords", "primary", "secondary"}
TITLE_LABEL_RE = re.compile(r"^\s*(?:[-*]\s*)?\**\s*(?:seo title|title tag|meta title|page title|title)\s*\**\s*:\s*\**\s*(.*)$", re.I)
META_LABEL_RE = re.compile(r"^\s*(?:[-*]\s*)?\**\s*(?:meta description|meta desc|description)\s*\**\s*:\s*\**\s*(.*)$", re.I)
TITLE_TAG_RE = re.compile(r"^\s*\[(?:META )?TITLE\]\s*(.*)$")
META_TAG_RE = re.compile(r"^\s*\[META(?: DESCRIPTION)?\]\s*(.*)$")

UNITS = (r"sq\.?\s?ft|sq\.?\s?m|sqft|sqm|square\s(?:feet|foot|metres|meters)|kg|km|cm|mm|ml|years?|yrs?|"
         r"months?|weeks?|days?|hours?|hrs?|minutes?|mins?|seconds?|a\.m\.|p\.m\.|am|pm|stars?|reviews?|"
         r"percent|per\scent|centres?|centers?|rooms?|bedrooms?|units?|classes|lessons|sessions|children|"
         r"customers|clients|projects|homes|countries|students|people|persons|pax")
NUMWORDS = {"zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
            "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15,
            "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19, "twenty": 20, "thirty": 30,
            "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90, "hundred": 100,
            "thousand": 1000}
UNIT_TAIL = r"(?:[\s-]?(?P<unit>" + UNITS + r")(?![A-Za-z\d]))"
NUM_RE = re.compile(
    r"(?<![\w.,:])(?:(?P<pre>US\$|SG\$|S\$|RM|MYR|SGD|USD|VND|[$\u20ac\u00a3])\s?)?"
    r"(?P<num>\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d{1,2}h\d{2}|\d{1,2}:\d{2}(?!\d)|\d+,\d{1,2}(?!\d)|\d+(?:\.\d+)?)"
    r"(?:(?P<ord>st|nd|rd|th)\b|(?P<pct>\s?%)|" + UNIT_TAIL + r"|(?P<suf>\s?(?:RM|SGD|USD|VND))\b|(?![A-Za-z\d]))",
    re.I)
_ONES = r"(?:zero|one|two|three|four|five|six|seven|eight|nine)"
_TEEN = r"(?:ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen)"
_TENS = r"(?:twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)"
_SEP = r"[\s-]+"
_TAIL = r"(?:" + _TENS + r"(?:" + _SEP + _ONES + r")?|" + _TEEN + r"|" + _ONES + r")"
_HUND = (r"(?:(?:" + _ONES + _SEP + r")?hundred(?:" + _SEP + r"and)?(?:" + _SEP + _TAIL + r")?)")
_UP999 = r"(?:" + _HUND + r"|" + _TAIL + r")"
_WORDS = (r"(?:" + _UP999 + _SEP + r"thousand(?:" + _SEP + r"(?:and" + _SEP + r")?" + _UP999 + r")?"
          r"|thousand|" + _UP999 + r")")
WORD_NUM_RE = re.compile(r"(?<![\w-])(?P<word>" + _WORDS + r")" + UNIT_TAIL, re.I)


BARE_WORD_RE = re.compile(r"(?<![\w-])(?P<word>" + _WORDS + r")(?![\w-])", re.I)


def parse_number_words(phrase):
    """'twenty-four' -> 24, 'one hundred and twenty' -> 120, 'two thousand' -> 2000."""
    total = cur = 0
    for tok in re.split(r"[\s-]+", phrase.lower().strip()):
        if tok == "and" or not tok:
            continue
        if tok == "hundred":
            cur = max(cur, 1) * 100
        elif tok == "thousand":
            total += max(cur, 1) * 1000
            cur = 0
        else:
            cur += NUMWORDS[tok]
    return total + cur
COUNTER_RE = re.compile(r"[(\[]\s*(\d+)\s*(?:chars?|characters?)\s*[)\]]", re.I)
CUR_CANON = {"rm": "MYR", "myr": "MYR", "s$": "SGD", "sg$": "SGD", "sgd": "SGD", "us$": "USD", "usd": "USD",
             "$": "$", "vnd": "VND", "\u20ac": "EUR", "\u00a3": "GBP"}

PHONE_RE = re.compile(r"(?<![\w.,/#$-])(?:\+\d{1,3}[ -]?)?(?:\(\d{1,4}\)[ -]?)?\d{2,5}(?:[ -]\d{2,5}){0,3}(?![\w]|[.,]\d)")
# the plain tick and cross marks U+2713 to U+2718 are used as bullets and are not counted
EMOJI_RE = re.compile("[\U0001F300-\U0001FAFF\U00002600-\U00002712\U00002719-\U000027BF\U00002B50\U00002B55\U0001F000-\U0001F2FF]")

SMALL_WORDS = {"in", "at", "of", "the", "for", "near"}


def words_of(text):
    return len(text.split())


def short(text, n=12):
    w = text.split()
    return " ".join(w[:n]) + (" ..." if len(w) > n else "")


def clean_emph(s):
    return s.replace("**", "").replace("__", "").strip()


# ---------------------------------------------------------------- parsing one document

class Doc(object):
    pass


def parse(text, linemap=None, xlinks=None):
    d = Doc()
    d.linemap = linemap
    d.xlinks = xlinks or []
    d.text = text
    d.lines = text.splitlines()
    d.protected = []      # (label, value, lineno)
    d.headings = []       # (level, text, lineno)
    d.title = []
    d.meta = []
    d.h1 = []
    d.prose = []          # (lineno, text) running text lines (no headings, no labels)
    d.body_lines = []     # (lineno, text) every body line, headings included, no h1/title/meta/labels
    d.paras = []          # (start_line, text)
    cur = []
    cur_start = [0]

    def flush():
        if cur:
            d.paras.append((cur_start[0], " ".join(cur)))
            del cur[:]

    in_fence = False
    for i, raw in enumerate(d.lines, 1):
        s = raw.strip()
        if s.startswith("```") or s.startswith("~~~"):
            in_fence = not in_fence
            flush()
            continue
        if in_fence:
            continue
        if not s:
            flush()
            continue
        if re.match(r"^\s*(?:-{3,}|\*{3,}|_{3,})\s*$", raw):
            flush()
            continue
        if re.match(r"^\s*\|?[\s:|-]+\|[\s:|-]*$", raw) and "|" in raw:
            flush()
            continue
        m = PROTECTED_RE.match(raw)
        if m:
            flush()
            d.protected.append((m.group(1).lower(), re.sub(r"\s+", " ", clean_emph(m.group(2))), i))
            continue
        m = TITLE_LABEL_RE.match(raw) or TITLE_TAG_RE.match(raw)
        if m:
            flush()
            d.title.append((i, clean_emph(m.group(1))))
            continue
        m = META_LABEL_RE.match(raw) or META_TAG_RE.match(raw)
        if m:
            flush()
            val = clean_emph(m.group(1))
            d.meta.append((i, val))
            if words_of(val) >= 1:
                d.paras.append((i, val))
            continue
        level = None
        htext = None
        m = MD_HEAD_RE.match(raw)
        if m:
            level, htext = len(m.group(1)), m.group(2)
            mt = INLINE_HTAG_RE.match(htext)
            if mt:
                level = int(mt.group(1))
                htext = htext[mt.end():]
        else:
            m = LABEL_HEAD_RE.match(raw) or TAG_HEAD_RE.match(raw) or HTML_HEAD_RE.match(raw)
            if m:
                level, htext = int(m.group(1)), m.group(2)
                htext = TAG_STRIP_RE.sub("", htext)
        if level is not None:
            flush()
            htext = re.sub(r"\s+", " ", clean_emph(htext))
            d.headings.append((level, htext, i))
            if level == 1:
                d.h1.append((i, htext))
            else:
                d.body_lines.append((i, htext))
            continue
        if NOTE_LINE_RE.match(raw):
            flush()
            d.paras.append((i, clean_emph(LEAD_TAG_RE.sub("", raw))))
            continue
        line = LEAD_TAG_RE.sub("", raw)
        is_item = bool(LIST_MARK_RE.match(line))
        line = LIST_MARK_RE.sub("", line)
        line = TAG_STRIP_RE.sub(" ", line) if "<" in line else line
        if line.lstrip().startswith("|"):
            flush()
            line = re.sub(r"\s*\|\s*", " ", line).strip()
            is_item = True
        if line.lstrip().startswith(">"):
            line = line.lstrip()[1:]
        line = clean_emph(line)
        if not line.strip():
            continue
        d.prose.append((i, line))
        d.body_lines.append((i, line))
        if is_item:
            flush()
            d.paras.append((i, line.strip()))
        else:
            if not cur:
                cur_start[0] = i
            cur.append(line.strip())
    flush()
    return d


# ---------------------------------------------------------------- shared helpers

def canon_unit(u):
    u = re.sub(r"[\s.-]", "", (u or "").lower())
    if u in ("percent", "percent"):
        return "%"
    if u.endswith("s") and u not in ("pax",):
        u = u[:-1]
    return u


def canon_num(n):
    n = n.lower().replace("h", ".").replace(":", ".")
    if re.match(r"^\d{1,3}(?:,\d{3})+(?:\.\d+)?$", n):
        n = n.replace(",", "")
    elif re.match(r"^\d+,\d{1,2}$", n):
        n = n.replace(",", ".")
    elif re.match(r"^[1-9]\d{0,2}(?:\.\d{3})+$", n):
        n = n.replace(".", "")
    if "." in n:
        n = n.rstrip("0").rstrip(".")
    return n


def canon_number(tok):
    pre = tok.group("pre") or ""
    suf = (tok.group("suf") or "").strip()
    cur = CUR_CANON.get((pre or suf).lower(), "")
    unit = canon_unit(tok.group("unit"))
    if tok.group("pct"):
        unit = "%"
    return (cur, canon_num(tok.group("num")), unit)


def same_value(a, b):
    return a[0] == b[0] and a[1] == b[1] and (a[2] == b[2] or not a[2] or not b[2])


def mask_for_numbers(line):
    line = MD_LINK_RE.sub(lambda m: m.group(1), line)
    line = URL_RE.sub(lambda m: " " * len(m.group()), line)
    line = EMAIL_RE.sub(lambda m: " " * len(m.group()), line)
    return line


def find_phones(line):
    res = []
    t = mask_for_numbers(line)
    for m in PHONE_RE.finditer(t):
        raw = m.group().strip()
        digits = re.sub(r"\D", "", raw)
        if not (7 <= len(digits) <= 12):
            continue
        ok = raw.startswith(("+", "(")) or digits.startswith("0") or digits.startswith(("1800", "1300", "1700", "800"))
        if not ok and len(digits) == 8 and digits[0] in "3689":
            ok = True
        if not ok:
            continue
        g = re.findall(r"\d+", raw)
        if len(g) == 2 and re.search(r"\d-\d", raw) and len(g[0]) == 4 and len(g[1]) == 4 and g[0] < g[1]:
            continue
        if re.search(r"(?:RM|S\$|\$|SGD|MYR|USD)\s?$", t[max(0, m.start() - 4):m.start()]):
            continue
        res.append((raw, digits, m.start(), m.end()))
    return res


class Result(object):
    def __init__(self, sid, title):
        self.sid = sid
        self.title = title
        self.checks = []
        self.info = []

    def check(self, msg):
        self.checks.append(msg)

    def note(self, msg):
        self.info.append(msg)


def group_lines(items):
    """items: list of (key, text) -> collapsed lines 'text (xN)'."""
    c = OrderedDict()
    for k in items:
        c[k] = c.get(k, 0) + 1
    return ["%s%s" % (k, " (x%d)" % n if n > 1 else "") for k, n in c.items()]


# ---------------------------------------------------------------- paragraph alignment (shared by 1 and 8)

def align_paragraphs(po, pc):
    """Returns best[i] = (j, ratio) for each original paragraph and best_c[j] likewise for corrected."""
    sets_o = [set(re.findall(r"\w+", t.lower())) for _, t in po]
    sets_c = [set(re.findall(r"\w+", t.lower())) for _, t in pc]

    def best_for(sa, ta, sets_b, texts_b):
        scored = []
        for j, sb in enumerate(sets_b):
            if not sa and not sb:
                inter = 1.0
            else:
                inter = len(sa & sb) / float(len(sa | sb) or 1)
            scored.append((inter, j))
        scored.sort(reverse=True)
        best = (-1, 0.0)
        for inter, j in scored[:4]:
            r = difflib.SequenceMatcher(None, ta, texts_b[j], autojunk=False).ratio()
            if r > best[1]:
                best = (j, r)
        return best

    texts_o = [t for _, t in po]
    texts_c = [t for _, t in pc]
    best_o = [best_for(sets_o[i], texts_o[i], sets_c, texts_c) for i in range(len(po))]
    best_c = [best_for(sets_c[j], texts_c[j], sets_o, texts_o) for j in range(len(pc))]
    return best_o, best_c


# ---------------------------------------------------------------- 1. numbers

def number_tokens(doc):
    toks = []
    doc.orphans = []
    spans = [st for st, _ in doc.paras]
    lines = list(doc.body_lines) + list(doc.title) + list(doc.meta) + list(doc.h1)
    seen = set()
    for ln, line in sorted(lines, key=lambda x: x[0]):
        if (ln, line) in seen:
            continue
        seen.add((ln, line))
        pi = 0
        for k, st in enumerate(spans):
            if st <= ln:
                pi = k
            else:
                break
        t = COUNTER_RE.sub(lambda m: " " * len(m.group()), mask_for_numbers(line))
        for ph in find_phones(line):
            t = t[:ph[2]] + " " * (ph[3] - ph[2]) + t[ph[3]:]
        taken = []
        for m in NUM_RE.finditer(t):
            taken.append(m.span())
            toks.append({"raw": re.sub(r"\s+", " ", m.group().strip()), "canon": canon_number(m),
                         "line": ln, "loc": loc(doc, ln), "para": pi})
        for m in WORD_NUM_RE.finditer(t):
            if any(m.start() < e and m.end() > s0 for s0, e in taken):
                continue
            taken.append(m.span())
            toks.append({"raw": re.sub(r"\s+", " ", m.group().strip()),
                         "canon": ("", str(parse_number_words(m.group("word"))), canon_unit(m.group("unit"))),
                         "line": ln, "loc": loc(doc, ln), "para": pi})
        # number words with no unit next to them (kept aside: they excuse a numeral of the same value)
        for m in BARE_WORD_RE.finditer(t):
            if any(m.start() < e and m.end() > s0 for s0, e in taken):
                continue
            doc.orphans.append({"raw": m.group().strip(), "value": str(parse_number_words(m.group("word"))),
                                "loc": loc(doc, ln), "para": pi})
    return toks


def counters(doc):
    out = []
    for ln, line in list(doc.title) + list(doc.meta) + doc.body_lines + doc.h1:
        out.extend(int(x) for x in COUNTER_RE.findall(line))
    return out


def check_numbers(do, dc, al_o):
    r = Result(1, "Numbers")
    to, tc = number_tokens(do), number_tokens(dc)
    used = set()
    fmt = []
    # local pass: inside the same paragraph first (Word: same paragraph number; text: aligned paragraphs)
    word_mode = do.linemap is not None and dc.linemap is not None

    def okey(t):
        if word_mode:
            return t["loc"]
        j, ratio = al_o[t["para"]] if t["para"] < len(al_o) else (-1, 0.0)
        return ("P", j) if ratio >= 0.3 else None

    def ckey(t):
        return t["loc"] if word_mode else ("P", t["para"])

    go, gc = OrderedDict(), OrderedDict()
    for t in to:
        go.setdefault(okey(t), []).append(t)
    for w in do.orphans:
        go.setdefault(okey(w), [])
    for t in tc:
        gc.setdefault(ckey(t), []).append(t)
    rem_pool, add_pool = [], []
    for key, lo in go.items():
        lc = list(gc.get(key, [])) if key is not None else []
        ro = []
        for t in lo:
            hit = next((c for c in lc if c["raw"] == t["raw"]), None)
            if hit is not None:
                lc.remove(hit)
            else:
                ro.append(t)
        for exact in (True, False):
            for t in list(ro):
                hit = next((c for c in lc if (c["canon"] == t["canon"] if exact else same_value(c["canon"], t["canon"]))), None)
                if hit is not None:
                    lc.remove(hit)
                    ro.remove(t)
                    fmt.append('"%s" (%s) -> "%s" (%s)' % (t["raw"], t["loc"], hit["raw"], hit["loc"]))
        # a numeral that replaces a number word of the same value (and the reverse) is a format change
        orph_o = [w for w in do.orphans if okey(w) == key]
        orph_c = [w for w in dc.orphans if ckey(w) == key] if key is not None else []
        for a in list(lc):
            w = next((w for w in orph_o if w["value"] == a["canon"][1]), None)
            if w is not None:
                orph_o.remove(w)
                lc.remove(a)
                fmt.append('"%s" (%s) -> "%s" (%s)' % (w["raw"], w["loc"], a["raw"], a["loc"]))
        for t in list(ro):
            w = next((w for w in orph_c if w["value"] == t["canon"][1]), None)
            if w is not None:
                orph_c.remove(w)
                ro.remove(t)
                fmt.append('"%s" (%s) -> "%s" (%s)' % (t["raw"], t["loc"], w["raw"], w["loc"]))
        rem_pool.extend(ro)
        add_pool.extend(lc)
    for key, lc in gc.items():
        if key not in go:
            add_pool.extend(lc)
    byo, byc = {}, {}
    for t in rem_pool:
        byo.setdefault(t["raw"], []).append(t)
    for t in add_pool:
        byc.setdefault(t["raw"], []).append(t)
    removed, added = [], []
    for raw, lst in byo.items():
        extra = len(lst) - len(byc.get(raw, []))
        if extra > 0:
            removed.extend(lst[-extra:])
    for raw, lst in byc.items():
        extra = len(lst) - len(byo.get(raw, []))
        if extra > 0:
            added.extend(lst[-extra:])
    # same value on both sides: format only (leftovers from other paragraphs)
    left = []
    for rt in removed:
        best_j = al_o[rt["para"]][0] if rt["para"] < len(al_o) else -1
        cands = [a for a in added if id(a) not in used and same_value(a["canon"], rt["canon"])]
        cands.sort(key=lambda a: (a["para"] != best_j, abs(a["line"] - rt["line"])))
        if cands:
            used.add(id(cands[0]))
            fmt.append('"%s" (%s) -> "%s" (%s)' % (rt["raw"], rt["loc"], cands[0]["raw"], cands[0]["loc"]))
        else:
            left.append(rt)
    if fmt:
        r.note("number format only, same value (%d): %s%s" % (len(fmt), "; ".join(fmt[:8]), "; ..." if len(fmt) > 8 else ""))
    entries = OrderedDict()   # (kind, text) -> [places]
    for rt in left:
        best_j = al_o[rt["para"]][0] if rt["para"] < len(al_o) else -1
        cands = [a for a in added if id(a) not in used and a["para"] == best_j]
        if not cands:
            cands = [a for a in added if id(a) not in used and abs(a["line"] - rt["line"]) <= 1]
        if cands:
            pick = cands[0]
            used.add(id(pick))
            place = rt["loc"] if rt["loc"] == pick["loc"] else "%s to %s" % (rt["loc"], pick["loc"])
            entries.setdefault('number changed: "%s" became "%s"' % (rt["raw"], pick["raw"]), []).append(place)
        else:
            entries.setdefault('number removed: "%s"' % rt["raw"], []).append(rt["loc"])
    for a in added:
        if id(a) not in used:
            entries.setdefault('number added: "%s"' % a["raw"], []).append(a["loc"])
    for text, places in entries.items():
        c = OrderedDict()
        for pl in places:
            c[pl] = c.get(pl, 0) + 1
        r.check("%s (%s)" % (text, ", ".join("%s%s" % (pl, " x%d" % n if n > 1 else "") for pl, n in c.items())))
    co, cc = counters(do), counters(dc)
    if co != cc:
        r.note("character-count note changed: %s -> %s (a counter, not content)" % (co, cc))
    return r


# ---------------------------------------------------------------- 2. phones, emails, bare URLs

def contact_items(doc):
    phones, emails, urls = [], [], []
    for ln, raw in enumerate(doc.lines, 1):
        spans = []
        for m in MD_LINK_RE.finditer(raw):
            spans.append(m.span(2))
        for m in HTML_LINK_RE.finditer(raw):
            spans.append(m.span(1))
        for m in URL_RE.finditer(raw):
            if any(s <= m.start() < e for s, e in spans):
                continue
            urls.append((m.group().rstrip(".,;:!?)"), loc(doc, ln)))
        for m in EMAIL_RE.finditer(raw):
            emails.append((m.group().rstrip(".,"), loc(doc, ln)))
        scrub = raw
        for m in MD_LINK_RE.finditer(raw):
            scrub = scrub.replace(m.group(2), " " * len(m.group(2)))
        for raw_ph, digits, s, e in find_phones(scrub):
            phones.append((raw_ph, loc(doc, ln), digits))
    return phones, emails, urls


def multiset_diff(items_o, items_c, label, skip_added=()):
    """items: list of (text, place[, digits]). Returns CHECK lines."""
    co = Counter(i[0] for i in items_o)
    cc = Counter(i[0] for i in items_c)
    lo, lc = {}, {}
    for i in items_o:
        lo.setdefault(i[0], i)
    for i in items_c:
        lc.setdefault(i[0], i)
    out = []
    rem = [k for k in co if co[k] > cc.get(k, 0)]
    add = [k for k in cc if cc[k] > co.get(k, 0) and k not in skip_added]
    paired = set()
    left = []
    for k in rem:
        k_digits = re.sub(r"\D", "", k)
        for a in add:
            if a in paired:
                continue
            if label == "phone number" and re.sub(r"\D", "", a) == k_digits and k_digits:
                out.append('%s changed (format only, same digits): "%s" (%s) became "%s" (%s)' % (label, k, lo[k][1], a, lc[a][1]))
                paired.add(a)
                break
        else:
            left.append(k)
    rest_add = [a for a in add if a not in paired]
    if len(left) == 1 and len(rest_add) == 1:
        k, a = left[0], rest_add[0]
        out.append('%s changed: "%s" (%s) became "%s" (%s)' % (label, k, lo[k][1], a, lc[a][1]))
        return out
    for k in left:
        n = co[k] - cc.get(k, 0)
        out.append('%s removed: "%s" (%s)%s' % (label, k, lo[k][1], " x%d" % n if n > 1 else ""))
    for a in rest_add:
        n = cc[a] - co.get(a, 0)
        out.append('%s added: "%s" (%s)%s' % (label, a, lc[a][1], " x%d" % n if n > 1 else ""))
    return out


def check_contacts(do, dc, skip_added=()):
    r = Result(2, "Phone numbers, emails and bare URLs")
    po, eo, uo = contact_items(do)
    pc, ec, uc = contact_items(dc)
    for msg in multiset_diff(po, pc, "phone number"):
        r.check(msg)
    for msg in multiset_diff(eo, ec, "email address"):
        r.check(msg)
    for msg in multiset_diff(uo, uc, "URL", skip_added):
        r.check(msg)
    return r


# ---------------------------------------------------------------- 3. links

def link_list(doc):
    """(target, anchor, place) for markdown links, HTML <a> tags and Word hyperlinks."""
    links = []
    for ln, raw in enumerate(doc.lines, 1):
        for m in MD_LINK_RE.finditer(raw):
            links.append((m.group(2).strip().rstrip(".,;:!?"), clean_emph(m.group(1)), loc(doc, ln)))
    full = "\n".join(doc.lines)
    for m in HTML_LINK_RE.finditer(full):
        ln = full.count("\n", 0, m.start()) + 1
        links.append((m.group(1).strip(), re.sub(r"\s+", " ", TAG_STRIP_RE.sub("", m.group(2))).strip(), loc(doc, ln)))
    for url, text, idx in doc.xlinks:
        links.append((url, text, "p%s" % idx))
    return links


def check_links(do, dc):
    r = Result(3, "Links")
    lo, lc = link_list(do), link_list(dc)
    r.note("links in original: %d, in corrected: %d" % (len(lo), len(lc)))
    to, tc = {}, {}
    for t, a, ln in lo:
        to.setdefault(t, []).append((a, ln))
    for t, a, ln in lc:
        tc.setdefault(t, []).append((a, ln))
    gone, new = [], []
    for t, items in to.items():
        have = tc.get(t, [])
        if len(have) < len(items):
            for a, ln in items[len(have):]:
                gone.append((t, a, ln))
        for (a1, l1), (a2, l2) in zip(items, have):
            if a1 != a2:
                r.note('link text changed (%s): "%s" (%s) became "%s" (%s)' % (t, a1, l1, a2, l2))
    for t, items in tc.items():
        have = to.get(t, [])
        if len(items) > len(have):
            for a, ln in items[len(have):]:
                new.append((t, a, ln))
    disappeared = set()
    for t, a, ln in gone:
        match = None
        for n in new:
            if n[1] == a:
                match = n
                break
        if match:
            new.remove(match)
            r.check('link target changed: "%s" (%s): %s became %s' % (a, ln, t, match[0]))
        else:
            r.check('link disappeared: "%s" -> %s (%s)' % (a, t, ln))
        disappeared.add(t)
    for t, a, ln in new:
        r.check('link added: "%s" -> %s (%s)' % (a, t, ln))
    return r, disappeared


# ---------------------------------------------------------------- 4. headings

def check_headings(do, dc):
    r = Result(4, "Headings")
    ho, hc = do.headings, dc.headings
    norm = lambda s: re.sub(r"\W+", " ", s.lower()).strip()
    keys_o = [norm(h[1]) + "|%d" % h[0] for h in ho]
    keys_c = [norm(h[1]) + "|%d" % h[0] for h in hc]
    sm = difflib.SequenceMatcher(None, [norm(h[1]) for h in ho], [norm(h[1]) for h in hc], autojunk=False)
    pairs = []
    unmatched_o, unmatched_c = [], []
    pos_o = pos_c = 0
    blocks = sm.get_matching_blocks()
    for a, b, size in blocks:
        gap_o = list(range(pos_o, a))
        gap_c = list(range(pos_c, b))
        if len(gap_o) == len(gap_c):
            pairs.extend(zip(gap_o, gap_c))
        else:
            avail = list(gap_c)
            for i in gap_o:
                best, bj = 0.0, None
                for j in avail:
                    rr = difflib.SequenceMatcher(None, norm(ho[i][1]), norm(hc[j][1])).ratio()
                    if rr > best:
                        best, bj = rr, j
                if bj is not None and best >= 0.5:
                    pairs.append((i, bj))
                    avail.remove(bj)
                else:
                    unmatched_o.append(i)
            unmatched_c.extend(avail)
        for k in range(size):
            pairs.append((a + k, b + k))
        pos_o, pos_c = a + size, b + size
    for i, j in pairs:
        lo_, to_, lno = ho[i]
        lc_, tc_, lnc = hc[j]
        if lo_ != lc_:
            r.check('heading re-levelled: H%d "%s" (%s) became H%d "%s" (%s)' % (lo_, to_, loc(do, lno), lc_, tc_, loc(dc, lnc)))
        elif to_ != tc_:
            r.note('heading reworded (H%d): "%s" (%s) became "%s" (%s)' % (lo_, to_, loc(do, lno), tc_, loc(dc, lnc)))
    for i in sorted(unmatched_o):
        r.check('heading removed: H%d "%s" (%s)' % (ho[i][0], ho[i][1], loc(do, ho[i][2])))
    for j in sorted(unmatched_c):
        r.check('heading added: H%d "%s" (%s)' % (hc[j][0], hc[j][1], loc(dc, hc[j][2])))
    if [h[0] for h in ho] != [h[0] for h in hc] and not r.checks:
        r.check("heading levels changed order or count")
    return r


# ---------------------------------------------------------------- 5. protected lines

def check_protected(do, dc):
    r = Result(5, "Protected lines (slug, URL, canonical, keywords)")
    bo, bc = {}, {}
    for lab, val, ln in do.protected:
        bo.setdefault(lab, []).append((val, ln))
    for lab, val, ln in dc.protected:
        bc.setdefault(lab, []).append((val, ln))
    for lab in list(bo) + [k for k in bc if k not in bo]:
        a, b = bo.get(lab, []), bc.get(lab, [])
        for idx in range(max(len(a), len(b))):
            if idx >= len(b):
                r.check('%s line removed: "%s" (%s)' % (lab, a[idx][0], loc(do, a[idx][1])))
            elif idx >= len(a):
                r.check('%s line added: "%s" (%s)' % (lab, b[idx][0], loc(dc, b[idx][1])))
            elif a[idx][0] != b[idx][0]:
                r.check('%s line changed: "%s" (%s) became "%s" (%s)' % (lab, a[idx][0], loc(do, a[idx][1]), b[idx][0], loc(dc, b[idx][1])))
    return r


# ---------------------------------------------------------------- 6. keywords

def keywords_from_labels(doc):
    kws = []
    for lab, val, ln in doc.protected:
        if lab not in KEYWORD_LABELS:
            continue
        val = re.sub(r"\([^)]*\)|\[[^\]]*\]", " ", val)
        for part in re.split(r"[;|,·•]", val):
            p = re.sub(r"\s+", " ", part).strip(" -*_\"'")
            if p and len(p.split()) <= 8 and p.lower() not in [k.lower() for k in kws]:
                kws.append(p)
    return kws


def zone_texts(doc):
    body = " ".join(t for _, t in doc.body_lines)
    ws = body.split()
    return OrderedDict([
        ("title", " \n".join(t for _, t in doc.title)),
        ("meta description", " \n".join(t for _, t in doc.meta)),
        ("H1", " \n".join(t for _, t in doc.h1)),
        ("first 100 words", " ".join(ws[:100])),
        ("rest of body", " ".join(ws[100:])),
    ])


def kw_patterns(phrase):
    ws = [re.escape(w) for w in phrase.split()]
    exact = re.compile(r"(?<![\w])" + r"\s+".join(ws) + r"(?![\w])", re.I)
    sep = r"(?:[\s,;:.\-/()|]+(?:(?:in|at|of|the|for|near)\b[\s,;:.\-/()|]*)*)"
    natural = re.compile(r"(?<![\w])" + sep.join(ws) + r"(?![\w])", re.I)
    return exact, natural


def check_keywords(do, dc, given):
    r = Result(6, "Keywords")
    kws = list(given) if given else keywords_from_labels(do)
    if not kws:
        r.note("no keywords given and none found on keyword label lines")
        return r
    zo, zc = zone_texts(do), zone_texts(dc)
    for kw in kws:
        exact, natural = kw_patterns(kw)
        drops = []
        natural_notes = []
        for zone in zo:
            e_o = len(exact.findall(zo[zone]))
            n_o = len(natural.findall(zo[zone]))
            e_c = len(exact.findall(zc[zone]))
            n_c = len(natural.findall(zc[zone]))
            if n_c < n_o:
                drops.append("%s %d -> %d" % (zone, n_o, n_c))
            if n_c > e_c and e_c < e_o and n_c >= n_o:
                natural_notes.append("%s: %d exact, %d natural form" % (zone, e_c, n_c - e_c))
        if drops:
            r.check('keyword "%s" count dropped: %s' % (kw, "; ".join(drops)))
        if natural_notes:
            r.note('keyword "%s" in corrected copy: %s' % (kw, "; ".join(natural_notes)))
    return r


# ---------------------------------------------------------------- 7. names

WORD_RE = re.compile(r"[A-Za-z][A-Za-z'’-]*")


def cap_words(doc):
    """capitalised words that are not sentence-initial, in running text. word -> first line."""
    found = OrderedDict()
    for ln, line in doc.prose:
        line = mask_for_numbers(line)
        prev_end = None
        for m in WORD_RE.finditer(line):
            w = m.group().replace("’", "'")
            gap = line[prev_end:m.start()] if prev_end is not None else None
            init = prev_end is None or bool(re.search(r"[.!?:|…]", gap)) or bool(re.search(r"\s[-–—]\s", gap))
            prev_end = m.end()
            if init:
                continue
            w = re.sub(r"'[sS]$", "", w)
            if len(w) < 2 or not w[0].isupper() or w == "I":
                continue
            found.setdefault(w, ln)
    return found


def lower_vocab(doc):
    v = set()
    for _, line in doc.prose:
        for m in WORD_RE.finditer(line):
            v.add(re.sub(r"'[sS]$", "", m.group().lower().replace("’", "'")))
    for _, t, _ in [(0, h[1], 0) for h in doc.headings]:
        for m in WORD_RE.finditer(t):
            v.add(re.sub(r"'[sS]$", "", m.group().lower()))
    return v


def brand_pattern(brand):
    chars = [re.escape(c) for c in re.sub(r"[\s\-]+", "", brand)]
    return re.compile(r"(?<![A-Za-z0-9])" + r"[ \-]?".join(chars) + r"(?![A-Za-z0-9])", re.I)


def check_names(do, dc, brands):
    r = Result(7, "Names")
    co, cc = cap_words(do), cap_words(dc)
    vo, vc = lower_vocab(do), lower_vocab(dc)
    recased = []
    for w, ln in co.items():
        if w in cc:
            continue
        if w.lower() in vc:
            recased.append(w)
        else:
            r.check('name or capitalised word missing from the corrected copy: "%s" (%s)' % (w, loc(do, ln)))
    for w, ln in cc.items():
        if w in co:
            continue
        if w.lower() in vo:
            recased.append(w)
        else:
            r.check('new name or capitalised word in the corrected copy: "%s" (%s)' % (w, loc(dc, ln)))
    if recased:
        shown = sorted(set(recased))
        r.note("capitalisation changed on %d word(s): %s%s" % (len(shown), ", ".join(shown[:12]), ", ..." if len(shown) > 12 else ""))
    for brand in brands or []:
        pat = brand_pattern(brand)
        bad = OrderedDict()
        for ln, raw in enumerate(dc.lines, 1):
            if PROTECTED_RE.match(raw):
                continue
            scrub = URL_RE.sub(lambda m: " " * len(m.group()), EMAIL_RE.sub(lambda m: " " * len(m.group()), raw))
            for m in pat.finditer(scrub):
                if m.group() != brand:
                    bad.setdefault(m.group(), []).append(ln)
        for form, lns in bad.items():
            r.check('brand name not spelt as "%s": "%s" %d time(s) (%s)' % (brand, form, len(lns), ", ".join(loc(dc, x) for x in lns[:6])))
    return r


# ---------------------------------------------------------------- 8. length and paragraph cover

def check_length(do, dc, best_o, best_c):
    r = Result(8, "Length and paragraph cover")
    wo = sum(len(t.split()) for _, t in do.prose) + sum(len(t.split()) for _, t in do.h1) + sum(len(t.split()) for _, t in do.title) + sum(len(t.split()) for _, t in do.meta)
    wc = sum(len(t.split()) for _, t in dc.prose) + sum(len(t.split()) for _, t in dc.h1) + sum(len(t.split()) for _, t in dc.title) + sum(len(t.split()) for _, t in dc.meta)
    pct = (wc - wo) * 100.0 / wo if wo else 0.0
    msg = "word count %d -> %d (%+.1f%%)" % (wo, wc, pct)
    if abs(pct) > 10:
        r.check(msg + ": more than 10 per cent change")
    else:
        r.note(msg)
    for i, (ln, text) in enumerate(do.paras):
        if len(text.split()) < 8:
            continue
        j, ratio = best_o[i]
        if ratio < 0.45:
            r.check('paragraph may have been dropped or replaced (%s): "%s"' % (loc(do, ln), short(text)))
    for j, (ln, text) in enumerate(dc.paras):
        if len(text.split()) < 8:
            continue
        i, ratio = best_c[j]
        if ratio < 0.45:
            r.check('new paragraph (%s): proofreading must not add content: "%s"' % (loc(dc, ln), short(text)))
    return r


# ---------------------------------------------------------------- 9. leftovers

def check_leftovers(dc):
    r = Result(9, "Leftovers in the corrected copy")
    pats = [("em dash", re.compile("[—―]")),
            ("spaced en dash", re.compile(r"\s–\s")),
            ("curly quote", re.compile("[‘’“”]")),
            ("emoji", EMOJI_RE)]
    for name, rx in pats:
        lns = []
        for ln, raw in enumerate(dc.lines, 1):
            raw = URL_RE.sub("", raw)
            n = len(rx.findall(raw))
            lns.extend([ln] * n)
        if lns:
            where = ", ".join(loc(dc, x) for x in sorted(set(lns))[:6])
            r.check("%d %s%s left in the corrected copy (%s)" % (len(lns), name, "" if len(lns) == 1 else "s", where))
    return r


# ---------------------------------------------------------------- driver

def verify(orig_text, corr_text, keywords=None, brands=None, orig_map=None, corr_map=None,
           orig_links=None, corr_links=None):
    do, dc = parse(orig_text, orig_map, orig_links), parse(corr_text, corr_map, corr_links)
    best_o, best_c = align_paragraphs(do.paras, dc.paras)
    links_result, disappeared = check_links(do, dc)
    results = [
        check_numbers(do, dc, best_o),
        check_contacts(do, dc, disappeared),
        links_result,
        check_headings(do, dc),
        check_protected(do, dc),
        check_keywords(do, dc, keywords),
        check_names(do, dc, brands),
        check_length(do, dc, best_o, best_c),
        check_leftovers(dc),
    ]
    return results


def main():
    ap = argparse.ArgumentParser(description="Compare original and corrected copy for accidental changes.")
    ap.add_argument("original")
    ap.add_argument("corrected")
    ap.add_argument("--keyword", action="append", default=[], metavar="PHRASE")
    ap.add_argument("--brand", action="append", default=[], metavar="NAME")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    try:
        orig, omap, olinks = read_text(args.original)
        corr, cmap, clinks = read_text(args.corrected)
    except Exception as exc:
        if args.original.lower().endswith(".docx") or args.corrected.lower().endswith(".docx"):
            print("Could not read the .docx file here. Please give a text or markdown export (.md or .txt) of both copies.")
        else:
            print("Could not read the files: %s" % exc)
        return 0
    results = verify(orig, corr, args.keyword or None, args.brand or None, omap, cmap, olinks, clinks)
    n = sum(len(r.checks) for r in results)
    if args.json:
        data = {"original": args.original, "corrected": args.corrected,
                "sections": [{"id": r.sid, "title": r.title, "status": "CHECK" if r.checks else "OK",
                              "checks": r.checks, "info": r.info} for r in results],
                "fidelity_items": n}
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return 0
    print("verify_changes: %s -> %s" % (args.original, args.corrected))
    for r in results:
        status = "OK" if not r.checks else "%d CHECK" % len(r.checks)
        print("\n== %d. %s: %s" % (r.sid, r.title, status))
        for c in r.checks:
            print("   CHECK %s" % c)
        for i in r.info:
            print("   info  %s" % i)
    print("\nFIDELITY: %d items to explain" % n)
    return 0


if __name__ == "__main__":
    sys.exit(main())
