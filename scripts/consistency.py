#!/usr/bin/env python3
"""consistency.py - finds things written several ways across one document.

Usage:
    consistency.py FILE [--brand NAME ...] [--ignore TERM ...] [--json]

Catches the slips a reader notices in a long draft: a brand spelt three ways, times, money, dates,
percentages and phone numbers in mixed styles, "email" and "e-mail", "Play Lab" and "Play lab",
near-identical names, UK spelling doublets, and bullet lists where some items end with a full stop.
Each finding lists every form with its count and the line of its first use.

Works on .md, .txt and .html (a .docx is read through docx_extract if it is available).
Python 3.9+, standard library only. Always exits 0.

Import use:
    from consistency import find_inconsistencies
    hits = find_inconsistencies(text, brands=["BinaHaus Renovation"], ignore=["Tampines"])
Each hit is a dict: line, excerpt, id, severity, message, suggestion.
"""
import argparse
import difflib
import json
import os
import re
import sys

# ---------------------------------------------------------------- input prep

URL_RE = re.compile(r"(?:https?://|www\.)[^\s)>\]]+", re.I)
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
CODE_SPAN_RE = re.compile(r"`[^`\n]*`")
MD_LINK_TARGET_RE = re.compile(r"(?<=\])\([^)\n]*\)")
HTML_TAG_RE = re.compile(r"</?[A-Za-z][^>\n]*>|<!--.*?-->")

SKIP_LABEL_RE = re.compile(
    r"^\s*(?:[-*]\s*)?(?:url\s*slug|slug|url|permalink|canonical(?:\s*url)?|"
    r"(?:focus(?:ed)?|primary|secondary|supporting|target)\s*keywords?|focus\s*keyphrase|keywords?|"
    r"primary|secondary|word count|author|schema)\s*:", re.I)
SKIP_BRACKET_RE = re.compile(r"^\s*\[(?:layout|dev note|note|image)\s*:", re.I)
TAG_RE = re.compile(r"^\s*\[([A-Z][A-Z0-9 /_.+-]{0,30})\](?!\()\s*")
NOCASE_TAG_RE = re.compile(r"^(?:H[1-6]|TITLE|META TITLE|SEO TITLE|CTA|BUTTON|NAV|HERO|HEADING|LABEL)\b")
NOCASE_LABEL_RE = re.compile(
    r"^\s*(?:[-*]\s*)?(?:seo title|title tag|meta title|page title|title|h[1-6]|alt(?: text)?|cta|button|"
    r"caption|label|heading|subheading)\s*:\s*(.*)$", re.I)
BODY_LABEL_RE = re.compile(r"^\s*(?:[-*]\s*)?(?:meta description|meta desc|description)\s*:\s*(.*)$", re.I)
LIST_RE = re.compile(r"^(\s*)(?:[-*+]|\d+[.)])\s+(.*)$")
HEAD_RE = re.compile(r"^\s*#{1,6}\s+(.*)$")
RULE_RE = re.compile(r"^\s*(?:-{3,}|\*{3,}|_{3,})\s*$")
TABLE_SEP_RE = re.compile(r"^\s*\|?[\s:|-]+\|[\s:|-]*$")

SMALL = {"a", "an", "the", "of", "in", "on", "to", "for", "and", "or", "at", "by", "vs", "with", "from",
         "as", "is", "our", "your", "we", "you", "i", "are", "it", "its", "their", "my", "this", "that",
         "be", "us", "but", "if", "so", "not", "no", "can", "will"}


def blank(m):
    return " " * len(m.group())


def mask_line(line):
    line = CODE_SPAN_RE.sub(blank, line)
    line = MD_LINK_TARGET_RE.sub(blank, line)
    line = URL_RE.sub(blank, line)
    line = EMAIL_RE.sub(blank, line)
    line = HTML_TAG_RE.sub(blank, line)
    line = line.replace("**", "  ").replace("__", "  ").replace("*", " ")
    line = line.replace("[", " ").replace("]", " ")
    return line.replace(" ", " ").replace("’", "'").replace("‘", "'")


class Line(object):
    def __init__(self, no, kind, text="", indent=None):
        self.no = no
        self.kind = kind        # blank, skip, body, nocase
        self.text = text
        self.indent = indent    # list indent when the line is a list item
        self.ev = True          # True when capitals here count as evidence (running body text)


def title_like(text):
    t = text.strip()
    if not t or re.search(r"[.!?]\s*$", t):
        return False
    words = re.findall(r"[A-Za-z][A-Za-z'-]*", t)
    big = [w for w in words if w.lower() not in SMALL and len(w) > 1]
    if len(words) >= 2 and len(big) >= 2 and all(w[0].isupper() for w in big):
        return True
    return False


