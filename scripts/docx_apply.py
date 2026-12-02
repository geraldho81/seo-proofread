#!/usr/bin/env python3
"""docx_apply.py - write corrected paragraphs back into a copy of a Word file, keeping formatting.

Usage:
    docx_apply.py ORIGINAL.docx CHANGES.json [-o OUT.docx] [--dry-run]

CHANGES.json is a list of objects: {"index": 12, "old": "<paragraph text as extracted>",
"new": "<corrected text>"}. "old" is optional but recommended: when it is given and the
paragraph in the file reads differently, the change is skipped. The index is the paragraph
number printed by docx_extract.py.

The default output is "<original name>-proofread.docx" next to the original. The original is
never changed and the script refuses to write over it.

How the text goes back: the old and new text are compared word by word. Every unchanged
character stays in the run (text node) it was in, so bold labels, links, colours and fonts stay
where they were. Only the text nodes that hold changed words are rewritten. Tabs and line
breaks are fixed anchors: a change that adds, removes or moves one is skipped and reported.
Every byte of word/document.xml outside the text nodes of changed paragraphs is identical to
the original, and every other file inside the .docx is copied as it was (same order, same
compression). Comment anchors, bookmarks, hyperlinks, tracked changes and paragraph properties
are not touched. Tracked deletions (w:del) are left alone; only visible text is edited.

Afterwards the script re-reads the new file and checks that each changed paragraph reads as
intended, that the paragraph count is unchanged and that every other paragraph has the same
text as before.

Out of scope: headers, footers, footnotes, endnotes and the text of comments
(word/comments.xml) are not edited.

Python 3.9, standard library only. Exits 0 always.
"""
import argparse
import bisect
import difflib
import json
import os
import re
import sys
import xml.etree.ElementTree as ET
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import docx_extract as dx  # noqa: E402

TOKEN_RE = re.compile(r"\w+|[^\S\t\n]+|.", re.S)
ANCHOR_RE = re.compile(r"[\t\n]")
SPACE_ATTR_RE = re.compile(r"\sxml:space\s*=\s*(\"[^\"]*\"|'[^']*')")


def collapse(s):
    return re.sub(r" +", " ", s)


def clip(s, n=60):
    s = s.replace("\n", " ⏎ ").replace("\t", " → ")
    return s if len(s) <= n else s[:n]


def _segments(s):
    out, last = [], 0
    for m in ANCHOR_RE.finditer(s):
        out.append((last, s[last:m.start()]))
        last = m.end()
    out.append((last, s[last:]))
    return out


def diff_ops(a, b):
    """Token-level edits turning a into b: list of (i1, i2, replacement) on a's characters.
    Tabs and line breaks split both strings into segments that are diffed pair by pair, so an
    anchor can never be moved or matched to a different one."""
    ops = []
    for (sa0, sa), (_sb0, sb) in zip(_segments(a), _segments(b)):
        if sa == sb:
            continue
        ta, tb = TOKEN_RE.findall(sa), TOKEN_RE.findall(sb)
        offs = [0]
        for t in ta:
            offs.append(offs[-1] + len(t))
        sm = difflib.SequenceMatcher(None, ta, tb, autojunk=False)
        for tag, i1, i2, j1, j2 in sm.get_opcodes():
            if tag == "equal":
                continue
            ops.append((sa0 + offs[i1], sa0 + offs[i2], "".join(tb[j1:j2])))
    return ops


def _with_preserve(tag):
    m = SPACE_ATTR_RE.search(tag)
    if m:
        if m.group(1)[1:-1] == "preserve":
            return tag
        return tag[:m.start()] + ' xml:space="preserve"' + tag[m.end():]
    return tag[:-1].rstrip() + ' xml:space="preserve">'


