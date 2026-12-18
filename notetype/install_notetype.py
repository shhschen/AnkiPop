#!/usr/bin/env python3
"""
Install the MW_Word_of_the_day note type into Anki.

    python install_notetype.py              create it (does nothing if present)
    python install_notetype.py --update     rewrite templates, CSS and fields
    python install_notetype.py --name Foo   install under a different name

Anki has to be running with AnkiConnect. Nothing here touches your notes:
creating adds a note type, --update rewrites the two templates, the
stylesheet and the field list of an existing one.

Why a script and not an .apkg: an .apkg carries a note type inside a
collection, so building one means making a throwaway note in your own
collection and exporting it -- and the note type inside would have to be
named something other than MW_Word_of_the_day, because the name you
already have is taken. A few lines of readable code that you can diff beat
a binary you have to trust.
"""

import argparse
import json
import os
import sys
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
SOURCE = os.path.join(HERE, "MW_Word_of_the_day")
DEFAULT_NAME = "MW_Word_of_the_day"
CARD = "MW_WOTD Basic"
ENDPOINT = os.environ.get("ANKI_CONNECT", "http://127.0.0.1:8765")


def anki(action, **params):
    payload = json.dumps({"action": action, "version": 6,
                          "params": params}).encode("utf-8")
    req = urllib.request.Request(ENDPOINT, data=payload,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            body = json.load(resp)
    except urllib.error.URLError as exc:
        raise SystemExit(
            "AnkiConnect is not answering on %s.\n"
            "Start Anki, and install AnkiConnect if you have not: "
            "https://ankiweb.net/shared/info/2055492159\n(%s)" % (ENDPOINT, exc))
    if body.get("error"):
        raise SystemExit("AnkiConnect '%s': %s" % (action, body["error"]))
    return body["result"]


def read(name):
    with open(os.path.join(SOURCE, name), encoding="utf-8") as fh:
        return fh.read()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--name", default=DEFAULT_NAME,
                        help="note type name (default: %s)" % DEFAULT_NAME)
    parser.add_argument("--update", action="store_true",
                        help="rewrite an existing note type's templates, "
                             "CSS and field list")
    args = parser.parse_args()
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass

    fields = json.loads(read("fields.json"))
    front, back = read("Front.html"), read("Back.html")
    css = read("styling.css")
    templates = {CARD: {"Front": front, "Back": back}}

    anki("version")
    if args.name not in anki("modelNames"):
        anki("createModel", modelName=args.name, inOrderFields=fields,
             css=css, isCloze=False,
             cardTemplates=[{"Name": CARD, "Front": front, "Back": back}])
        print("Created note type %r with %d fields." % (args.name, len(fields)))
        print("Fields: " + ", ".join(fields))
        return 0

    if not args.update:
        print("Note type %r already exists. Pass --update to rewrite its "
              "templates, CSS and fields." % args.name)
        return 0

    current = anki("modelFieldNames", modelName=args.name)
    for field in fields:
        if field not in current:
            anki("modelFieldAdd", modelName=args.name, fieldName=field)
            print("  added field", field)
    for field in current:
        if field not in fields:
            anki("modelFieldRemove", modelName=args.name, fieldName=field)
            print("  removed field", field)
    # modelFieldAdd always appends, so put the order back afterwards.
    if anki("modelFieldNames", modelName=args.name) != fields:
        for position, field in enumerate(fields):
            anki("modelFieldReposition", modelName=args.name,
                 fieldName=field, index=position)
        print("  reordered fields")

    existing = anki("modelTemplates", modelName=args.name)
    if CARD not in existing:
        if len(existing) == 1:
            old = list(existing)[0]
            anki("modelTemplateRename", modelName=args.name,
                 oldTemplateName=old, newTemplateName=CARD)
            print("  renamed card template %r -> %r" % (old, CARD))
        else:
            anki("modelTemplateAdd", modelName=args.name,
                 template={"Name": CARD, "Front": front, "Back": back})
            print("  added card template", CARD)

    anki("updateModelTemplates", model={"name": args.name,
                                        "templates": templates})
    anki("updateModelStyling", model={"name": args.name, "css": css})
    print("Updated %r: templates, stylesheet and fields." % args.name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