def prepare(text):
    raw_lines = text.splitlines()
    out = []
    in_fence = False
    in_front = False
    in_script = False
    for i, raw in enumerate(raw_lines, 1):
        s = raw.strip()
        if i == 1 and s == "---":
            in_front = True
            out.append(Line(i, "skip"))
            continue
        if in_front:
            if s == "---":
                in_front = False
            out.append(Line(i, "skip"))
            continue
        if s.startswith("```") or s.startswith("~~~"):
            in_fence = not in_fence
            out.append(Line(i, "skip"))
            continue
        if in_fence:
            out.append(Line(i, "skip"))
            continue
        low = s.lower()
        if re.match(r"<(?:script|style)\b", low) and not re.search(r"</(?:script|style)>", low):
            in_script = True
            out.append(Line(i, "skip"))
            continue
        if in_script:
            if re.search(r"</(?:script|style)>", low):
                in_script = False
            out.append(Line(i, "skip"))
            continue
        if not s:
            out.append(Line(i, "blank"))
            continue
        if SKIP_BRACKET_RE.match(raw) or RULE_RE.match(raw):
            out.append(Line(i, "skip"))
            continue
        kind = "body"
        tagged = False
        tag_ev = True
        m = TAG_RE.match(raw)
        if m:
            tagged = True
            if NOCASE_TAG_RE.match(m.group(1)):
                kind = "nocase"
            if not re.match(r"^(?:P\d*|BODY|TEXT|LI|BULLET|PARA)$", m.group(1).strip()):
                tag_ev = False
            raw = raw[m.end():]
        line = mask_line(raw)
        if not line.strip():
            out.append(Line(i, "skip"))
            continue
        if SKIP_LABEL_RE.match(line):
            out.append(Line(i, "skip"))
            continue
        if TABLE_SEP_RE.match(line) and "|" in line:
            out.append(Line(i, "skip"))
            continue
        indent = None
        m = NOCASE_LABEL_RE.match(line)
        if m:
            out.append(Line(i, "nocase", m.group(1).strip()))
            continue
        m = BODY_LABEL_RE.match(line)
        if m:
            ln_ = Line(i, kind, m.group(1).strip())
            ln_.ev = False
            out.append(ln_)
            continue
        m = HEAD_RE.match(line)
        if m:
            out.append(Line(i, "nocase", m.group(1).strip()))
            continue
        m = None if tagged else LIST_RE.match(line)
        if m:
            indent = len(m.group(1).replace("\t", "    "))
            line = m.group(2)
        elif line.lstrip().startswith("|"):
            is_header = False
            if i < len(raw_lines) and TABLE_SEP_RE.match(raw_lines[i]) and "|" in raw_lines[i]:
                is_header = True
            body = line.strip().strip("|")
            body = re.sub(r"\s*\|\s*", " | ", body).strip()
            out.append(Line(i, "nocase" if is_header else kind, body))
            continue
        elif line.lstrip().startswith(">"):
            line = line.lstrip()[1:]
        bold_only = bool(re.match(r"^\s*(?:\*\*|__)[^*_]+(?:\*\*|__)\s*$", raw))
        t = line.strip()
        if bold_only or title_like(t):
            kind = "nocase"
        ln_ = Line(i, kind, t, indent)
        ln_.ev = tag_ev
        out.append(ln_)
    return out


# ---------------------------------------------------------------- findings

SEV = {"must": 0, "should": 1, "flag": 2}


def ctx(text, start, end, pad=28):
    a = max(0, start - pad)
    b = min(len(text), end + pad)
    return ("..." if a > 0 else "") + text[a:b].strip() + ("..." if b < len(text) else "")


CLIENT = ", unless the client settings say otherwise"
CHECK_CLIENT = "Check which form the client uses and write it one way."


def times(n):
    return "once" if n == 1 else "%d times" % n


class Out(object):
    def __init__(self, ignore):
        self.items = []
        self.ignore = [t.lower() for t in (ignore or []) if t and t.strip()]

    def ignored(self, texts):
        for t in self.ignore:
            for x in texts:
                if t in x.lower():
                    return True
        return False

    def add(self, line, excerpt, fid, sev, msg, sug):
        self.items.append({"line": line, "excerpt": excerpt, "id": fid, "severity": sev,
                           "message": msg, "suggestion": sug})

    def forms(self, fid, sev, what, groups, conv, fixed_sug=None, majority_tail=""):
        """groups: key -> list of (line, pos, excerpt, text). Needs two or more keys."""
        if len(groups) < 2:
            return
        rows = []
        for key, occs in groups.items():
            occs = sorted(occs, key=lambda o: (o[0], o[1]))
            rows.append((key, occs))
        rows.sort(key=lambda r: (r[1][0][0], r[1][0][1]))
        if self.ignored([o[3] for _, occs in rows for o in occs]):
            return
        parts = []
        for idx, (key, occs) in enumerate(rows):
            n = len(occs)
            first = occs[0]
            if n == 1:
                parts.append('"%s" (once, L%d)' % (first[3], first[0]))
            else:
                parts.append('"%s" (%d times, first at L%d)' % (first[3], n, first[0]))
        counts = sorted([len(o) for _, o in rows], reverse=True)
        if fixed_sug:
            sug = fixed_sug
        elif counts[0] > counts[1]:
            best = max(rows, key=lambda r: len(r[1]))
            sug = ("Write it one way: the client's form if the settings give one, otherwise the most common form "
                   'here ("%s").' % best[1][0][3])
        else:
            sug = "Pick one form and use it everywhere. %s" % conv
        msg = "%s %d ways: %s." % (what, len(rows), ", ".join(parts))
        top = min((occs[0] for _, occs in rows), key=lambda o: (o[0], o[1]))
        self.add(top[0], top[2], fid, sev, msg, sug)


def occ(line, m, group=0):
    return (line.no, m.start(group), ctx(line.text, m.start(group), m.end(group)), m.group(group))


# ---------------------------------------------------------------- numbers: shared patterns

NUM = r"\d(?:[\d,]*\d)?(?:\.\d+)?"
MONTH = (r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|Aug(?:ust)?|"
         r"Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)(?![A-Za-z])")
FULL_MONTHS = {"january", "february", "march", "april", "may", "june", "july", "august", "september",
               "october", "november", "december"}

DMY_RE = re.compile(r"(?<![\w/.-])(\d{1,2})(st|nd|rd|th)?( of)?\s+(" + MONTH + r")(?:,?\s+(\d{4}))?")
MDY_RE = re.compile(r"(?<![\w])(" + MONTH + r")\s+(\d{1,2})(?:(st|nd|rd|th)\b,?|,)(?:\s+(\d{4}))?")
MDY_YEAR_RE = re.compile(r"(?<![\w])(" + MONTH + r")\s+(\d{1,2}),?\s+(\d{4})\b")
SLASH_RE = re.compile(r"(?<![\w/.-])\d{1,2}/\d{1,2}/(\d{4}|\d{2})(?![\w/])")
ISO_RE = re.compile(r"(?<![\w/.-])(?:19|20)\d\d-\d{2}-\d{2}(?![\w-])")
DOT_DATE_RE = re.compile(r"(?<![\w/.-])\d{1,2}\.\d{1,2}\.\d{4}(?![\w.])")
DASH_DATE_RE = re.compile(r"(?<![\w/.-])\d{1,2}-\d{1,2}-\d{4}(?![\w-])")