def plan_paragraph(para, new):
    """Work out the node edits for one paragraph.
    Returns (node_changes, new_run_text, error). node_changes is a list of (node, new_text)."""
    a = para.text
    ops = diff_ops(a, new)
    if not ops:
        return [], None, None
    for i1, i2, _rep in ops:
        if i2 > i1 and any(p in para.protected for p in range(i1, i2)):
            return None, None, "a tab or line break would change; edit this one by hand"

    nonempty = [n for n in para.nodes if n.p1 > n.p0]
    starts = [n.p0 for n in nonempty]

    def node_at(pos):
        k = bisect.bisect_right(starts, pos) - 1
        if k >= 0 and nonempty[k].p0 <= pos < nonempty[k].p1:
            return nonempty[k]
        return None

    deleted = bytearray(len(a))
    inserts = []  # (node, position, text)
    new_run = ""
    for i1, i2, rep in ops:
        for k in range(i1, i2):
            deleted[k] = 1
        if not rep:
            continue
        target, q = None, i1
        if i2 > i1:
            target = node_at(i1)
        elif i1 == 0 and para.nodes:
            target = para.nodes[0]
            q = target.p0
        else:
            prev = node_at(i1 - 1) if i1 > 0 else None
            nxt = node_at(i1) if i1 < len(a) else None
            if prev is not None and nxt is not None and prev.link is not None \
                    and prev.link != nxt.link and not rep[0].isalnum():
                target = nxt  # keep a following space or comma out of the link text
            elif prev is not None:
                target = prev
            elif nxt is not None:
                target = nxt
            else:
                before = [n for n in nonempty if n.p1 <= i1]
                after = [n for n in nonempty if n.p0 >= i1]
                if before:
                    target, q = before[-1], before[-1].p1
                elif after:
                    target, q = after[0], after[0].p0
                elif para.nodes:
                    target, q = para.nodes[0], para.nodes[0].p0
        if target is None:
            if len(a) and i1 != len(a):
                return None, None, "a tab or line break would change; edit this one by hand"
            new_run += rep
        else:
            inserts.append((target, q, rep))

    by_node = {}
    for node, q, text in inserts:
        by_node.setdefault(id(node), []).append((q, text))
    changes = []
    for n in para.nodes:
        ins = by_node.get(id(n))
        has_del = n.p1 > n.p0 and any(deleted[n.p0:n.p1])
        if not ins and not has_del:
            continue
        at = {}
        for q, text in ins or []:
            at.setdefault(q, []).append(text)
        out = []
        for pos in range(n.p0, n.p1 + 1):
            if pos in at:
                out.extend(at[pos])
            if pos < n.p1 and not deleted[pos]:
                out.append(n.text[pos - n.p0])
        new_text = "".join(out)
        if new_text != n.text:
            changes.append((n, new_text))
    return changes, (new_run or None), None


def _build_edits(xml, plans):
    """plans: list of (para, node_changes, new_run_text). Returns the new document text."""
    edits = []
    for para, changes, new_run in plans:
        for node, new_text in changes:
            tag = _with_preserve(xml[node.open_start:node.open_end])
            edits.append((node.open_start, node.ce, tag + dx.escape_xml(new_text)))
        if new_run:
            run = '<w:r><w:t xml:space="preserve">%s</w:t></w:r>' % dx.escape_xml(new_run)
            if para.selfclosing:
                tag = xml[para.start:para.end]
                edits.append((para.start, para.end, tag[:-2].rstrip() + ">" + run + "</w:p>"))
            else:
                edits.append((para.close_start, para.close_start, run))
    edits.sort(key=lambda e: (e[0], e[1]))
    out, last = [], 0
    for s, e, rep in edits:
        if s < last:
            raise ValueError("overlapping edits")
        out.append(xml[last:s])
        out.append(rep)
        last = e
    out.append(xml[last:])
    return "".join(out)


def _norm_arrow(s, para_text):
    """The default extract shows a line break as ' ⏎ '. Accept that form in old and new."""
    if "⏎" in s and "⏎" not in para_text:
        return s.replace(" ⏎ ", "\n").replace("⏎", "\n")
    return s


def _check_xml(xml):
    try:
        ET.fromstring(xml.encode("utf-8"))
        return None
    except ET.ParseError as e:
        return str(e)


def apply_to_xml(xml, changes):
    """Apply the change list to document.xml text.
    Returns (new_xml, applied {index: new_text}, skipped [(index, message)], failures [lines], total)."""
    paras = dx.scan(xml)
    by_index = {p.index: p for p in paras}
    skipped = []
    candidates = []  # (para, new_text, plan)
    seen = set()
    for ch in changes:
        if not isinstance(ch, dict) or not isinstance(ch.get("index"), int) \
                or not isinstance(ch.get("new"), str):
            skipped.append((ch.get("index") if isinstance(ch, dict) else None,
                            'an entry needs a whole-number "index" and a "new" text; skipped'))
            continue
        idx = ch["index"]
        para = by_index.get(idx)
        if para is None:
            skipped.append((idx, "paragraph %d: there is no such paragraph (the file has %d); skipped"
                            % (idx, len(paras))))
            continue
        if idx in seen:
            skipped.append((idx, "paragraph %d: listed more than once; the later entry is skipped" % idx))
            continue
        seen.add(idx)
        cur = para.text
        new = _norm_arrow(ch["new"], cur)
        old = ch.get("old")
        if old is not None:
            old = _norm_arrow(old, cur)
            if collapse(old) != collapse(cur):
                skipped.append((idx, 'paragraph %d: the text in the file does not match "old"; skipped '
                                '(file: "%s" / old: "%s")' % (idx, clip(cur), clip(old))))
                continue
        if [c for c in cur if c in "\t\n"] != [c for c in new if c in "\t\n"]:
            skipped.append((idx, "paragraph %d: a tab or line break would change; edit this one by hand"
                            % idx))
            continue
        if new == cur:
            skipped.append((idx, "paragraph %d: the new text is the same as the text in the file; "
                            "nothing to change" % idx))
            continue
        changes_, new_run, err = plan_paragraph(para, new)
        if err:
            skipped.append((idx, "paragraph %d: %s" % (idx, err)))
            continue
        candidates.append((para, new, changes_, new_run))

    failures = []
    new_xml = xml
    for _attempt in range(3):
        try:
            new_xml = _build_edits(xml, [(p, c, r) for p, _n, c, r in candidates])
        except ValueError as e:
            failures = ["FAILED: could not place the edits (%s)" % e]
            return xml, {}, skipped, failures, len(paras)
        failures, bad = verify(xml, paras, new_xml, candidates)
        if not bad:
            break
        for para, _n, _c, _r in [c for c in candidates if c[0].index in bad]:
            skipped.append((para.index, "paragraph %d: the edit could not be written safely; skipped"
                            % para.index))
        candidates = [c for c in candidates if c[0].index not in bad]
        failures = []
    applied = {p.index: n for p, n, _c, _r in candidates}
    return new_xml, applied, skipped, failures, len(paras)


