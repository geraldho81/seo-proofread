#!/usr/bin/env python3
"""fetch_page.py - get a live web page's own words, exactly as published.

Usage:
    fetch_page.py URL [--out FILE] [--timeout 20]

Prints, in this order: "URL: ...", "Meta title: ...", "Meta description: ...", then the body in
document order (headings as markdown #, paragraphs, list items as "- ", table cells joined with
" | ", blockquotes as "> ", button text and CTA links as "CTA: ...", image alt text as
"Alt text: ...", inline links as [anchor](href)) and a last line "-- N words of body text".

The body is the <main> element, else the <article> element(s), else the whole <body> without
nav, header, footer, aside, form, script, style, noscript, svg and cookie or consent banners
(elements whose id or class holds cookie, consent, gdpr, banner, popup, modal or newsletter; an
element that holds an <h1> is kept even then, so a hero banner is not lost).

No model reads or rewrites the text, so the words are the published ones. If the page cannot be
read, or holds under 50 words of text (usually built with JavaScript), one plain message says
so and what to do. Python 3.9, standard library only. Exits 0 always.
"""
import argparse
import gzip
import html.parser
import re
import sys
import urllib.error
import urllib.request
import zlib

sys.setrecursionlimit(10000)

UA = "Mozilla/5.0 (compatible; page-text-reader)"
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param",
        "source", "track", "wbr"}
ALWAYS_OUT = {"script", "style", "noscript", "svg", "template", "head", "nav", "aside", "form",
              "iframe", "canvas", "select", "textarea"}
BANNER_RE = re.compile(r"cookie|consent|gdpr|banner|popup|modal|newsletter", re.I)
CTA_RE = re.compile(r"(^|[\s_-])(btn|button|cta)([\s_-]|$)", re.I)
HEADING_RE = re.compile(r"h([1-6])$")
BLOCK = {"address", "article", "aside", "blockquote", "body", "dd", "details", "div", "dl", "dt",
         "fieldset", "figcaption", "figure", "footer", "h1", "h2", "h3", "h4", "h5", "h6", "header",
         "hr", "li", "main", "nav", "ol", "p", "pre", "section", "summary", "table", "tbody",
         "td", "tfoot", "th", "thead", "tr", "ul"}
CLOSES_P = BLOCK - {"td", "th", "tr", "tbody", "thead", "tfoot", "li"} | {"li"}


class Node(object):
    __slots__ = ("tag", "attrs", "children", "parent", "text")

    def __init__(self, tag, attrs=None, parent=None, text=None):
        self.tag = tag
        self.attrs = attrs or {}
        self.children = []
        self.parent = parent
        self.text = text


class TreeBuilder(html.parser.HTMLParser):
    def __init__(self):
        html.parser.HTMLParser.__init__(self, convert_charrefs=True)
        self.root = Node("#root")
        self.cur = self.root

    def _open_tags(self):
        n = self.cur
        while n is not None and n.tag != "#root":
            yield n
            n = n.parent

    def _close_to(self, names, stop):
        for n in self._open_tags():
            if n.tag in stop:
                return
            if n.tag in names:
                self.cur = n.parent
                return

    def handle_starttag(self, tag, attrs):
        d = {}
        for k, v in attrs:
            d[k] = v if v is not None else ""
        if tag == "li":
            self._close_to({"li"}, {"ul", "ol"})
        elif tag in ("td", "th"):
            self._close_to({"td", "th"}, {"table", "tr"})
        elif tag == "tr":
            self._close_to({"tr"}, {"table"})
        elif tag in CLOSES_P:
            if self.cur.tag == "p":
                self.cur = self.cur.parent
        node = Node(tag, d, self.cur)
        self.cur.children.append(node)
        if tag not in VOID:
            self.cur = node

    def handle_startendtag(self, tag, attrs):
        d = {}
        for k, v in attrs:
            d[k] = v if v is not None else ""
        node = Node(tag, d, self.cur)
        self.cur.children.append(node)

    def handle_endtag(self, tag):
        if tag in VOID:
            return
        n = self.cur
        while n is not None and n.tag != "#root":
            if n.tag == tag:
                self.cur = n.parent
                return
            n = n.parent

    def handle_data(self, data):
        self.cur.children.append(Node("#text", text=data, parent=self.cur))