TIME12_RE = re.compile(r"(?<![\w:./,])(1[0-2]|0?[1-9])(?:([.:])([0-5]\d))?( ?)([AaPp]\.?[Mm]\.?)(?![A-Za-z])")
TIME24_A_RE = re.compile(r"(?<![\w:./,-])([01]?\d|2[0-3])([:.])([0-5]\d) ?(hrs|hours|h)(?![A-Za-z])", re.I)
TIME24_B_RE = re.compile(r"(?<![\w:./,-])((?:[01]\d|2[0-3])[0-5]\d) ?(hrs|hours)(?![A-Za-z])", re.I)
TIME24_C_RE = re.compile(r"(?<![\w:./,-])(0\d|1[3-9]|2[0-3]):([0-5]\d)(?![\d:])(?! ?[AaPp]\.?[Mm])")
TIME_H_RE = re.compile(r"(?<![\w:./,-])(\d{1,2})h([0-5]\d)(?![\w])")

CURRENCIES = [
    ("MYR", "pre", re.compile(r"(?<![A-Za-z])(RM|MYR)( ?)(" + NUM + r")")),
    ("MYR", "suf", re.compile(r"(?<![\w.,])(" + NUM + r")( ?)(RM|MYR)(?![A-Za-z])")),
    ("MYR", "word", re.compile(r"(?<![\w.,])(" + NUM + r")( )(ringgit)\b", re.I)),
    ("SGD", "pre", re.compile(r"(?<![A-Za-z])(S\$|SG\$|SGD)( ?)(" + NUM + r")")),
    ("SGD", "suf", re.compile(r"(?<![\w.,])(" + NUM + r")( ?)(SGD)(?![A-Za-z])")),
    ("USD", "pre", re.compile(r"(?<![A-Za-z])(US\$|USD)( ?)(" + NUM + r")")),
    ("USD", "suf", re.compile(r"(?<![\w.,])(" + NUM + r")( ?)(USD)(?![A-Za-z])")),
    ("$", "pre", re.compile(r"(?<![A-Za-z$])(\$)( ?)(" + NUM + r")")),
    ("$", "suf", re.compile(r"(?<![\w.,$])(" + NUM + r")( ?)(\$)")),
    ("$", "word", re.compile(r"(?<![\w.,])(" + NUM + r")( )(dollars?)\b", re.I)),
    ("VND", "pre", re.compile(r"(?<![A-Za-z])(VND|VNĐ)( ?)(" + NUM + r")")),
    ("VND", "suf", re.compile(r"(?<![\w])(" + NUM + r")( ?)(VND|VNĐ|₫|đồng|dong)(?![A-Za-z])", re.I)),
]
CUR_NAME = {"MYR": "Ringgit amounts are", "SGD": "Singapore dollar amounts are", "USD": "US dollar amounts are",
            "$": "Dollar amounts are", "VND": "Vietnamese dong amounts are"}
CUR_CONV = {"MYR": 'The usual web form is "RM350" (no space).', "SGD": 'The usual web form is "S$50" (no space).',
            "USD": 'The usual web form is "US$100" (no space).', "$": 'The usual web form is "$50" (no space).',
            "VND": 'The usual form is "350,000 VND" or "VND 350,000": pick one.'}

PERCENT_RE = re.compile(
    r"(?<![\w.,])(\d+(?:\.\d+)?|(?:one|two|three|four|five|six|seven|eight|nine|ten|fifteen|twenty|thirty|fifty|"
    r"hundred))( ?)(%|percent(?![a-z])|per cent(?![a-z])|per-cent(?![a-z])|pct(?![a-z]))", re.I)

PHONE_RE = re.compile(r"(?<![\w.,/#$-])(?:\+\d{1,3}[ -]?)?(?:\(\d{1,4}\)[ -]?)?\d{2,5}(?:[ -]\d{2,5}){0,3}(?![\w]|[.,]\d)")


def mask_span(text, start, end):
    return text[:start] + "§" * (end - start) + text[end:]


# ---------------------------------------------------------------- CONSIST-BRAND

def norm_alnum(s):
    return re.sub(r"[^a-z0-9]", "", s.lower())


TOKEN_RE = re.compile(r"[A-Za-z0-9]+(?:'[A-Za-z]+)*")


def tokens_of(text):
    return [(m.start(), m.end(), m.group()) for m in TOKEN_RE.finditer(text)]


def check_brand(out, lines, brands):
    for brand in brands:
        brand = brand.strip()
        words = TOKEN_RE.findall(brand)
        if not words:
            continue
        nb = norm_alnum(brand)
        nfirst = norm_alnum(words[0])
        first_exact = words[0]
        camel_first = bool(re.search(r"[a-z][A-Z]|\d", first_exact))
        wrong = {}
        right = {}
        for line in lines:
            if line.kind not in ("body", "nocase"):
                continue
            toks = tokens_of(line.text)
            used = []
            n_max = len(words) + 2
            # longest windows first so a full brand beats its first word alone
            for n in range(n_max, 0, -1):
                for i in range(0, len(toks) - n + 1):
                    seg = toks[i:i + n]
                    ok = True
                    for a, b in zip(seg, seg[1:]):
                        if not re.match(r"^[ \-‑]{1,2}$", line.text[a[1]:b[0]]):
                            ok = False
                            break
                    if not ok:
                        continue
                    s, e = seg[0][0], seg[-1][1]
                    if any(s < ue and e > us for us, ue in used):
                        continue
                    text = line.text[s:e]
                    cat = norm_alnum(text)
                    if cat == nb:
                        used.append((s, e))
                        if text != brand:
                            wrong.setdefault(text, []).append((line.no, s, ctx(line.text, s, e), text))
                            right[text] = brand
                    elif len(words) >= 2 and cat == nfirst:
                        if text == first_exact:
                            used.append((s, e))
                            continue
                        if n == 1 and not camel_first:
                            continue
                        if text.lower() == text:
                            continue
                        used.append((s, e))
                        wrong.setdefault(text, []).append((line.no, s, ctx(line.text, s, e), text))
                        right[text] = first_exact
        for text, occs in wrong.items():
            if out.ignored([text]):
                continue
            occs.sort(key=lambda o: (o[0], o[1]))
            lines_txt = ", ".join("L%d" % o[0] for o in occs[:8]) + (", ..." if len(occs) > 8 else "")
            msg = 'The brand name is written "%s" %s (%s). The client spelling is "%s".' % (
                text, times(len(occs)), lines_txt, right[text])
            sug = CHECK_CLIENT
            out.add(occs[0][0], occs[0][2], "CONSIST-BRAND", "must", msg, sug)


