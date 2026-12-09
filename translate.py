#!/usr/bin/env python3
"""
Translate res/values/strings.xml into every res/values-XX/strings.xml of an Android project.

Run from your project's root folder:
    python translate.py                  fill all existing values-XX folders
    python translate.py hi fr de zh-CN   also create these languages
    python translate.py --force          re-translate everything
    python translate.py --res path/to/res

Only strings missing from a language file are added; your existing translations and file
formatting are kept. Skips translatable="false" and @string/ references. Keeps %s, %1$d, \\n,
<b> tags and {placeholders} untouched. Needs Python 3.8+, no packages, no API key.
"""
import argparse
import glob
import html
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

SOURCE_LANG = "auto"

# Pieces that must never be translated: format args, escapes, tags, {placeholders}
KEEP = re.compile(r"(%(?:\d+\$)?[-#+0,(]*\d*(?:\.\d+)?[a-zA-Z%]|\\[nt@?]|\\u[0-9a-fA-F]{4}"
                  r"|<!\[CDATA\[.*?\]\]>|<[^>]+>|\{[^}]*\})", re.S)
LANG_DIR = re.compile(r"^values-([a-z]{2,3})(?:-r([A-Z]{2}))?$")  # ignores values-night, values-v21 ...
ANDROID_TO_GOOGLE = {"in": "id", "iw": "he", "ji": "yi"}
COMMENT = re.compile(r"<!--.*?-->", re.S)
ELEMENT = re.compile(r"<(string|string-array|plurals)(?=[\s>])([^>]*?)>(.*?)</\1\s*>", re.S)
ITEM = re.compile(r"(<item\b[^>]*>)(.*?)(</item\s*>)", re.S)
NAME = re.compile(r'\bname\s*=\s*"([^"]+)"')


def translate_text(text, to):
    # shortcut: Google Translate's free public endpoint (no key); if it rate-limits you, wait and rerun.
    url = ("https://translate.googleapis.com/translate_a/single?client=gtx&dt=t&sl=%s&tl=%s&q=%s"
           % (SOURCE_LANG, to, urllib.parse.quote(text)))
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    for attempt in range(1, 5):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                data = json.loads(r.read().decode("utf-8"))
            return "".join(part[0] for part in data[0] if part[0])
        except Exception:
            if attempt == 4:
                raise
            time.sleep(5 * attempt)


def translate_many(texts, to, translate=translate_text):
    """Translate many short texts in few requests: one text per line, ~1500 chars per request."""
    done, batch = {}, []
    for t in list(texts) + [None]:
        if batch and (t is None or sum(len(b) + 1 for b in batch) + len(t) > 1500):
            lines = translate("\n".join(batch), to).split("\n")
            if len(lines) == len(batch):
                done.update(zip(batch, (l.strip() for l in lines)))
            else:  # Google merged or split lines: fall back to one request per text
                done.update((b, translate(b, to)) for b in batch)
            batch = []
        if t is not None:
            batch.append(t)
    return done


def translate_xml(content, to, translate=translate_text):
    """Translate the inner XML of one <string>/<item>, leaving protected pieces as they are."""
    parts = KEEP.split(content)
    out = []
    for i, p in enumerate(parts):
        if i % 2 or not re.search(r"[^\W\d_]", p):  # odd index = protected piece; skip text without letters
            out.append(p)
            continue
        lead, core, trail = re.match(r"^(\s*)(.*?)(\s*)$", p, re.S).groups()
        plain = re.sub(r"\s+", " ", re.sub(r"\\(['\"])", r"\1", html.unescape(core)))
        t = translate(plain, to)
        t = t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        t = re.sub(r"(['\"])", r"\\\1", t)
        out.append(lead + t + trail)
    return "".join(out)


def translate_element(tag, attrs, body, to, translate=translate_text):
    """Return the translated element as XML text, or raise if the result is not valid XML."""
    attrs = re.sub(r'\s+tools:[\w-]+\s*=\s*"[^"]*"', "", attrs)  # tools: needs an xmlns the target may lack
    if tag == "string":
        if not body.strip().startswith("@"):
            body = translate_xml(body, to, translate)
    else:
        body = ITEM.sub(lambda m: m.group(1) + (m.group(2) if m.group(2).strip().startswith("@")
                        else translate_xml(m.group(2), to, translate)) + m.group(3), body)
    xml = "<%s%s>%s</%s>" % (tag, attrs, body, tag)
    ET.fromstring(xml)  # throws if the translation broke the XML
    return xml