def parse_tree(html_text):
    b = TreeBuilder()
    b.feed(html_text)
    b.close()
    return b.root


def walk(node):
    yield node
    for c in node.children:
        for x in walk(c):
            yield x


def find_first(node, tag):
    for n in walk(node):
        if n.tag == tag:
            return n
    return None


def ws(s):
    return re.sub(r"\s+", " ", s).strip()


def node_text_plain(node):
    return "".join(n.text for n in walk(node) if n.tag == "#text" and n.text)


def has_tag(node, tag):
    return any(n.tag == tag for n in walk(node))


def is_banner(node):
    ident = "%s %s" % (node.attrs.get("id", ""), node.attrs.get("class", ""))
    if node.attrs.get("role") in ("dialog", "alertdialog") and re.search(r"cookie|consent", ident, re.I):
        return True
    if not BANNER_RE.search(ident):
        return False
    return not has_tag(node, "h1")


def is_cta(node):
    if node.tag == "button":
        return True
    if node.tag == "a":
        if node.attrs.get("role") == "button":
            return True
        return bool(CTA_RE.search(node.attrs.get("class", "")))
    if node.tag == "input" and node.attrs.get("type") in ("button", "submit"):
        return True
    return False


class Renderer(object):
    def __init__(self, in_main):
        self.out = []          # (kind, text)
        self.in_main = in_main  # header is allowed inside main or article

    def excluded(self, node):
        t = node.tag
        if t in ALWAYS_OUT:
            return True
        if t in ("header", "footer") and not self.in_main:
            return True
        if t == "footer":
            return True
        if node.attrs.get("hidden") is not None or node.attrs.get("aria-hidden") == "true" \
                and node.tag not in ("svg",):
            return True
        return is_banner(node)

    # ---- inline text of a subtree, links as markdown
    def inline(self, node):
        parts = []
        for c in node.children:
            if c.tag == "#text":
                parts.append(c.text or "")
            elif self.excluded(c):
                continue
            elif c.tag == "br":
                parts.append(" ")
            elif c.tag == "img":
                continue
            elif c.tag == "a":
                inner = ws(self.inline(c))
                href = c.attrs.get("href", "").strip()
                if inner and href and not href.lower().startswith("javascript:"):
                    parts.append("[%s](%s)" % (inner, href))
                else:
                    parts.append(inner)
            elif c.tag in BLOCK or c.tag in ("button",):
                parts.append(" %s " % self.inline(c))
            else:
                parts.append(self.inline(c))
        return "".join(parts)

    def emit(self, kind, text):
        text = ws(text)
        if text:
            self.out.append((kind, text))

    def a_is_container(self, node):
        for n in walk(node):
            if n is not node and (n.tag in BLOCK or n.tag in ("img", "button")):
                return True
        return False

    def flow(self, node, prefix="", kind="p", depth=0):
        """Walk the children of node, emitting lines. Inline runs are gathered in a buffer."""
        buf = []

        def flush(k=None, pre=None):
            text = "".join(buf)
            del buf[:]
            if ws(text):
                self.emit(k or kind, (pre if pre is not None else prefix) + ws(text))

        for c in node.children:
            if c.tag == "#text":
                buf.append(c.text or "")
                continue
            if self.excluded(c):
                continue
            t = c.tag
            if t == "br":
                buf.append(" ")
            elif t == "img":
                alt = ws(c.attrs.get("alt", ""))
                if alt:
                    flush()
                    self.emit("alt", "Alt text: " + alt)
            elif is_cta(c):
                flush()
                label = ws(self.inline(c)) or ws(c.attrs.get("value", "")) or ws(c.attrs.get("aria-label", ""))
                label = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", label)
                if label:
                    self.emit("cta", "CTA: " + label)
            elif t == "a" and not self.a_is_container(c):
                buf.append(self._link_md(c))
            elif t == "a":
                flush()
                self.flow(c, prefix, kind, depth)
            elif HEADING_RE.match(t):
                flush()
                text = ws(self.inline(c))
                if text:
                    self.out.append(("h", "#" * int(t[1]) + " " + text))
            elif t in ("ul", "ol"):
                flush()
                self.list_(c, depth)
            elif t == "li":
                flush()
                self.list_item(c, depth)
            elif t == "table":
                flush()
                self.table(c)
            elif t == "blockquote":
                flush()
                sub = Renderer(self.in_main)
                sub.flow(c, "", "q")
                for k, x in sub.out:
                    self.out.append(("q", "> " + x))
            elif t in ("pre",):
                flush()
                self.emit("p", self.inline(c))
            elif t in BLOCK:
                flush()
                if t == "p":
                    self.flow_block_p(c, prefix, kind)
                else:
                    self.flow(c, prefix, kind, depth)
            else:
                # inline element (span, strong, em, ...): may still hold images or CTAs
                if any(n.tag in ("img", "button") or is_cta(n) or HEADING_RE.match(n.tag) or n.tag in BLOCK
                       for n in walk(c) if n is not c):
                    flush()
                    self.flow(c, prefix, kind, depth)
                else:
                    buf.append(self.inline(c))
        flush()

    def _link_md(self, c):
        inner = ws(self.inline(c))
        href = c.attrs.get("href", "").strip()
        if inner and href and not href.lower().startswith("javascript:"):
            return "[%s](%s)" % (inner, href)
        return inner

    def flow_block_p(self, node, prefix, kind):
        self.flow(node, prefix, "p")

    def list_(self, node, depth):
        for c in node.children:
            if c.tag == "li":
                self.list_item(c, depth)
            elif c.tag in ("ul", "ol"):
                self.list_(c, depth + 1)

    def list_item(self, node, depth):
        if self.excluded(node):
            return
        sub = Renderer(self.in_main)
        sub.flow(node, "", "item", depth + 1)
        pre = "  " * depth + "- "
        first = True
        for k, x in sub.out:
            if k in ("item", "p") and first:
                self.out.append(("li", pre + x))
                first = False
            elif k in ("item", "p"):
                self.out.append(("li", "  " * depth + "  " + x))
            else:
                self.out.append((k, x))

    def table(self, node):
        for tr in walk(node):
            if tr.tag != "tr":
                continue
            cells = []
            for c in tr.children:
                if c.tag in ("td", "th") and not self.excluded(c):
                    txt = ws(self.inline(c))
                    if txt:
                        cells.append(txt)
            if cells:
                self.out.append(("row", " | ".join(cells)))