# ---------------------------------------------------------------- numeric checks

def scan_dates(out, lines):
    groups = {}
    for line in lines:
        t = line.text
        for m in DMY_RE.finditer(t):
            word = m.group(4)
            key = ("D Month", "ordinal" if m.group(2) else "plain", "of" if m.group(3) else "",
                   "full" if word.lower() in FULL_MONTHS else "abbr")
            groups.setdefault(key, []).append(occ(line, m))
        seen = []
        for m in MDY_RE.finditer(t):
            seen.append(m.span())
            word = m.group(1)
            key = ("Month D", "ordinal" if m.group(3) else "plain", "", "full" if word.lower() in FULL_MONTHS else "abbr")
            groups.setdefault(key, []).append(occ(line, m))
        for m in MDY_YEAR_RE.finditer(t):
            if any(m.start() < e and m.end() > s for s, e in seen):
                continue
            word = m.group(1)
            key = ("Month D", "plain", "", "full" if word.lower() in FULL_MONTHS else "abbr")
            groups.setdefault(key, []).append(occ(line, m))
        for m in SLASH_RE.finditer(t):
            groups.setdefault(("dd/mm/yyyy", "yy" if len(m.group(1)) == 2 else "yyyy"), []).append(occ(line, m))
        for m in ISO_RE.finditer(t):
            groups.setdefault(("iso",), []).append(occ(line, m))
        for m in DOT_DATE_RE.finditer(t):
            groups.setdefault(("dotted",), []).append(occ(line, m))
        for m in DASH_DATE_RE.finditer(t):
            groups.setdefault(("dashed",), []).append(occ(line, m))
    out.forms("CONSIST-DATE", "flag", "Dates are", groups,
              'The usual UK web form is "2 June 2026" (no ordinal, month spelt out).', majority_tail=CLIENT)


def date_spans(t):
    spans = []
    for rx in (DMY_RE, MDY_RE, MDY_YEAR_RE, SLASH_RE, ISO_RE, DOT_DATE_RE, DASH_DATE_RE):
        for m in rx.finditer(t):
            spans.append(m.span())
    return spans


def scan_times(out, lines):
    items = []  # (line, m, attrs)
    for line in lines:
        t = line.text
        taken = []

        def free(m):
            return not any(m.start() < e and m.end() > s for s, e in taken)

        for m in TIME12_RE.finditer(t):
            ap = m.group(5)
            dotted = bool(re.match(r"[AaPp]\.[Mm]", ap))
            letters = ap.replace(".", "")
            case = "upper" if letters.isupper() else ("cap" if letters[0].isupper() else "lower")
            ampm = ("dotted-" if dotted else "") + case
            minutes = m.group(3)
            attrs = {"sys": "12h", "space": m.group(4), "ampm": ampm,
                     "sep": m.group(2) if minutes else None,
                     "hour": ("shown" if minutes == "00" else "bare") if (minutes in (None, "00")) else None,
                     "shape": None}
            taken.append(m.span())
            items.append((line, m, attrs))
        for rx, shape_fn in ((TIME24_A_RE, lambda m: "H%sMM %s" % (m.group(2), m.group(4).lower())),
                             (TIME24_B_RE, lambda m: "HHMM %s" % m.group(2).lower()),
                             (TIME24_C_RE, lambda m: "HH:MM"),
                             (TIME_H_RE, lambda m: "HhMM")):
            for m in rx.finditer(t):
                if not free(m):
                    continue
                taken.append(m.span())
                sysname = "h" if rx is TIME_H_RE else "24h"
                items.append((line, m, {"sys": sysname, "shape": shape_fn(m)}))
    if len(items) < 2:
        return
    dims = ("space", "ampm", "sep", "hour")
    twelve = [a for _, _, a in items if a["sys"] == "12h"]
    conflict = set()
    for d in dims:
        vals = set(a[d] for a in twelve if a[d] is not None)
        if len(vals) > 1:
            conflict.add(d)
    systems = set(a["sys"] for _, _, a in items)
    shapes = set(a["shape"] for _, _, a in items if a["sys"] != "12h")
    if not conflict and len(systems) < 2 and len(shapes) < 2:
        return
    groups = {}
    for line, m, a in items:
        if a["sys"] == "12h":
            vals = tuple(a[d] for d in dims if d in conflict)
            if conflict and all(v is None for v in vals) and len(systems) < 2:
                continue  # says nothing about the clashing style
            key = ("12h",) + vals
        else:
            key = (a["sys"], a["shape"])
        groups.setdefault(key, []).append(occ(line, m))
    out.forms("CONSIST-TIME", "flag", "Times are", groups,
              'The usual UK web form is "9am" and "9.30am" (no space, lower-case am and pm).', majority_tail=CLIENT)


def scan_currency(out, lines):
    by_cur = {}
    spans = {}
    for line in lines:
        t = line.text
        taken = []
        for cur, pos, rx in CURRENCIES:
            for m in rx.finditer(t):
                if any(m.start() < e and m.end() > s for s, e in taken):
                    continue
                taken.append(m.span())
                if pos == "pre":
                    sym, space = m.group(1), m.group(2)
                else:
                    sym, space = m.group(3), m.group(2)
                key = (pos, sym if pos != "word" else sym.lower(), space)
                by_cur.setdefault(cur, {}).setdefault(key, []).append(occ(line, m))
    has_sgd = "SGD" in by_cur
    has_usd = "USD" in by_cur
    if "$" in by_cur:
        amb = by_cur.pop("$")
        if has_sgd and not has_usd:
            target = "SGD"
        elif has_usd and not has_sgd:
            target = "USD"
        elif has_sgd and has_usd:
            target = None
        else:
            target = "$"
        if target:
            dest = by_cur.setdefault(target, {})
            for k, v in amb.items():
                dest.setdefault(k, []).extend(v)
    for cur, groups in by_cur.items():
        out.forms("CONSIST-CURRENCY", "flag", CUR_NAME[cur], groups, CUR_CONV[cur], majority_tail=CLIENT)


