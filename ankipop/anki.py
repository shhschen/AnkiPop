"""AnkiConnect client, plus the card HTML.

The field HTML here is deliberately byte-identical in structure to what the
Word-of-the-Day importer produces, so a word caught by hand and a word that
arrived from the daily feed render as the same card. If you change the note
type, change both.

Field layout of the note type (11 fields):

    Key, Word, Context, Context2, FrontContext, Back, BackDefOnly,
    Reverse, VocabAudio, Context Audio, Context Audio 2

A card carries two example sentences, one per Context field, each with its
own play button fed by the matching audio field.
"""

import base64
import html
import json
import re
import urllib.error
import urllib.request

from . import mw

PLAY_SVG = (
    '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" '
    'stroke="currentColor" stroke-width="2" stroke-linecap="round" '
    'stroke-linejoin="round"><polygon points="5 3 19 12 5 21 5 3"/></svg>'
)
LANG_BADGE = (
    '<div class="wordwise-language-indicator-wrapper">'
    '<div class="wordwise-language-indicator" title="English → English">'
    'EN → EN<span class="wordwise-language-tooltip">English → English'
    '</span></div></div>'
)


class AnkiError(Exception):
    pass


class AnkiUnreachable(AnkiError):
    pass


def call(action, endpoint="http://127.0.0.1:8765", timeout=60, **params):
    payload = json.dumps({"action": action, "version": 6,
                          "params": params}).encode("utf-8")
    req = urllib.request.Request(endpoint, data=payload,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = json.load(resp)
    except urllib.error.URLError as exc:
        raise AnkiUnreachable(
            "AnkiConnect is not answering on %s -- is Anki running with the "
            "AnkiConnect add-on installed? (%s)" % (endpoint, exc))
    if body.get("error"):
        raise AnkiError("AnkiConnect '%s': %s" % (action, body["error"]))
    return body["result"]


class Anki(object):
    def __init__(self, settings):
        self.endpoint = settings.get("anki_connect",
                                     "http://127.0.0.1:8765")
        self.deck = settings.get("deck", "Advanced Vocabulary")
        self.model = settings.get("model", "MW_Word_of_the_day")
        self.tags = list(settings.get("tags", ["en", "mw-lookup"]))

    def __call__(self, action, **params):
        return call(action, endpoint=self.endpoint, **params)

    # -- checks --------------------------------------------------------------
    def check(self):
        """Confirm Anki, the deck and the note type are all there.

        Returns a list of human-readable problems; empty means ready.
        """
        problems = []
        self("version")
        if self.deck not in self("deckNames"):
            problems.append("deck %r does not exist" % self.deck)
        if self.model not in self("modelNames"):
            problems.append("note type %r does not exist" % self.model)
        else:
            fields = self("modelFieldNames", modelName=self.model)
            missing = [f for f in ("Word", "Context", "Context2",
                                   "FrontContext", "Back", "BackDefOnly",
                                   "VocabAudio")
                       if f not in fields]
            if missing:
                problems.append("note type %r is missing fields: %s"
                                % (self.model, ", ".join(missing)))
        return problems

    def find_existing(self, word):
        """Note ids already holding this word, so we never add it twice."""
        safe = re.sub(r'["\\:*_]', " ", word).strip()
        if not safe:
            return []
        query = 'deck:"%s" ("Key:%s_en_english" OR "Word:%s")' % (
            self.deck, safe, safe)
        return self("findNotes", query=query)

    # -- media ---------------------------------------------------------------
    def store_audio(self, word, url):
        """Download the mp3 ourselves and hand Anki the bytes.

        Letting AnkiConnect fetch the URL would be shorter, but then a
        Cloudflare challenge page gets saved as an .mp3 and the card looks
        fine until you press play. Checking for an ID3/MPEG header first is
        cheap and catches exactly that.
        """
        data = mw.fetch(url, timeout=25)
        if len(data) < 1024 or not (data[:3] == b"ID3" or data[:2] == b"\xff\xfb"):
            raise AnkiError("what came back from %s is not an mp3" % url)
        name = "mw_%s.mp3" % re.sub(r"[^A-Za-z0-9_-]", "_", word)
        stored = self("storeMediaFile", filename=name,
                      data=base64.b64encode(data).decode("ascii"))
        return "[sound:%s]" % stored

    # -- adding --------------------------------------------------------------
    def add(self, fields, tags=None):
        return self("addNote", note={
            "deckName": self.deck,
            "modelName": self.model,
            "fields": fields,
            "tags": list(tags) if tags is not None else self.tags,
            "options": {"allowDuplicate": False, "duplicateScope": "deck"},
        })


# ------------------------------------------------------------ card builder --
def respell(pron):
    """The pronunciation in the backslashes Merriam-Webster prints it with.

    The API hands `prs.mw` over bare -- `ˈsāl` for *sail* -- while the
    dictionary, the Word of the Day feed and therefore every Word of the Day
    card in the same deck show `\\ˈsāl\\`. Without this the cards this
    program writes were the only ones in the deck with nothing around the
    respelling, which read as a mistake rather than as another notation.

    Idempotent, so a value that already carries them is left as it is.
    """
    text = (pron or "").strip()
    if not text:
        return ""
    return "\\{}\\".format(text.strip("\\").strip())


def _as_list(value):
    """One string or several -- callers may pass either."""
    if value is None:
        return []
    if isinstance(value, str):
        return [value] if value.strip() else []
    return [str(v) for v in value if str(v).strip()]


# A card has two sentence fields, each with its own play button, so the
# popups stop taking ticks at two.
MAX_CONTEXTS = 2


def choose(definitions, sentences, typed="", fallback=""):
    """What the ticks in the popup mean, in the one place both fronts share.

    Returns the definitions and the sentences in the order they will reach
    the card. A sentence typed by hand goes first -- it is the one the
    reader wrote on purpose -- and whatever does not fit in two is dropped
    here rather than silently at the field assignment.
    """
    picked = _as_list(definitions)
    if not picked and fallback:
        picked = [fallback]           # never write a card with no definition
    kept = _as_list(sentences)
    typed = (typed or "").strip()
    if typed:
        kept = [typed] + [s for s in kept if s != typed]
    return picked, kept[:MAX_CONTEXTS]


def definition_html(definitions):
    """The definition block: one definition plain, several as a list.

    A single pick renders exactly as it always did, so the thousands of
    cards already in the deck and a card made today are still the same
    shape; only picking more than one adds the <ol>.
    """
    chosen = _as_list(definitions)
    if not chosen:
        return "(no definition)"
    if len(chosen) == 1:
        return chosen[0]
    return ('<ol class="lookup-definition-list">'
            + "".join("<li>%s</li>" % d for d in chosen)
            + "</ol>")


def build_fields(word, definition, context="", pron="", pos="",
                 link="", sound_tag="", source_label="Merriam-Webster"):
    """Produce the eleven note fields.

    `definition` and `context` each take one string or a list of them:
    the popup lets you tick several definitions (they become a numbered
    list in the one definition block) and up to two sentences (which go
    into `Context` and `Context2`, each with its own play button on the
    card).

    A definition may contain <em>; a sentence should be plain text -- the
    card template finds the target word in it and colours it, and any inline
    tag between words would also break Anki's phrase search over the
    sentence.
    """
    esc_word = html.escape(word)
    esc_pron = html.escape(respell(pron))
    esc_pos = html.escape(pos or "")
    sentences = _as_list(context)
    definition = definition_html(definition)

    footer = (
        '<div class="lookup-footer">'
        '<a href="{link}" target="_blank" rel="noopener noreferrer" '
        'class="lookup-footer-brand">{label}</a>'
        '</div>'.format(link=html.escape(link or mw.PAGE_ROOT + word),
                        label=html.escape(source_label))
    )

    pron_block = ""
    if esc_pron:
        pron_block = (
            '<div class="lookup-pronunciation">'
            '<span class="lookup-pronunciation-text">{pron}</span>'
            '<span class="audio-button-container">'
            '<span class="audio-button-web" title="Play audio" '
            'aria-label="Play audio">{svg}</span>'
            '<span class="audio-button-anki"></span></span></div>'.format(
                pron=esc_pron, svg=PLAY_SVG)
        )

    meta = ('<div class="lookup-meta"><span class="lookup-part-of-speech">'
            '{}</span></div>'.format(esc_pos)) if esc_pos else ""

    front_context = (
        '<div class="card-front">{badge}'
        '<div class="word-only"><div class="target-word">{word}</div></div>'
        '</div>'.format(badge=LANG_BADGE, word=esc_word)
    )

    back = (
        '<div class="lookup-card">{badge}'
        '<div class="lookup-card-inner">'
        '<div class="lookup-header"><div class="lookup-word">{word}</div>'
        '{pron}{meta}</div>'
        '<div class="lookup-definition">{defn}</div>'
        '{footer}</div></div>'.format(badge=LANG_BADGE, word=esc_word,
                                      pron=pron_block, meta=meta,
                                      defn=definition, footer=footer)
    )

    back_def_only = (
        '<div class="lookup-card">'
        '<div class="reverse-label-wrapper">'
        '<div class="reverse-label wordwise-language-indicator">Reverse'
        '<span class="wordwise-language-tooltip">Reverse Card</span></div></div>'
        '<div class="reverse-spacer"></div>'
        '{badge}'
        '<div class="lookup-card-inner">'
        '<div class="lookup-definition">{defn}</div>'
        '{footer}</div></div>'.format(badge=LANG_BADGE, defn=definition,
                                      footer=footer)
    )

    return {
        "Key": word + "_en_english",
        "Word": word,
        "Context": sentences[0] if sentences else "",
        "Context2": sentences[1] if len(sentences) > 1 else "",
        "FrontContext": front_context,
        "Back": back,
        "BackDefOnly": back_def_only,
        "Reverse": "1",
        "VocabAudio": sound_tag or "",
        "Context Audio": "",
        "Context Audio 2": "",
    }