def verify(old_xml, old_paras, new_xml, candidates):
    """Re-scan the new text. Returns (FAILED lines, set of bad paragraph indexes)."""
    lines, bad = [], set()
    xml_err = _check_xml(new_xml)
    if xml_err:
        lines.append("FAILED: the new document.xml is not well-formed (%s)" % xml_err)
        bad.update(c[0].index for c in candidates)
        return lines, bad
    new_paras = dx.scan(new_xml)
    if len(new_paras) != len(old_paras):
        lines.append("FAILED: the paragraph count changed from %d to %d" % (len(old_paras), len(new_paras)))
        bad.update(c[0].index for c in candidates)
        return lines, bad
    want = {p.index: n for p, n, _c, _r in candidates}
    for o, n in zip(old_paras, new_paras):
        expect = want.get(o.index, o.text)
        if n.text != expect:
            if o.index in want:
                lines.append("FAILED: paragraph %d does not read as intended after the change" % o.index)
                bad.add(o.index)
            else:
                lines.append("FAILED: paragraph %d changed but was not in the change list" % o.index)
                bad.update(want)
    return lines, bad


def copy_zip(src_path, out_path, new_xml):
    with zipfile.ZipFile(src_path) as zin, zipfile.ZipFile(out_path, "w") as zout:
        for zi in zin.infolist():
            data = zin.read(zi)
            if zi.filename == dx.DOC_PART:
                data = new_xml.encode("utf-8")
            ni = zipfile.ZipInfo(zi.filename, zi.date_time)
            ni.compress_type = zi.compress_type
            ni.comment = zi.comment
            ni.external_attr = zi.external_attr
            ni.create_system = zi.create_system
            zout.writestr(ni, data)


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        sys.stdout.write("Could not read the options: %s\n" % message)
        sys.exit(0)


def main(argv=None):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = _Parser(description="Write corrected paragraphs back into a copy of a .docx file.")
    ap.add_argument("original")
    ap.add_argument("changes")
    ap.add_argument("-o", "--out")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)

    orig = os.path.abspath(args.original)
    if args.out:
        out = os.path.abspath(args.out)
    else:
        base, ext = os.path.splitext(orig)
        out = base + "-proofread" + (ext or ".docx")
    if os.path.exists(out) and os.path.exists(orig) and os.path.samefile(out, orig) or out == orig:
        print("Refusing to write over the original file. Choose a different output name with -o.")
        return 0
    try:
        with open(args.changes, "r", encoding="utf-8") as f:
            changes = json.load(f)
    except (OSError, ValueError) as e:
        print("Could not read the changes file: %s" % e)
        return 0
    if isinstance(changes, dict) and isinstance(changes.get("changes"), list):
        changes = changes["changes"]
    if not isinstance(changes, list):
        print("The changes file must hold a list of {index, old, new} objects.")
        return 0
    try:
        xml = dx.load_xml(orig)
    except ValueError as e:
        print(str(e))
        return 0

    new_xml, applied, skipped, failures, total = apply_to_xml(xml, changes)
    for _idx, msg in skipped:
        print(msg)
    for line in failures:
        print(line)
    if failures:
        print("Nothing was saved because the check failed. The original is untouched.")
        return 0

    n_ok, n_all = len(applied), len(changes)
    print("%s %s of %s changes. Skipped %d%s." % (
        "Would apply" if args.dry_run else "Applied", format(n_ok, ","), format(n_all, ","),
        len(skipped), " (see above)" if skipped else ""))

    if not args.dry_run:
        tmp = out + ".part"
        try:
            copy_zip(orig, tmp, new_xml)
            check = dx.extract_items(tmp)
            os.replace(tmp, out)
        except Exception as e:
            print("FAILED: could not write the new file (%s)" % e)
            return 0
        old_items = dx.build_items(xml)
        if len(check) != len(old_items):
            print("FAILED: the saved file has a different paragraph count; do not use it.")
            return 0
        for it, o in zip(check, old_items):
            expect = applied.get(it["index"], o["text"])
            if it["text"] != expect:
                print("FAILED: paragraph %d in the saved file does not read as intended" % it["index"])
                return 0
    if n_ok:
        print("Checked: the %s changed paragraphs read as intended. The other %s paragraphs are untouched."
              % (format(n_ok, ","), format(total - n_ok, ",")))
    else:
        print("Checked: no paragraphs changed. All %s paragraphs are untouched." % format(total, ","))
    if args.dry_run:
        for idx in sorted(applied):
            print("  would change paragraph %d" % idx)
        print("Dry run: nothing was saved.")
    else:
        print("Saved: %s" % out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
