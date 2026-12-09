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
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

VERSION = "1.3"
LATEST = "https://raw.githubusercontent.com/wonderumang0601/LocalizationHelper/main/translate.py"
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


def _get_json(url, text, to):
    req = urllib.request.Request(url % (SOURCE_LANG, to, urllib.parse.quote(text)),
                                 headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


def _google_a(text, to):
    data = _get_json("https://translate.googleapis.com/translate_a/single?client=gtx&dt=t&sl=%s&tl=%s&q=%s", text, to)
    return "".join(part[0] for part in data[0] if part[0])


def _google_b(text, to):
    data = _get_json("https://clients5.google.com/translate_a/t?client=dict-chrome-ex&sl=%s&tl=%s&q=%s", text, to)
    return data[0][0] if isinstance(data[0], list) else data[0]


# shortcut: Google Translate's free public endpoints (no key), rate-limited separately; for heavy use
# switch to the official Cloud Translation API.
PROVIDERS = [_google_a, _google_b]


def translate_text(text, to):
    """Try each endpoint; if all are rate-limited, wait and retry on its own (about 8 minutes in total)."""
    for wait in (0, 30, 60, 120, 240):
        if wait:
            print("\n  Google is busy, retrying in %d seconds..." % wait, flush=True)
            time.sleep(wait)
        for provider in list(PROVIDERS):
            try:
                result = provider(text, to)
                time.sleep(0.3)  # stay gentle so we don't get rate-limited in the first place
                return result
            except Exception as e:
                error = e
                PROVIDERS.append(PROVIDERS.pop(0))  # start with the other endpoint next time
        if not isinstance(error, urllib.error.HTTPError):
            break  # no internet etc: waiting won't help
    raise error


def translate_many(texts, to, translate=translate_text, progress=None):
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
            if progress:
                progress(len(done), len(texts))
        if t is not None:
            batch.append(t)
    return done


def translate_xml(content, to, translate=translate_text):
    """Translate the inner XML of one <string>/<item>, leaving protected pieces as they are."""
    lead, core, trail = re.match(r"^(\s*)(.*?)(\s*)$", content, re.S).groups()
    parts = KEEP.split(core)  # odd index = protected piece
    if not any(re.search(r"[^\W\d_]", p) for p in parts[::2]):
        return content  # no letters: nothing to translate

    def plain(t):  # XML/Android escaped -> normal text
        return re.sub(r"\s+", " ", re.sub(r"\\(['\"])", r"\1", html.unescape(t)))

    def escaped(t):  # normal text -> XML/Android escaped
        t = t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        return re.sub(r"(['\"])", r"\\\1", t)

    # Send the whole sentence with {1} {3}... standing in for the protected pieces,
    # so the translator can move them to where they belong in the target language.
    sent = "".join("{%d}" % i if i % 2 else plain(p) for i, p in enumerate(parts))
    got = re.split(r"\{(\d+)\}", translate(sent, to))
    if sorted(got[1::2], key=int) == [str(i) for i in range(1, len(parts), 2)]:
        out = [parts[int(p)] if i % 2 else escaped(p) for i, p in enumerate(got)]
    else:  # a marker got lost or duplicated: translate the text pieces one by one instead
        out = [p if i % 2 or not re.search(r"[^\W\d_]", p) else escaped(translate(plain(p), to))
               for i, p in enumerate(parts)]
    return lead + "".join(out) + trail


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
    ap.add_argument("--update", action="store_true", help="download the newest version of this script")
    args = ap.parse_args()
    SOURCE_LANG = args.source

    print("LocalizationHelper %s" % VERSION)
    try:  # an old copy of this script is the usual cause of problems, so say when there is a newer one
        with urllib.request.urlopen(LATEST, timeout=5) as r:
            code = r.read().decode("utf-8")
        newest = re.search(r'^VERSION = "([\d.]+)"', code, re.M).group(1)
        outdated = [int(n) for n in newest.split(".")] > [int(n) for n in VERSION.split(".")]
    except Exception as e:
        if args.update:
            sys.exit("Could not download the newest version: %s" % e)
        outdated = False  # offline or GitHub unreachable: carry on with this copy
    if args.update:
        if outdated:
            compile(code, "translate.py", "exec")  # refuse to install a broken download
            with open(os.path.abspath(__file__), "w", encoding="utf-8", newline="\n") as f:
                f.write(code)
        print("Updated to version %s." % newest if outdated else "You already have the newest version.")
        return
    if outdated:
        print("Version %s is available. Update with:  python translate.py --update" % newest)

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
    total = 0
    for number, d in enumerate(dirs, 1):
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

        label = "[%d/%d] %s (%s)" % (number, len(dirs), d, to)

        def show(status, end=""):  # redraw this language's line in place
            print("\r%-28s %s          " % (label, status), end=end, flush=True)

        def bar(n, of):  # plain ASCII so it prints in every terminal
            filled = 20 * n // of
            show("[%s%s] %3d%%" % ("#" * filled, "-" * (20 - filled), 100 * n // of))

        show("starting...")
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
            translated = translate_many(sorted(texts), to, progress=bar)
        except Exception as e:
            show("failed: %s (run the same command again later)" % e, end="\n")
            continue

        done = failed = 0
        for name, tag, attrs, body in todo:
            try:
                new = translate_element(tag, attrs, body, to, lambda t, _: translated.get(t) or translate_text(t, to))
            except Exception as e:
                print("\r  skipped '%s': %s%s" % (name, e, " " * 30))
                failed += 1
                continue
            if name in existing:
                dest = dest.replace(existing[name], new, 1)
            else:
                end = dest.rfind("</resources>")
                dest = dest[:end] + "    " + new + "\n" + dest[end:]
            done += 1
        if done:
            try:
                ET.fromstring(dest.encode("utf-8"))  # never save a file that would break the build
            except ET.ParseError as e:
                show("not saved, file left as it was: result is not valid XML (%s)" % e, end="\n")
                continue
            with open(path + ".tmp", "w", encoding="utf-8", newline="") as f:
                f.write(dest)
            os.replace(path + ".tmp", path)  # swap in one step, so Ctrl+C can't leave a half-written file
        total += done
        show(("%d translated%s" % (done, ", %d skipped" % failed if failed else "")) if todo
             else "already up to date", end="\n")
    print("Done. %d strings translated in %d languages." % (total, len(dirs)))


if __name__ == "__main__":
    main()