def currency_spans(t):
    sp = []
    for cur, pos, rx in CURRENCIES:
        for m in rx.finditer(t):
            sp.append(m.span())
    return sp


def scan_percent(out, lines):
    groups = {}
    for line in lines:
        for m in PERCENT_RE.finditer(line.text):
            unit = m.group(3).lower().replace("-", " ")
            key = ("%", m.group(2)) if unit == "%" else (unit,)
            groups.setdefault(key, []).append(occ(line, m))
    out.forms("CONSIST-PERCENT", "flag", "Percentages are", groups,
              'The usual web form is "10%" (digits, no space).', majority_tail=CLIENT)


def phone_candidates(lines):
    res = []
    for line in lines:
        t = line.text
        for s, e in date_spans(t) + currency_spans(t):
            t = mask_span(t, s, e)
        for m in TIME12_RE.finditer(t):
            t = mask_span(t, m.start(), m.end())
        for m in PHONE_RE.finditer(t):
            raw = m.group()
            digits = re.sub(r"\D", "", raw)
            if not (7 <= len(digits) <= 12):
                continue
            plus = raw.startswith("+") or raw.startswith("(")
            ok = plus or digits.startswith("0") or digits.startswith(("1800", "1300", "1700", "800"))
            if not ok and len(digits) == 8 and digits[0] in "3689":
                ok = True
            if not ok:
                continue
            groups = re.findall(r"\d+", raw)
            if len(groups) == 2 and re.search(r"\d-\d", raw) and len(groups[0]) == 4 and len(groups[1]) == 4 \
                    and groups[0] < groups[1]:
                continue
            before = t[max(0, m.start() - 4):m.start()]
            if re.search(r"(?:RM|S\$|\$|SGD|MYR|USD)\s?$", before):
                continue
            res.append((line, m, raw.strip(), digits))
    return res


def scan_phones(out, lines):
    cands = phone_candidates(lines)
    if len(cands) < 2:
        return
    # (a) same number, two formats
    comps = []
    for c in cands:
        stripped = c[3].lstrip("0")
        placed = False
        for comp in comps:
            if comp["s"].endswith(stripped) or stripped.endswith(comp["s"]):
                comp["items"].append(c)
                if len(stripped) < len(comp["s"]):
                    comp["s"] = stripped
                placed = True
                break
        if not placed:
            comps.append({"s": stripped, "items": [c]})
    for comp in comps:
        groups = {}
        for line, m, raw, digits in comp["items"]:
            key = re.sub(r"\d", "9", raw)
            groups.setdefault(key, []).append((line.no, m.start(), ctx(line.text, m.start(), m.end()), raw))
        out.forms("CONSIST-PHONE", "flag", "The same phone number is", groups,
                  'Use one format, for example "012-770 5521".')
    # (b) near-identical numbers
    uniq = {}
    for line, m, raw, digits in cands:
        uniq.setdefault(digits, (line, m, raw))
    keys = sorted(uniq, key=lambda d: (uniq[d][0].no, uniq[d][1].start()))
    done = set()
    for i, a in enumerate(keys):
        for b in keys[i + 1:]:
            if len(a) != len(b):
                continue
            diff = sum(1 for x, y in zip(a, b) if x != y)
            if 1 <= diff <= 2 and (a, b) not in done:
                done.add((a, b))
                la, ma, ra = uniq[a]
                lb, mb, rb = uniq[b]
                if out.ignored([ra, rb]):
                    continue
                msg = 'Two phone numbers differ by %s: "%s" (L%d) and "%s" (L%d). Possible typo.' % (
                    "one digit" if diff == 1 else "two digits", ra, la.no, rb, lb.no)
                out.add(min(la.no, lb.no), ctx(la.text, ma.start(), ma.end()), "CONSIST-PHONE", "flag", msg,
                        "Check which number is right and use it everywhere.")


def scan_thousands(out, lines):
    groups = {}
    for line in lines:
        t = line.text
        for s, e in date_spans(t):
            t = mask_span(t, s, e)
        for m in TIME12_RE.finditer(t):
            t = mask_span(t, m.start(), m.end())
        for m in PHONE_RE.finditer(t):
            digits = re.sub(r"\D", "", m.group())
            ok = m.group().startswith(("+", "(")) or digits.startswith("0") or (
                len(digits) == 8 and digits[0] in "3689") or digits.startswith(("1800", "1300"))
            if 7 <= len(digits) <= 12 and ok and not re.search(r"[,.]", m.group()):
                t = mask_span(t, m.start(), m.end())
        for m in re.finditer(r"\d[\d,]*(?:\.\d+)?", t):
            tok = m.group().rstrip(",")
            core = tok.split(".")[0] if "." in tok else tok
            if re.match(r"^\d{1,3}(?:,\d{3})+$", core):
                form = "comma"
            elif re.match(r"^\d{4,}$", core):
                form = "plain"
            else:
                continue
            s, e = m.start(), m.start() + len(tok)
            before = t[:s]
            after = t[e:]
            cur = re.search(r"(RM|MYR|SGD|USD|VND|S\$|US\$|SG\$|\$)\s?$", before)
            if not cur:
                if re.search(r"[A-Za-z\d]$", before) or re.search(r"[.,/#§]$", before):
                    continue
                if re.search(r"[A-Za-z]-$", before):
                    continue
                if re.search(r"(?:\bno\.?|unit|blk|block|lot|ref|reg|id|invoice|licen[cs]e|permit|room|level)\s*$", before, re.I):
                    continue
            if re.match(r"[A-Za-z]", after) or re.match(r"-[A-Za-z\d]", after) and not re.match(r"-\d[\d,]*\b", after):
                continue
            if re.match(r"[§/]", after) or re.match(r"[.,]\d", after):
                continue
            digits = core.replace(",", "")
            if form == "plain":
                if not cur and len(digits) == 4 and 1900 <= int(digits) <= 2099 and "." not in tok:
                    continue
                if len(digits) >= 7:
                    continue
                if not cur and len(digits) in (5, 6):
                    if re.search(r"[A-Z][a-z]+\s$", before) or re.match(r"\s+[A-Z][a-z]", after):
                        continue
            disp = (cur.group(0) if cur else "") + tok
            groups.setdefault(form, []).append(
                (line.no, s, ctx(line.text, s, e), disp))
    out.forms("CONSIST-THOUSANDS", "flag", "Numbers of 1,000 or more are", groups,
              'Use a comma in every number of 1,000 or more: "1,500".', majority_tail=CLIENT)


