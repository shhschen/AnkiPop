# AnkiPop

> Double-click any word on screen, read what Merriam-Webster says about it, and
> press Enter to put it in Anki.
>
> 看到不認識的字，雙擊它，看完 Merriam-Webster 怎麼說，按 Enter 就進 Anki。

Windows only. No third-party Python packages — standard library plus `ctypes`
bindings to Windows' own DLLs.

只能在 Windows 上跑。不裝任何第三方套件 —— 標準庫加上用 `ctypes` 直接呼叫
Windows 自己的 DLL。

<p align="center">
  <img src="docs/lookup.png" alt="The lookup window, showing Merriam-Webster's entry for 'conspicuous': three definitions with the first ticked, and example sentences with two of them ticked" width="560">
  <br>
  <img src="docs/window.png" alt="The small control window: listening, deck, cards added, a manual lookup box and a zoom control" width="420">
</p>

---

## What it does ／ 它在做什麼

Leave the little window open while you read. When a word stops you,
double-click it — in a browser, a PDF, an editor, anywhere. A popup appears
next to the cursor with the pronunciation, the part of speech, the senses and
example sentences. Tick the senses you want -- more than one is fine, they
become a numbered list on the card -- and up to two sentences, then press
Enter. The card is in Anki, pronunciation audio and all.

讀東西的時候把那個小視窗開著。碰到卡住你的字就雙擊它 —— 瀏覽器、PDF、編輯器，
哪裡都行。游標旁邊會跳出一個視窗，裡面有發音、詞性、各個義項和例句。釋義可以
複選（會變成卡片上的編號清單），例句最多勾兩句，按 Enter。卡片就進 Anki 了，
連發音音檔一起。

If you would rather type: there is a box in the main window.

想用打的也可以：主視窗裡有一個輸入框。

**Too small?** `A−` / `A+` in the main window, or Ctrl+`+` / Ctrl+`-` /
Ctrl+`0` anywhere in the program, scale the whole interface from 80% to
220%. The setting is saved, so the next launch opens at the size you left
it. Fonts are Tk named fonts, so a change applies to open windows
immediately — except a lookup popup that is already up, which closes,
because its scroll areas are sized when it is built.

**字太小？** 主視窗的 `A−` / `A+`，或程式裡任何地方按 Ctrl+`+` / Ctrl+`-` /
Ctrl+`0`，可以把整個介面放大縮小，範圍 80%–220%。這個設定會存起來，下次開啟
就是你上次調好的大小。字型用的是 Tk 的具名字型，所以改了之後已經開著的視窗
會立刻跟著變 —— 只有已經跳出來的查詢視窗會被關掉，因為它的捲動區高度是建立
時就固定的。

---

## How the capture works, and what that means ／ 抓字是怎麼做到的，以及這代表什麼

Windows has no API for "what is selected right now", and nothing like X11's
PRIMARY selection. Every scan-popup dictionary on Windows solves this the same
way, and so does AnkiPop:

Windows 沒有「現在選起來的是什麼」這種 API，也沒有 X11 那種 PRIMARY selection。
Windows 上每一個劃詞取詞的字典都是用同一招，AnkiPop 也是：

1. A low-level mouse hook (`WH_MOUSE_LL`) notices a double-click.
   用低階滑鼠鉤子（`WH_MOUSE_LL`）發現雙擊。
2. A moment later, Ctrl+C is synthesised and sent to the focused window.
   隔一下下，模擬一個 Ctrl+C 送給當前視窗。
3. The clipboard is read, then **restored to what it held before**.
   讀剪貼簿，然後**把剪貼簿還原成原本的內容**。

So the program does install a global mouse hook, does synthesise keystrokes,
and does read the clipboard. That is a fair description of a keylogger's
toolkit, and you should know it before you run this — read `winapi.py` and
`catcher.py`, they are short on purpose. Nothing is sent anywhere except the
word itself, to Merriam-Webster, when you look it up.

所以這個程式確實裝了全域滑鼠鉤子、確實模擬按鍵、也確實讀剪貼簿。這三件事合起來
跟側錄程式用的是同一套工具，跑之前你該知道 —— `winapi.py` 和 `catcher.py` 刻意
寫得短，看得完。除了查字的時候把那個字送去 Merriam-Webster，沒有任何東西往外送。

