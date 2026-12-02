#!/usr/bin/env python3
"""docx_extract.py - list the numbered paragraphs of a Word file (.docx).

Usage:
    docx_extract.py FILE.docx [--md] [--json] [--links] [--md-index]

Default output: one line per non-empty paragraph, "[index] (Style) text". Line breaks inside
a paragraph show as " ⏎ " so each paragraph stays on one line. Table cells show as
"[index] (Table 2 r3c1) text". A summary line goes to stderr.

  --links     after the list, print every hyperlink as [index] "anchor text" -> url
  --json      print the full records as JSON
  --md        print a markdown rendering for scripts/check_copy.py (headings as #, lists as -,
              each line of a multi-line paragraph on its own line, table cells one per line)
  --md-index  with --md, put an HTML comment such as <!-- p12 --> before each paragraph so a
              reader can map a line back to its paragraph number

Paragraph numbers: every <w:p> element in document order gets the next number, starting at 1.
That includes empty paragraphs, paragraphs inside tables and paragraphs inside text boxes. A
paragraph that holds a text box has nested paragraphs: those are numbered separately and their
text is not part of the outer paragraph's text.

This module is also the shared scanner for docx_apply.py. It works on word/document.xml as a
plain string with a small tag scanner and never parses and re-serialises the XML, so the
write-back can leave every other byte of the file alone. Python 3.9, standard library only.
Exits 0 always.
"""
import argparse
import json
import re
import sys
import zipfile
import xml.etree.ElementTree as ET

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
DOC_PART = "word/document.xml"
RELS_PART = "word/_rels/document.xml.rels"
STYLES_PART = "word/styles.xml"

TAG_RE = re.compile(r"<!--.*?-->|<!\[CDATA\[.*?\]\]>|<[^>]*>", re.S)
NAME_RE = re.compile(r"[^\s/>]+")
ENTITY_RE = re.compile(r"&(#x[0-9A-Fa-f]+|#[0-9]+|amp|lt|gt|quot|apos);")
_NAMED = {"amp": "&", "lt": "<", "gt": ">", "quot": '"', "apos": "'"}


def _entity(m):
    g = m.group(1)
    if g[0] == "#":
        try:
            return chr(int(g[2:], 16) if g[1] in "xX" else int(g[1:]))
        except (ValueError, OverflowError):
            return m.group(0)
    return _NAMED[g]


def unescape_xml(s):
    return ENTITY_RE.sub(_entity, s) if "&" in s else s