# ---------------------------------------------------------------- hyphen compounds

COMPOUNDS = [("e", "mail"), ("wi", "fi"), ("on", "site"), ("drop", "off"), ("follow", "up"), ("check", "up"),
             ("air", "con"), ("after", "sales"), ("e", "commerce"), ("pre", "school"), ("pick", "up"),
             ("back", "up"), ("check", "in"), ("sign", "up"), ("set", "up"), ("walk", "in"), ("take", "away")]
DETERMINERS = r"(?:a|an|the|our|your|free|first|next)"


def scan_hyphens(out, lines):
    for a, b in COMPOUNDS:
        hy = re.compile(r"(?<![\w-])%s[-‑]%s(?:s|ed)?(?![\w-])" % (a, b), re.I)
        cl = re.compile(r"(?<![\w-])%s%s(?:s|ed)?(?![\w-])" % (a, b), re.I)
        sp = re.compile(r"(?<![\w-])%s\s+(%s\s+%s(?:s)?)(?![\w-])" % (DETERMINERS, a, b), re.I)
        groups = {}
        for line in lines:
            for m in hy.finditer(line.text):
                groups.setdefault("hyphen", []).append(occ(line, m))
            for m in cl.finditer(line.text):
                groups.setdefault("closed", []).append(occ(line, m))
            for m in sp.finditer(line.text):
                groups.setdefault("spaced", []).append(occ(line, m, 1))
        out.forms("CONSIST-HYPHEN", "flag", 'The word "%s-%s" is' % (a, b), groups,
                  "Choose the form your style guide or the client uses.")


# ---------------------------------------------------------------- spelling doublets

DOUBLETS = [
    [r"\badvisers?\b", r"\badvisors?\b"],
    [r"\benquir(?:y|ies|e|es|ed|ing)\b", r"\binquir(?:y|ies|e|es|ed|ing)\b"],
    [r"\bageing\b", r"\baging\b"],
    [r"\bjudgement\b", r"\bjudgment\b"],
    [r"\bfocuss(?:ed|ing)\b", r"\bfocus(?:ed|ing)\b"],
    [r"\bbenefitt(?:ed|ing)\b", r"\bbenefit(?:ed|ing)\b"],
    [r"\blearnt\b", r"\blearned\b"],
    [r"\btowards\b", r"\btoward\b"],
    [r"\bamong\b", r"\bamongst\b"],
    [r"\bwebsites?\b", r"\bweb sites?\b"],
    [r"\bonline\b", r"\bon-line\b"],
    [r"\bhealthcare\b", r"\bhealth care\b"],
    [r"\bwellbeing\b", r"\bwell-being\b"],
    [r"\bcancell(?:ed|ing)\b", r"\bcancel(?:ed|ing)\b"],
    [r"\bprogrammes?\b", r"\bprograms?\b"],
]
OK_FORMS = [(re.compile(r"\bOK\b"), "OK"), (re.compile(r"\b[Oo]kay\b"), "okay"), (re.compile(r"\b(?:ok|Ok)\b"), "ok")]


def scan_doublets(out, lines):
    for pair in DOUBLETS:
        rxs = [re.compile(p, re.I) for p in pair]
        groups = {}
        for line in lines:
            for idx, rx in enumerate(rxs):
                for m in rx.finditer(line.text):
                    o = occ(line, m)
                    groups.setdefault(idx, []).append((o[0], o[1], o[2], o[3].lower()))
        out.forms("CONSIST-DOUBLET", "flag", "A word is", groups, "Choose one spelling and keep it throughout.")
    groups = {}
    for line in lines:
        for rx, label in OK_FORMS:
            for m in rx.finditer(line.text):
                o = occ(line, m)
                groups.setdefault(label, []).append((o[0], o[1], o[2], label))
    out.forms("CONSIST-DOUBLET", "flag", '"OK" is', groups, 'Write "OK" or "okay" and keep to it.')
    # licence / license followed by the same word
    by_next = {}
    for line in lines:
        for m in re.finditer(r"\blicen([cs])e\s+([A-Za-z]+)", line.text, re.I):
            by_next.setdefault(m.group(2).lower(), {}).setdefault(m.group(1).lower(), []).append(
                (line.no, m.start(), ctx(line.text, m.start(), m.end()), m.group(0)))
    for nxt, groups in by_next.items():
        out.forms("CONSIST-DOUBLET", "flag", '"licence %s" is' % nxt, groups,
                  'UK English uses "licence" for the noun.')


# ---------------------------------------------------------------- capitalisation and names

WORD_RE = re.compile(r"[A-Za-z]+(?:['-][A-Za-z]+)*")


def word_tokens(text):
    toks = []
    prev_end = None
    for m in WORD_RE.finditer(text):
        w = m.group()
        if prev_end is None:
            gap = None
        else:
            gap = text[prev_end:m.start()]
        toks.append({"s": m.start(), "e": m.end(), "w": w, "gap": gap})
        prev_end = m.end()
    for i, t in enumerate(toks):
        g = t["gap"]
        t["init"] = (i == 0) or bool(re.search(r"[.!?:|…·•]", g)) or bool(re.search(r"\s[-–—]\s", g))
        t["adj"] = (i > 0) and g is not None and re.match(r"^ +$", g) is not None
    for i, t in enumerate(toks):
        # a capital that starts a run of capitalised words at a sentence start is there for position
        t["poscap"] = t["w"][0].isupper() and (t["init"] or (t["adj"] and toks[i - 1]["poscap"]))
    return toks


def caps_count(words):
    return sum(1 for w in words if w[0].isupper())