def find_res(arg):
    if arg:
        return arg
    if os.path.isfile(os.path.join("app", "src", "main", "res", "values", "strings.xml")):
        return os.path.join("app", "src", "main", "res")
    found = [os.path.dirname(os.path.dirname(f)) for f in
             glob.glob(os.path.join("**", "src", "main", "res", "values", "strings.xml"), recursive=True)
             if os.sep + "build" + os.sep not in f]
    if len(found) == 1:
        return found[0]
    if found:
        sys.exit("Several modules found, pick one with --res:\n  " + "\n  ".join(found))
    sys.exit("No res/values/strings.xml found. Run this from your Android project's root folder, or use --res.")


def main():
    global SOURCE_LANG
    ap = argparse.ArgumentParser(description="Translate Android strings.xml into every values-XX folder.")
    ap.add_argument("languages", nargs="*", help="language codes to add, e.g. hi fr de zh-CN pt-BR")
    ap.add_argument("--res", help="path to the res folder (default: found automatically)")
    ap.add_argument("--from", dest="source", default="auto", help="source language code (default: auto-detect)")
    ap.add_argument("--force", action="store_true", help="re-translate strings that already exist")
    args = ap.parse_args()
    SOURCE_LANG = args.source

    res = find_res(args.res)
    with open(os.path.join(res, "values", "strings.xml"), encoding="utf-8-sig") as f:
        source = COMMENT.sub("", f.read())

    for code in args.languages:  # zh-CN -> values-zh-rCN
        for c in re.split(r"[,\s]+", code):
            if c:
                os.makedirs(os.path.join(res, "values-" + re.sub(r"^([a-zA-Z]+)[-_]([a-zA-Z]+)$", r"\1-r\2", c)),
                            exist_ok=True)

    dirs = sorted(d for d in os.listdir(res) if LANG_DIR.match(d) and os.path.isdir(os.path.join(res, d)))
    if not dirs:
        print("No language folders yet. Add some, e.g.:  python translate.py hi fr de")
    for d in dirs:
        lang, region = LANG_DIR.match(d).groups()
        to = ANDROID_TO_GOOGLE.get(lang, lang) + ("-" + region if region else "")
        path = os.path.join(res, d, "strings.xml")
        if os.path.isfile(path):
            with open(path, encoding="utf-8-sig") as f:
                dest = f.read()
        else:
            dest = '<?xml version="1.0" encoding="utf-8"?>\n<resources>\n</resources>\n'
        dest = re.sub(r"<resources([^>]*)/>", r"<resources\1>\n</resources>", dest)
        existing = {NAME.search(m.group(2)).group(1): m.group(0)
                    for m in ELEMENT.finditer(COMMENT.sub("", dest)) if NAME.search(m.group(2))}

        print("%s (%s)..." % (d, to), end=" ", flush=True)
        todo = []
        for m in ELEMENT.finditer(source):
            tag, attrs, body = m.groups()
            name = NAME.search(attrs)
            if name and not re.search(r'translatable\s*=\s*"false"', attrs) \
                    and (args.force or name.group(1) not in existing):
                todo.append((name.group(1), tag, attrs, body))

        # Pass 1 collects the texts, one batched lookup translates them, pass 2 builds the XML.
        texts = set()
        for _, tag, attrs, body in todo:
            try:
                translate_element(tag, attrs, body, to, lambda t, _: texts.add(t) or t)
            except Exception:
                pass  # reported in pass 2
        try:
            translated = translate_many(sorted(texts), to)
        except Exception as e:
            print("failed: %s (wait a few minutes and run again)" % e)
            continue

        done = failed = 0
        for name, tag, attrs, body in todo:
            try:
                new = translate_element(tag, attrs, body, to, lambda t, _: translated[t])
            except Exception as e:
                print("\n  skipped '%s': %s" % (name, e), end="")
                failed += 1
                continue
            if name in existing:
                dest = dest.replace(existing[name], new, 1)
            else:
                end = dest.rfind("</resources>")
                dest = dest[:end] + "    " + new + "\n" + dest[end:]
            done += 1
        if done:
            with open(path, "w", encoding="utf-8", newline="") as f:
                f.write(dest)
        print("%d translated%s" % (done, ", %d skipped" % failed if failed else ""))
    print("Done.")


if __name__ == "__main__":
    main()