def escape_xml(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


class TextNode(object):
    """One <w:t> element: where its content sits in document.xml and in the paragraph text."""

    __slots__ = ("open_start", "open_end", "ce", "p0", "p1", "text", "link")

    def __init__(self, open_start, open_end, ce, p0, p1, text, link):
        self.open_start = open_start  # start of the <w:t ...> tag
        self.open_end = open_end      # end of the tag = start of the content
        self.ce = ce                  # end of the content = start of </w:t>
        self.p0 = p0                  # first character position in the paragraph text
        self.p1 = p1                  # one past the last character position
        self.text = text              # unescaped content
        self.link = link              # number of the enclosing hyperlink, or None


class Para(object):
    __slots__ = ("index", "start", "open_end", "close_start", "end", "selfclosing", "parts",
                 "length", "nodes", "protected", "style_id", "numbered", "table", "links",
                 "_text")

    def __init__(self, index, start, open_end, selfclosing, table):
        self.index = index
        self.start = start
        self.open_end = open_end
        self.close_start = None
        self.end = None
        self.selfclosing = selfclosing
        self.parts = []
        self.length = 0
        self.nodes = []
        self.protected = set()  # positions of characters that have no text node (no-break hyphen)
        self.style_id = None
        self.numbered = False
        self.table = table
        self.links = []
        self._text = None

    @property
    def text(self):
        if self._text is None:
            self._text = "".join(self.parts)
        return self._text

    def add_fixed(self, ch, protected=False):
        if protected:
            self.protected.add(self.length)
        self.parts.append(ch)
        self.length += len(ch)


def _attr(tag, local):
    """Value of an attribute whose name ends in ':local' or equals local (e.g. w:val, r:id)."""
    m = re.search(r"\s(?:[\w.-]+:)?%s\s*=\s*(?:\"([^\"]*)\"|'([^']*)')" % re.escape(local), tag)
    if not m:
        return None
    v = m.group(1) if m.group(1) is not None else m.group(2)
    return unescape_xml(v)


def scan(xml):
    """Scan document.xml text. Returns the list of Para objects in document order."""
    head = xml[:30000]
    pm = re.search(r'xmlns:([\w.-]+)\s*=\s*["\']%s["\']' % re.escape(W_NS), head)
    pref = (pm.group(1) if pm else "w") + ":"
    plen = len(pref)

    paras = []
    stack = []          # open paragraphs (nested for text boxes)
    frames = []         # open tables: [table number, row, column]
    table_count = 0
    hl_stack = []       # open hyperlinks: (link dict, paragraph, link number)
    link_count = 0
    t_open = None
    tabs_depth = 0
    del_depth = 0
    ppr_change = 0

    def add_text_piece(para, s):
        if hl_stack and hl_stack[-1][1] is para:
            hl_stack[-1][0]["text"] += s

    for m in TAG_RE.finditer(xml):
        s = m.group(0)
        c1 = s[1]
        if c1 == "!" or c1 == "?":
            continue
        closing = c1 == "/"
        nm = NAME_RE.match(s, 2 if closing else 1)
        if not nm:
            continue
        name = nm.group(0)
        if not name.startswith(pref):
            continue
        local = name[plen:]
        selfc = s.endswith("/>")

        if closing:
            if local == "p":
                if stack:
                    para = stack.pop()
                    para.close_start = m.start()
                    para.end = m.end()
            elif local == "t":
                if t_open is not None and stack and del_depth == 0:
                    para = stack[-1]
                    content = xml[t_open[1]:m.start()]
                    text = unescape_xml(content)
                    link = hl_stack[-1][2] if (hl_stack and hl_stack[-1][1] is para) else None
                    para.nodes.append(TextNode(t_open[0], t_open[1], m.start(), para.length,
                                               para.length + len(text), text, link))
                    para.parts.append(text)
                    para.length += len(text)
                    add_text_piece(para, text)
                t_open = None
            elif local == "tabs":
                tabs_depth = max(0, tabs_depth - 1)
            elif local in ("del", "moveFrom"):
                del_depth = max(0, del_depth - 1)
            elif local == "pPrChange":
                ppr_change = max(0, ppr_change - 1)
            elif local == "hyperlink":
                if hl_stack:
                    link, para, _n = hl_stack.pop()
                    para.links.append(link)
            elif local == "tbl":
                if frames:
                    frames.pop()
            continue

        # opening or self-closing tags
        if local == "p":
            table = tuple(frames[-1]) if frames else None
            para = Para(len(paras) + 1, m.start(), m.end(), selfc, table)
            paras.append(para)
            if selfc:
                para.close_start = m.start()
                para.end = m.end()
            else:
                stack.append(para)
        elif local == "t":
            if not selfc:
                t_open = (m.start(), m.end())
        elif not stack:
            if local == "tbl" and not selfc:
                table_count += 1
                frames.append([table_count, 0, 0])
            elif local == "tr" and frames and not selfc:
                frames[-1][1] += 1
                frames[-1][2] = 0
            elif local == "tc" and frames and not selfc:
                frames[-1][2] += 1
        else:
            para = stack[-1]
            if local == "tab":
                if tabs_depth == 0 and del_depth == 0:
                    para.add_fixed("\t")
                    add_text_piece(para, "\t")
            elif local == "tabs":
                if not selfc:
                    tabs_depth += 1
            elif local == "br" or local == "cr":
                if del_depth == 0 and tabs_depth == 0:
                    para.add_fixed("\n")
                    add_text_piece(para, "\n")
            elif local == "noBreakHyphen":
                if del_depth == 0:
                    para.add_fixed("-", protected=True)
                    add_text_piece(para, "-")
            elif local in ("del", "moveFrom"):
                if not selfc:
                    del_depth += 1
            elif local == "pPrChange":
                if not selfc:
                    ppr_change += 1
            elif local == "pStyle":
                if ppr_change == 0:
                    v = _attr(s, "val")
                    if v:
                        para.style_id = v
            elif local == "numId":
                if ppr_change == 0:
                    v = _attr(s, "val")
                    if v is not None and v != "0":
                        para.numbered = True
            elif local == "hyperlink":
                link = {"text": "", "rid": _attr(s, "id"), "anchor": _attr(s, "anchor")}
                if selfc:
                    para.links.append(link)
                else:
                    link_count += 1
                    hl_stack.append((link, para, link_count))
            elif local == "tbl" and not selfc:
                table_count += 1
                frames.append([table_count, 0, 0])
            elif local == "tr" and frames and not selfc:
                frames[-1][1] += 1
                frames[-1][2] = 0
            elif local == "tc" and frames and not selfc:
                frames[-1][2] += 1
    # Paragraphs left open (damaged XML) get a best-effort end so callers do not crash.
    for para in stack:
        if para.end is None:
            para.close_start = para.end = len(xml)
    return paras


def _read_part(zf, name):
    try:
        return zf.read(name)
    except KeyError:
        return None


def _decode(data):
    return data.decode("utf-8")


def load_xml(path):
    """Read word/document.xml from the .docx as text. Raises ValueError with a plain message."""
    try:
        zf = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError) as e:
        raise ValueError("This does not look like a Word .docx file (%s)." % e)
    with zf:
        data = _read_part(zf, DOC_PART)
        if data is None:
            raise ValueError("This .docx has no word/document.xml, so there is no body text to read.")
    try:
        return _decode(data)
    except UnicodeDecodeError:
        raise ValueError("word/document.xml is not UTF-8 text, which this tool cannot handle.")