def check_case(out, lines):
    findings = {}
    for line in lines:
        if line.kind != "body" or not line.ev:
            continue
        toks = word_tokens(line.text)
        n = len(toks)
        for size in (2, 3, 4):
            for i in range(0, n - size + 1):
                seg = toks[i:i + size]
                if seg[0]["init"]:
                    continue
                if not all(t["adj"] for t in seg[1:]):
                    continue
                if any(t["init"] for t in seg[1:]):
                    continue
                if any(t["poscap"] for t in seg):
                    continue
                words = [t["w"] for t in seg]
                if words[0].lower() in SMALL or words[-1].lower() in SMALL:
                    continue
                key = " ".join(w.lower() for w in words)
                form = " ".join(words)
                s, e = seg[0]["s"], seg[-1]["e"]
                findings.setdefault(key, {}).setdefault(form, []).append(
                    (line.no, s, ctx(line.text, s, e), form, e))
    cands = []
    for key, forms in findings.items():
        if len(forms) < 2:
            continue
        if not any(caps_count(f.split()) >= 2 for f in forms):
            continue
        spans = [(o[0], o[1], o[4]) for occs in forms.values() for o in occs]
        cands.append((key, forms, spans))
    kept = []
    for key, forms, spans in cands:
        nwords = len(key.split())
        inside = False
        for key2, forms2, spans2 in cands:
            if len(key2.split()) <= nwords:
                continue
            if all(any(l == l2 and s >= s2 and e <= e2 for l2, s2, e2 in spans2) for l, s, e in spans):
                inside = True
                break
        if not inside:
            kept.append((key, forms))
    for key, forms in kept:
        groups = {}
        for form, occs in forms.items():
            groups[form] = [(o[0], o[1], o[2], o[3]) for o in occs]
        out.forms("CONSIST-CASE", "flag", "A phrase is", groups,
                  "Use capitals only if it is a proper name or product name; otherwise write it in lower case.",
                  fixed_sug=CHECK_CLIENT)


def lev(a, b):
    if a == b:
        return 0
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def plural_pair(a, b):
    wa, wb = a.lower().split(), b.lower().split()
    if len(wa) != len(wb):
        return False
    diff = 0
    for x, y in zip(wa, wb):
        if x == y:
            continue
        diff += 1
        short, long_ = (x, y) if len(x) < len(y) else (y, x)
        if not (long_ == short + "s" or long_ == short + "es" or (short.endswith("y") and long_ == short[:-1] + "ies")):
            return False
    return diff <= 1


STOP_CAP = {"the", "our", "your", "we", "you", "i", "this", "that", "these", "those", "a", "an", "it", "its", "my",
            "their", "if", "and", "or", "but", "so", "for", "in", "on", "at", "to", "with", "from", "by", "as", "is",
            "are", "was", "were", "be", "not", "no", "yes", "please", "when", "where", "what", "how", "why", "who",
            "which", "all", "any", "some", "each", "every", "also", "then", "there", "here", "they", "he", "she",
            "his", "her", "us", "can", "will", "do", "does", "did", "have", "has", "had", "let", "just", "now",
            "once", "after", "before", "during", "since", "while", "because", "although", "though", "however",
            "visit", "call", "book", "contact", "join", "choose", "ask", "see", "get", "try", "take", "come"}


def extract_names(lines):
    names = {}
    init_singles = {}
    for line in lines:
        if line.kind != "body" or not line.ev:
            continue
        toks = word_tokens(line.text)
        i = 0
        while i < len(toks):
            t = toks[i]
            if not t["w"][0].isupper():
                i += 1
                continue
            j = i
            while j + 1 < len(toks) and toks[j + 1]["adj"] and toks[j + 1]["w"][0].isupper():
                j += 1
            seg = toks[i:j + 1]
            i = j + 1
            while seg and seg[0]["init"] and seg[0]["w"].lower() in STOP_CAP:
                seg = seg[1:]
            if not seg:
                continue
            if seg[0]["init"] and len(seg) == 1:
                w1 = re.sub(r"'[sS]$", "", seg[0]["w"])
                if len(w1) >= 5 and w1.lower() not in STOP_CAP:
                    init_singles.setdefault(w1, []).append((line.no, seg[0]["s"], ctx(line.text, seg[0]["s"], seg[0]["e"]), w1))
                continue
            if len(seg) > 4:
                continue
            words = [x["w"] for x in seg]
            if words[0].lower() in STOP_CAP and len(words) == 1:
                continue
            if words[-1].endswith(("'s", "'S")):
                words[-1] = words[-1][:-2]
            name = " ".join(words)
            if len(name) < 4 or name.upper() == name and len(words) == 1 and len(name) < 5:
                continue
            s, e = seg[0]["s"], seg[-1]["e"]
            names.setdefault(name, []).append((line.no, s, ctx(line.text, s, e), name))
    # a sentence-opening single word counts only when it is a variant of a name seen mid-sentence
    for w1, occs in init_singles.items():
        if w1 in names:
            names[w1].extend(occs)
        elif any(similar_names(w1, len(occs), n, len(names[n])) for n in list(names)):
            names[w1] = occs
    return names


ROMAN_OR_LETTER = re.compile(r"^(?:[IVX]+|[A-Z])$")


NORMAL_ENDINGS = ("s", "es", "'s", "n", "an", "ian", "ese", "y", "ly", "d", "ed", "er", "ing")
ADJECTIVE_ENDINGS = ("n", "an", "ian", "ese", "ly", "ing")


def similar_names(a, ca, b, cb):
    """a, b: two names; ca, cb: how often each occurs."""
    la, lb = a.lower(), b.lower()
    wa, wb = a.split(), b.split()
    if wa[-1] != wb[-1] and ROMAN_OR_LETTER.match(wa[-1]) and ROMAN_OR_LETTER.match(wb[-1]):
        return False  # levels such as "Music I" and "Music II" are different things
    if norm_alnum(a) == norm_alnum(b):
        return a != b  # same letters: "Playgym" and "Play Gym", "Whatsapp" and "WhatsApp"
    if len(wa) != len(wb) or la[0] != lb[0]:
        return False  # one name plus a whole extra word is never a variant
    if len(wa) == 1:
        if abs(len(la) - len(lb)) > 1 or lev(la, lb) != 1:
            return False
        short, long_ = (la, lb) if len(la) < len(lb) else (lb, la)
        if long_.startswith(short) and long_[len(short):] in NORMAL_ENDINGS:
            return False
        rare, common = sorted([ca, cb])
        return rare <= 2 and common >= 4
    if plural_pair(a, b):
        return False
    diff = [(x, y) for x, y in zip(la.split(), lb.split()) if x != y]
    if len(diff) != 1:
        return False
    x, y = diff[0]
    short, long_ = (x, y) if len(x) <= len(y) else (y, x)
    if long_.startswith(short) and long_[len(short):] in ADJECTIVE_ENDINGS:
        return False
    return lev(x, y) <= 2 and difflib.SequenceMatcher(None, la, lb).ratio() >= 0.85