Two things keep it from being obnoxious in practice:

有兩個設計讓它實際用起來不會煩：

- Windows' clipboard **sequence number** says whether Ctrl+C actually produced
  anything. Double-clicking a desktop icon, a toolbar button or a cell border
  copies nothing, the number does not move, and the program stays quiet.

  Windows 的剪貼簿**序號**會告訴我們 Ctrl+C 到底有沒有抓到東西。雙擊桌面圖示、
  工具列按鈕、表格框線都不會複製到東西，序號不動，程式就不出聲。

- The selection has to look like a word: letters, up to three of them, no
  newlines, no brackets or slashes. `foo()` in a code editor is rejected
  rather than quietly trimmed to `foo`.

  選到的東西要像一個字才查：只能是字母，最多三個詞，不能有換行、括號、斜線。
  程式碼裡的 `foo()` 會被整個退掉，而不是默默修成 `foo` 去查。

If it still gets in your way, press **暫停 / Pause** in the main window, or
close it. The hook is gone the moment the program exits.

真的還是擋到你，就按主視窗的「暫停」，或把它關掉。程式一結束，鉤子就沒了。

---

## Install ／ 安裝

Python 3.9 or newer, from python.org (tkinter has to be included — the default
installer does this).

Python 3.9 以上，從 python.org 裝（要含 tkinter —— 官方安裝檔預設就有）。

```
git clone https://github.com/<you>/AnkiPop.git
cd AnkiPop
copy config.example.json config.json
```

Then double-click `run.pyw`, or:

然後雙擊 `run.pyw`，或者：

```
python -m ankipop
```

### Merriam-Webster API key

Register (free, instant) at <https://dictionaryapi.com/register/index>, ask for
the **Collegiate Dictionary with Audio**, and paste the key into `config.json`
or into the 設定 / Settings window.

去 <https://dictionaryapi.com/register/index> 申請（免費、當場就有），要
**Collegiate Dictionary with Audio**，把 key 貼進 `config.json` 或設定視窗。

Without a key the program falls back to parsing merriam-webster.com. It works,
but the site is behind Cloudflare, which answers a burst of requests with a bot
challenge — you will see "M-W served a bot-check page" after a handful of
lookups. The API has no such problem and returns better example sentences.

沒有 key 的話，程式會退而去解析 merriam-webster.com 的網頁。能用，但那個網站擋在
Cloudflare 後面，連續查幾個字就會被丟一張機器人驗證頁，你會看到「M-W 送來的是
機器人檢查頁」。走 API 沒這個問題，而且例句品質好得多。

### Anki