def _style_names(zf):
    names, default = {}, None
    data = _read_part(zf, STYLES_PART)
    if not data:
        return names, default
    try:
        root = ET.fromstring(data)
    except ET.ParseError:
        return names, default
    W = "{%s}" % W_NS
    for st in root.iter(W + "style"):
        sid = st.get(W + "styleId")
        nm = st.find(W + "name")
        name = nm.get(W + "val") if nm is not None else None
        if sid:
            names[sid] = name or sid
        if st.get(W + "type") == "paragraph" and st.get(W + "default") in ("1", "true") and sid:
            default = sid
    return names, default


def _rels(zf):
    out = {}
    data = _read_part(zf, RELS_PART)
    if not data:
        return out
    try:
        root = ET.fromstring(data)
    except ET.ParseError:
        return out
    for r in root:
        rid = r.get("Id")
        if rid:
            out[rid] = r.get("Target") or ""
    return out


def _pretty_style(name):
    if name and name == name.lower():
        return name[0].upper() + name[1:]
    return name


def _kind(style_name, style_id, numbered, table):
    for s in (style_name or "", style_id or ""):
        sl = s.lower().replace(" ", "")
        m = re.match(r"heading([1-9])$", sl)
        if m and int(m.group(1)) <= 6:
            return "heading" + m.group(1)
        if sl == "title":
            return "title"
    if table:
        return "table"
    sl = (style_name or "").lower()
    if numbered or sl.startswith("list"):
        return "list"
    return "text"


