"""python -m ankipop            open the window
   python -m ankipop WORD...   look words up on the console and stop

The console mode exists so you can check a lookup, an API key or the Anki
connection without a window in the way -- handy when something is wrong and
you want the traceback.
"""

import argparse
import sys


def _console(words, check_anki):
    from . import anki as ankimod
    from . import config, mw

    settings = config.load()
    key = (settings.get("mw_api_key") or "").strip()
    print("backend : %s" % ("Merriam-Webster API" if key
                            else "website scrape (no API key set)"))
    print("deck    : %s" % settings.get("deck"))

    if check_anki:
        try:
            problems = ankimod.Anki(settings).check()
        except Exception as exc:
            print("anki    : %s" % exc)
        else:
            print("anki    : %s" % ("ok" if not problems
                                    else "; ".join(problems)))

    failures = 0
    for word in words:
        print("\n" + "=" * 62)
        try:
            entries = mw.lookup(word, settings)
        except mw.NotFound as exc:
            failures += 1
            print("%s -- not found%s" % (
                word, (", did you mean: " + ", ".join(exc.suggestions))
                if exc.suggestions else ""))
            continue
        except Exception as exc:
            failures += 1
            print("%s -- %s: %s" % (word, type(exc).__name__, exc))
            continue
        for n, entry in enumerate(entries):
            if n:
                print("-" * 40)
            print("%s   %s   [%s]  via %s"
                  % (entry.word, entry.pron, entry.pos, entry.source))
            print("audio: %s" % (entry.audio_url or "none"))
            for i, text in enumerate(entry.defs, 1):
                print("  %d. %s" % (i, text))
            for sentence in entry.examples:
                print("   - %s" % sentence)
    return 1 if failures else 0


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="ankipop",
        description="Double-click a word anywhere, get a Merriam-Webster "
                    "card in Anki.")
    parser.add_argument("words", nargs="*",
                        help="look these up on the console instead of "
                             "opening the window")
    parser.add_argument("--check-anki", action="store_true",
                        help="also report whether Anki, the deck and the "
                             "note type are reachable")
    args = parser.parse_args(argv)

    if args.words or args.check_anki:
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
        return _console(args.words, args.check_anki)

    from .ui import main as gui
    gui()
    return 0


if __name__ == "__main__":
    sys.exit(main())