def find_scope(body):
    mains = [n for n in walk(body) if n.tag == "main"]
    if mains:
        return mains[:1], True
    arts = [n for n in walk(body) if n.tag == "article"]
    if arts:
        # keep only top-level articles (not nested inside another article)
        top = [a for a in arts if not any(p is not a and p in arts for p in _ancestors(a))]
        return top, True
    return [body], False


def _ancestors(n):
    n = n.parent
    while n is not None:
        yield n
        n = n.parent


def meta_content(root, key, attr="name"):
    for n in walk(root):
        if n.tag == "meta" and (n.attrs.get(attr, "") or "").lower() == key:
            return ws(n.attrs.get("content", ""))
    return ""


def title_of(root):
    for n in walk(root):
        if n.tag == "title":
            if any(a.tag == "svg" for a in _ancestors(n)):
                continue
            return ws(node_text_plain(n))
    return ""


def body_lines(root):
    body = find_first(root, "body") or root
    scopes, in_main = find_scope(body)
    r = Renderer(in_main)
    for s in scopes:
        r.flow(s)
    return r.out


def count_words(lines):
    n = 0
    for kind, text in lines:
        if kind in ("alt", "cta"):
            continue
        t = re.sub(r"\]\([^)]*\)", "", text).replace("[", "")
        t = re.sub(r"^\s*(#+ |> |- )", "", t)
        t = t.replace(" | ", " ")
        cjk = len(re.findall(r"[㐀-鿿豈-﫿぀-ヿ가-힯]", t))
        t2 = re.sub(r"[㐀-鿿豈-﫿぀-ヿ가-힯]", " ", t)
        n += cjk + len([w for w in t2.split() if re.search(r"\w", w)])
    return n