def check_names(out, lines, brands):
    names = extract_names(lines)
    brand_norms = [norm_alnum(b) for b in (brands or [])]
    brand_first = []
    for b in (brands or []):
        w = TOKEN_RE.findall(b)
        if w:
            brand_first.append(norm_alnum(w[0]))
    keys = []
    for n in names:
        nn = norm_alnum(n)
        if nn in brand_norms or nn in brand_first:
            continue
        keys.append(n)
    keys.sort(key=lambda n: (names[n][0][0], names[n][0][1]))
    parent = {k: k for k in keys}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for i, a in enumerate(keys):
        for b in keys[i + 1:]:
            if similar_names(a, len(names[a]), b, len(names[b])):
                parent[find(a)] = find(b)
    comps = {}
    for k in keys:
        comps.setdefault(find(k), []).append(k)
    for comp in comps.values():
        if len(comp) < 2:
            continue
        groups = {n: names[n] for n in comp}
        out.forms("CONSIST-NAME", "flag", "Names that look like the same thing are spelt", groups,
                  "Check the correct spelling with the client.", fixed_sug=CHECK_CLIENT)


# ---------------------------------------------------------------- lists

def check_lists(out, all_lines):
    blocks = []
    cur = None
    for line in all_lines:
        if line.kind == "blank" or line.kind == "skip":
            continue
        if line.indent is not None:
            if cur is None:
                cur = []
                blocks.append(cur)
            cur.append(line)
        else:
            cur = None
    # lists end at the first non-list line; blank lines inside a list do not end it
    for block in blocks:
        by_indent = {}
        for line in block:
            by_indent.setdefault(line.indent, []).append(line)
        for indent, items in by_indent.items():
            if len(items) < 2:
                continue
            stop, none, other = [], [], 0
            for it in items:
                tail = re.sub(r"[\"'”\)\]\s]+$", "", it.text.strip())
                if not tail:
                    continue
                if tail.endswith(("...", "…")):
                    other += 1
                elif tail.endswith("."):
                    stop.append(it)
                elif tail.endswith((";", ",")):
                    other += 100
                elif tail.endswith(("!", "?", ":")):
                    other += 1
                else:
                    none.append(it)
            if other >= 100 or not stop or not none:
                continue
            if out.ignored([i.text for i in items]):
                continue
            n_all = len(stop) + len(none)
            minority = stop if len(stop) < len(none) else none
            lines_txt = ", ".join("L%d" % i.no for i in minority[:6])
            msg = "One list has %d items: %d end with a full stop and %d do not (%s: %s)." % (
                n_all, len(stop), len(none), "full stop at" if minority is stop else "no full stop at", lines_txt)
            if len(stop) == len(none):
                sug = "End every item the same way. Short fragments usually take no full stop; full sentences take one."
            else:
                sug = "End every item %s." % ("with a full stop" if len(stop) > len(none) else "without a full stop")
            first = items[0]
            out.add(first.no, ctx(first.text, 0, len(first.text)), "CONSIST-LIST-END", "flag", msg, sug)


# ---------------------------------------------------------------- driver

def find_inconsistencies(text, brands=None, ignore=None):
    all_lines = prepare(text)
    lines = [l for l in all_lines if l.kind in ("body", "nocase") and l.text.strip()]
    out = Out(ignore)
    if brands:
        check_brand(out, lines, [b for b in brands if b and b.strip()])
    scan_times(out, lines)
    scan_currency(out, lines)
    scan_thousands(out, lines)
    scan_percent(out, lines)
    scan_dates(out, lines)
    scan_phones(out, lines)
    scan_hyphens(out, lines)
    check_case(out, lines)
    check_names(out, lines, brands)
    scan_doublets(out, lines)
    check_lists(out, all_lines)
    return sorted(out.items, key=lambda h: (h["line"], SEV[h["severity"]], h["id"]))


def read_input(path):
    if path.lower().endswith(".docx"):
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import docx_extract
        items = docx_extract.extract_items(path)
        parts = []
        for it in items:
            style = str(it.get("style", ""))
            txt = it.get("text", "")
            m = re.match(r"Heading (\d)", style)
            if m and txt.strip():
                txt = "#" * int(m.group(1)) + " " + txt
            elif style == "Title" and txt.strip():
                txt = "# " + txt
            parts.append(txt)
        return "\n\n".join(parts)
    with open(path, "r", encoding="utf-8") as fh:
        return fh.read()


def main():
    ap = argparse.ArgumentParser(description="Find things written several ways in one document.")
    ap.add_argument("file")
    ap.add_argument("--brand", nargs="+", action="append", default=[], metavar="NAME",
                    help="exact client spelling of a brand name (repeat the option for more names)")
    ap.add_argument("--ignore", nargs="+", action="append", default=[], metavar="TERM",
                    help="terms never to report")
    ap.add_argument("--json", action="store_true", help="print findings as JSON")
    args = ap.parse_args()
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    brands = [t for grp in args.brand for t in grp]
    ignore = [t for grp in args.ignore for t in grp]
    try:
        text = read_input(args.file)
    except Exception as exc:
        print("Could not read %s: %s" % (args.file, exc))
        print("CONSISTENCY: 0 findings")
        return 0
    hits = find_inconsistencies(text, brands or None, ignore or None)
    if args.json:
        print(json.dumps(hits, ensure_ascii=False, indent=2))
        return 0
    for h in hits:
        print("L%d: \"%s\"  [%s/%s] %s → %s" % (h["line"], h["excerpt"], h["id"], h["severity"],
                                                   h["message"], h["suggestion"]))
    print("CONSISTENCY: %d findings" % len(hits))
    return 0


if __name__ == "__main__":
    sys.exit(main())
