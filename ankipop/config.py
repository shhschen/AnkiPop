"""Settings, read from and written to config.json next to the program.

Kept beside the program rather than in %APPDATA% on purpose: this is a
single-folder tool you can drop anywhere, and having the config where you
can see it makes it obvious what to edit. config.json is gitignored;
config.example.json is the committed template.
"""

import json
import os

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_PATH = os.path.join(HERE, "config.json")
EXAMPLE_PATH = os.path.join(HERE, "config.example.json")

DEFAULTS = {
    # --- Merriam-Webster -----------------------------------------------
    # Free key from https://dictionaryapi.com/register/index
    # Leave blank to fall back to scraping the website, which works but
    # gets rate-limited if you lean on it.
    "mw_api_key": "",
    # Which M-W references to try, in order. "learners" has plainer
    # definitions and better example sentences; "collegiate" has more
    # words. Each reference needs its own key on dictionaryapi.com, so
    # only list ones your key covers.
    "mw_references": ["collegiate"],
    "allow_scrape": True,

    # --- Anki ------------------------------------------------------------
    "anki_connect": "http://127.0.0.1:8765",
    "deck": "Advanced Vocabulary",
    "model": "MW_Word_of_the_day",
    "tags": ["en", "mw-lookup"],
    "download_audio": True,

    # --- capture ---------------------------------------------------------
    # Seconds to wait after the double-click before sending Ctrl+C. Raise
    # it if slow apps (Acrobat, some Electron apps) miss the selection.
    "settle": 0.12,
    "copy_timeout": 0.45,
    # Longest selection treated as a lookup, in words.
    "max_words": 3,
    "restore_clipboard": True,
    # Start listening as soon as the program opens.
    "listen_on_start": True,

    # --- window ----------------------------------------------------------
    # 介面縮放。A- / A+ 按鈕和 Ctrl+加號 / Ctrl+減號 / Ctrl+0 都會改這個值，
    # 改完自動存回來，所以下次開啟就是你上次調好的大小。
    "ui_scale": 1.0,
    "always_on_top": True,
    "popup_width": 480,
    "popup_height": 480,
}


def load():
    settings = dict(DEFAULTS)
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as fh:
            stored = json.load(fh)
        if isinstance(stored, dict):
            settings.update({k: v for k, v in stored.items() if k in DEFAULTS})
    except FileNotFoundError:
        pass
    except (ValueError, OSError):
        # A corrupt config should not stop the program from starting.
        pass
    return settings


def save(settings):
    keep = {k: v for k, v in settings.items() if k in DEFAULTS}
    tmp = CONFIG_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(keep, fh, indent=2, ensure_ascii=False)
        fh.write("\n")
    os.replace(tmp, CONFIG_PATH)