Anki must be running with [AnkiConnect](https://ankiweb.net/shared/info/2055492159)
installed. `python -m ankipop --check-anki` tells you whether the deck and note
type are where the config says they are.

Anki 要開著，而且要裝
[AnkiConnect](https://ankiweb.net/shared/info/2055492159)。
執行 `python -m ankipop --check-anki` 會告訴你牌組和筆記類型在不在設定說的位置。

The note type is expected to have these fields:

筆記類型要有這幾個欄位：

```
Key  Word  Context  Context2  FrontContext  Back  BackDefOnly  Reverse
VocabAudio  Context Audio  Context Audio 2
```

A card carries two example sentences, one per `Context` field, each with its
own play button fed by the matching audio field.

一張卡放兩個例句，各佔一個 `Context` 欄位，各自有一顆播放鍵，聲音來自對應的
音檔欄位。

That is the layout used by the companion Word-of-the-Day importer, so cards
caught by hand and cards that arrive from the daily feed look identical. Point
`deck` and `model` at your own if yours differ; a note type with different
fields needs `build_fields` in `anki.py` adjusted to match.

**Don't have it?** [`notetype/`](notetype/) holds the whole thing — fields,
card template and stylesheet — with a script that installs it:

**沒有這個筆記類型？** [`notetype/`](notetype/) 裡有完整的一份 —— 欄位、卡片
樣板、樣式表，還有一支幫你裝好的程式：

```
cd notetype
python install_notetype.py
```

這就是旁邊那支每日單字匯入程式用的版型，所以手動抓的字和每天自動進來的字，卡片
長得一模一樣。你的牌組不一樣就改 `deck` 和 `model`；欄位不一樣的筆記類型要改
`anki.py` 裡的 `build_fields`。

---

## Configuration ／ 設定

`config.json`, beside the program. Everything in `config.example.json` is a
default you can leave alone.

`config.json`，就放在程式旁邊。`config.example.json` 裡的每一項都是預設值，不動
也可以。

| key | what it does | 作用 |
| --- | --- | --- |
| `mw_api_key` | Merriam-Webster Developer API key. Blank = scrape the website. | Merriam-Webster API key。空的就去爬網頁。 |
| `mw_references` | Which M-W references to try, in order. Each needs its own key. | 要查哪幾本 M-W，照順序試。每一本要各自的 key。 |
| `allow_scrape` | Whether to fall back to the website when the API fails. | API 失敗時要不要退回去爬網頁。 |
| `deck`, `model`, `tags` | Where the card goes and how it is tagged. | 卡片進哪裡、掛什麼標籤。 |
| `download_audio` | Fetch the pronunciation mp3 into `collection.media`. | 要不要把發音 mp3 抓進 `collection.media`。 |
| `settle` | Seconds to wait after the double-click before Ctrl+C. Raise it if a slow app keeps missing the selection. | 雙擊之後等幾秒才送 Ctrl+C。慢的程式老是漏抓就調大。 |
| `max_words` | Longest selection still treated as a lookup. | 選到幾個詞以內還算要查的字。 |
| `restore_clipboard` | Put the old clipboard back after capturing. | 抓完要不要把剪貼簿還原。 |
| `listen_on_start` | Start listening immediately, or start paused. | 開啟時就開始監聽，還是先暫停。 |
| `ui_scale` | Interface scale, 0.8–2.2. The `A−`/`A+` buttons and Ctrl+`+`/`-`/`0` write it. | 介面縮放，0.8–2.2。`A−`/`A+` 按鈕和 Ctrl+`+`/`-`/`0` 會改這個值。 |

---

## Console mode ／ 命令列模式

```
python -m ankipop --check-anki                 report what is and isn't reachable
python -m ankipop perspicacious lugubrious     look words up, print, exit
```

Useful when something is wrong and a window is in the way.

出問題又不想被視窗擋住的時候很好用。

---

## Tests ／ 測試

```
python -m unittest discover -s tests
```

These cover the parts that have no network and no window: selection filtering,
Merriam-Webster's curly markup, the audio URL rule, the sense-sequence walk and
the card fields.

測的是不碰網路也不開視窗的部分：選取過濾、Merriam-Webster 的大括號標記、
音檔網址規則、義項樹走訪，還有卡片欄位。

---

## Known limits ／ 已知限制

- **Windows only.** The capture is `WH_MOUSE_LL` plus `SendInput`; the rest
  would port, that part would not.

  **只有 Windows。** 抓字靠的是 `WH_MOUSE_LL` 和 `SendInput`；其他部分移植得
  過去，這部分移不過去。

- **Some windows never give up their selection.** Anything that runs elevated
  while you do not, and a few apps that draw their own text (some PDF viewers,
  some terminals), will not answer Ctrl+C. Use the manual box.

  **有些視窗就是不給你選取的內容。** 用系統管理員權限跑而你沒有的程式，以及少數
  自己畫文字的程式（某些 PDF 閱讀器、某些終端機），不會回應 Ctrl+C。那就用手動
  輸入框。

- **The website fallback is a fallback.** It parses HTML that Merriam-Webster
  can change without warning. Get a key.

  **爬網頁那條路就只是備援。** 它解析的是 Merriam-Webster 隨時可以改的 HTML。
  去申請 key。

- **One lookup at a time.** A new double-click replaces the open popup.

  **一次只查一個。** 新的雙擊會取代掉開著的那個視窗。

---

## Licence ／ 授權

MIT — see [LICENSE](LICENSE).

MIT —— 見 [LICENSE](LICENSE)。

Definitions, example sentences and pronunciation audio are Merriam-Webster's
and are fetched at lookup time; none of it is redistributed here. Using the
Developer API means agreeing to
[their terms](https://dictionaryapi.com/info/terms-of-service).

釋義、例句和發音音檔都是 Merriam-Webster 的，查的時候才去抓，這個專案裡沒有
重新散布任何一份。用 Developer API 就等於同意
[他們的條款](https://dictionaryapi.com/info/terms-of-service)。