def join_lines(lines):
    out, prev = [], None
    for kind, text in lines:
        if out:
            tight = (kind == prev and kind in ("li", "row", "alt", "cta")) or \
                    (kind == "li" and prev == "li") or (kind == "row" and prev == "row")
            out.append("\n" if tight else "\n\n")
        out.append(text)
        prev = kind
    return "".join(out)


def build_output(html_text, url=""):
    """Returns (text, body_word_count)."""
    root = parse_tree(html_text)
    lines = body_lines(root)
    words = count_words(lines)
    desc = meta_content(root, "description") or meta_content(root, "og:description", "property")
    head = ["URL: %s" % url, "Meta title: %s" % title_of(root), "Meta description: %s" % desc]
    text = "\n".join(head) + "\n\n" + join_lines(lines) + "\n\n-- %d words of body text" % words
    return text, words


def decode_body(raw, header_charset=None):
    cs = header_charset
    if not cs:
        m = re.search(br"<meta[^>]+charset\s*=\s*[\"']?\s*([\w.:-]+)", raw[:6000], re.I)
        if m:
            cs = m.group(1).decode("ascii", "replace")
    for name in (cs, "utf-8"):
        if not name:
            continue
        try:
            return raw.decode(name, errors="replace")
        except LookupError:
            continue
    return raw.decode("utf-8", errors="replace")


def fetch(url, timeout=20):
    """Returns (html_text, error_message)."""
    req = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.5",
        "Accept-Encoding": "gzip, deflate",
        "Accept-Language": "en",
    })
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read(15 * 1024 * 1024)
            enc = (resp.headers.get("Content-Encoding") or "").lower()
            ctype = resp.headers.get("Content-Type") or ""
            charset = resp.headers.get_content_charset()
    except urllib.error.HTTPError as e:
        return None, "Could not read this page (HTTP %d)." % e.code
    except urllib.error.URLError as e:
        return None, "Could not read this page (%s)." % (getattr(e, "reason", e),)
    except Exception as e:
        return None, "Could not read this page (%s)." % e
    try:
        if "gzip" in enc:
            raw = gzip.decompress(raw)
        elif "deflate" in enc:
            try:
                raw = zlib.decompress(raw)
            except zlib.error:
                raw = zlib.decompress(raw, -zlib.MAX_WBITS)
    except Exception as e:
        return None, "Could not read this page (the reply could not be unpacked: %s)." % e
    if ctype and not re.search(r"html|xml|text", ctype, re.I):
        return None, "Could not read this page (it is %s, not a web page)." % ctype.split(";")[0]
    return decode_body(raw, charset), None


FALLBACK = "Use the web fetch tool or paste the page text."


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        sys.stdout.write("Could not read the options: %s\n" % message)
        sys.exit(0)


def main(argv=None):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = _Parser(description="Print a web page's text as published.")
    ap.add_argument("url")
    ap.add_argument("--out")
    ap.add_argument("--timeout", type=float, default=20)
    args = ap.parse_args(argv)
    url = args.url.strip()
    if not re.match(r"^[a-z][a-z0-9+.-]*://", url, re.I):
        url = "https://" + url
    if not url.lower().startswith(("http://", "https://")):
        print("Could not read this page (only http and https addresses work). " + FALLBACK)
        return 0
    page, err = fetch(url, args.timeout)
    if err:
        print("%s %s" % (err, FALLBACK))
        return 0
    try:
        text, words = build_output(page, url)
    except Exception as e:
        print("Could not read this page (%s). %s" % (e, FALLBACK))
        return 0
    if words < 50:
        print("Could not read this page: only %d words of text were in the page source, which usually "
              "means the text is added by JavaScript. %s" % (words, FALLBACK))
        return 0
    print(text)
    if args.out:
        try:
            with open(args.out, "w", encoding="utf-8") as f:
                f.write(text + "\n")
        except OSError as e:
            print("Could not save %s: %s" % (args.out, e))
    return 0


if __name__ == "__main__":
    sys.exit(main())