def build_items(xml, zf=None):
    """Turn the scanned paragraphs into record dicts. zf (an open ZipFile) gives styles and links."""
    paras = scan(xml)
    names, default = ({}, None)
    rels = {}
    if zf is not None:
        names, default = _style_names(zf)
        rels = _rels(zf)
    items = []
    for p in paras:
        sid = p.style_id or default
        raw = names.get(sid) if sid else None
        style = _pretty_style(raw) if raw else (sid or "Normal")
        links = []
        for lk in p.links:
            url = ""
            if lk["rid"]:
                url = rels.get(lk["rid"], "")
            if lk["anchor"]:
                url = (url + "#" + lk["anchor"]) if url else "#" + lk["anchor"]
            links.append({"text": lk["text"], "url": url})
        table = None
        if p.table:
            table = {"table": p.table[0], "row": p.table[1], "col": p.table[2]}
        items.append({
            "index": p.index,
            "style": style,
            "kind": _kind(raw, p.style_id, p.numbered, p.table),
            "table": table,
            "text": p.text,
            "links": links,
        })
    return items


def extract_items(path):
    """Public: list of paragraph records (dicts) for a .docx path. Raises ValueError if unreadable."""
    xml = load_xml(path)
    with zipfile.ZipFile(path) as zf:
        return build_items(xml, zf)


def _where(it):
    t = it["table"]
    if t:
        return "Table %d r%dc%d" % (t["table"], t["row"], t["col"])
    return it["style"]


def render_default(items, links=False):
    lines = []
    for it in items:
        if it["text"].strip():
            lines.append("[%d] (%s) %s" % (it["index"], _where(it), it["text"].replace("\n", " ⏎ ")))
    if links:
        for it in items:
            for lk in it["links"]:
                lines.append('[%d] "%s" -> %s' % (it["index"], lk["text"].replace("\n", " "), lk["url"]))
    return "\n".join(lines)


def render_md(items, with_index=False):
    blocks = []
    cell_group = []

    def flush_cells():
        if cell_group:
            blocks.append("\n".join(cell_group))
            del cell_group[:]

    for it in items:
        text = it["text"].replace("\t", " ")
        if not text.strip():
            continue
        kind = it["kind"]
        m = re.match(r"heading(\d)$", kind)
        if kind == "title" or m:
            lines = [" ".join(l.strip() for l in text.split("\n") if l.strip())]
            prefix = "#" * (int(m.group(1)) if m else 1) + " "
        elif kind == "list":
            lines = text.split("\n")
            prefix = "- "
        else:
            lines = text.split("\n")
            prefix = ""
        rendered = [prefix + l.strip() for l in lines if l.strip()]
        if not rendered:
            continue
        body = "\n".join(rendered)
        if with_index:
            body = "<!-- p%d -->\n%s" % (it["index"], body)
        if it["table"]:
            cell_group.append(body)
        else:
            flush_cells()
            blocks.append(body)
    flush_cells()
    return "\n\n".join(blocks)


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        sys.stdout.write("Could not read the options: %s\n" % message)
        sys.exit(0)


def main(argv=None):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = _Parser(description="List the numbered paragraphs of a .docx file.")
    ap.add_argument("file")
    ap.add_argument("--md", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--links", action="store_true")
    ap.add_argument("--md-index", action="store_true")
    args = ap.parse_args(argv)
    try:
        items = extract_items(args.file)
    except ValueError as e:
        print(str(e))
        return 0
    except Exception as e:  # never crash on a damaged file
        print("Could not read this file: %s" % e)
        return 0
    if args.json:
        print(json.dumps(items, ensure_ascii=False, indent=1))
    elif args.md:
        print(render_md(items, args.md_index))
    else:
        print(render_default(items, args.links))
    if args.json:
        return 0
    n = len(items)
    m = sum(1 for it in items if it["text"].strip())
    sys.stdout.flush()
    sys.stderr.write("-- %d paragraphs, %d with text\n" % (n, m))
    return 0


if __name__ == "__main__":
    sys.exit(main())
