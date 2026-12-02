#!/usr/bin/env python3
"""lt_check.py - optional LanguageTool check, run locally.

Usage:
    lt_check.py FILE [--variant en-GB|en-US] [--ignore TERM ...] [--public-api]

Needs Java 17+ and the language-tool-python package. If either is missing the script prints
install steps and exits 0. By default it uses a LOCAL LanguageTool server, so your text stays on
this machine. --public-api sends the text to a third-party server: use it only when the client
allows that. Python 3.9+. Exits 0 always.
"""
import argparse
import re
import subprocess
import sys

INSTALL = """LanguageTool is not available on this machine. This check is optional; check_copy.py and the manual pass still work.

To enable it:
  1. Install Java 17 or newer:      brew install openjdk
     Then link it as brew's caveat says, usually:
                                    sudo ln -sfn "$(brew --prefix openjdk)/libexec/openjdk.jdk" /Library/Java/JavaVirtualMachines/openjdk.jdk
  2. Install the Python wrapper:    pip3 install language-tool-python
  3. Run this script again. The first run downloads the LanguageTool server (about 250 MB) to
     ~/.cache/language_tool_python, then works offline.

Reason: %s"""


def strip_markup(text):
    text = re.sub(r"```.*?```", lambda m: " " * len(m.group()), text, flags=re.S)
    text = re.sub(r"`[^`\n]*`", lambda m: " " * len(m.group()), text)
    text = re.sub(r"(?:https?://|www\.)\S+", lambda m: " " * len(m.group()), text)
    text = re.sub(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", lambda m: " " * len(m.group()), text)
    text = re.sub(r"(?<=\])\([^)\n]*\)", lambda m: " " * len(m.group()), text)
    return text


def java_ok():
    try:
        r = subprocess.run(["java", "-version"], capture_output=True, text=True, timeout=20)
    except Exception as exc:
        return False, "java not found (%s)" % exc
    if r.returncode != 0:
        return False, "java is not installed or not linked (macOS stub says: %s)" % (r.stderr or r.stdout).strip().splitlines()[0:1]
    m = re.search(r'version "(\d+)', r.stderr + r.stdout)
    if m and int(m.group(1)) < 17:
        return False, "Java %s found, 17 or newer is needed" % m.group(1)
    return True, ""


def main():
    ap = argparse.ArgumentParser(description="Optional LanguageTool check (local by default).")
    ap.add_argument("file")
    ap.add_argument("--variant", default="en-GB", choices=["en-GB", "en-US"])
    ap.add_argument("--ignore", nargs="*", default=[], metavar="TERM")
    ap.add_argument("--public-api", action="store_true", help="send text to the public LanguageTool API (leaves this machine)")
    args = ap.parse_args()
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    try:
        import language_tool_python  # type: ignore
    except ImportError:
        print(INSTALL % "the Python package language_tool_python is not installed")
        return 0
    if not args.public_api:
        ok, why = java_ok()
        if not ok:
            print(INSTALL % why)
            return 0
    try:
        with open(args.file, "r", encoding="utf-8") as fh:
            raw = fh.read()
    except Exception as exc:
        print("Could not read %s: %s" % (args.file, exc))
        return 0
    text = strip_markup(raw)
    try:
        if args.public_api:
            print("WARNING: --public-api sends this text to a third-party server. It leaves this machine.", file=sys.stderr)
            tool = language_tool_python.LanguageToolPublicAPI(args.variant)
        else:
            tool = language_tool_python.LanguageTool(args.variant)
        matches = tool.check(text)
    except Exception as exc:
        print(INSTALL % ("LanguageTool failed to start: %s" % exc))
        return 0
    ignore = [t.lower() for t in args.ignore]
    count = 0
    for m in matches:
        frag = text[m.offset:m.offset + m.errorLength]
        is_spell = "TYPO" in (m.ruleId or "") or "MORFOLOGIK" in (m.ruleId or "") or "SPELL" in (m.ruleId or "")
        if is_spell and any(t in frag.lower() for t in ignore):
            continue
        line = text.count("\n", 0, m.offset) + 1
        reps = ", ".join(m.replacements[:4]) if m.replacements else "-"
        print("L%d: \"%s\"  [%s] %s -> %s" % (line, frag, m.ruleId, m.message, reps))
        count += 1
    print("LanguageTool hits: %d (leads to check)" % count)
    try:
        tool.close()
    except Exception:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
