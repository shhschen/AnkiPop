# The `MW_Word_of_the_day` note type ／ 卡片結構模板

The note type AnkiPop files its cards into. Eleven fields, one card
template, one stylesheet.

AnkiPop 建卡時用的筆記類型。十一個欄位、一個卡片樣板、一份樣式表。

---

## Install ／ 安裝

Anki has to be running with
[AnkiConnect](https://ankiweb.net/shared/info/2055492159).

Anki 要開著，而且裝了 AnkiConnect。

```
python install_notetype.py
```

That creates `MW_Word_of_the_day` with the fields, template and stylesheet
in this folder. Already have one and want this version instead?

這樣就會照這個資料夾裡的欄位、樣板和樣式建立 `MW_Word_of_the_day`。已經有了、
想換成這一版的話：

```
python install_notetype.py --update
```

`--update` rewrites the templates, the stylesheet and the field list of an
existing note type. **It does not touch your notes** — but it does change
how every card of that type looks, so look at a card afterwards.

`--update` 會重寫既有筆記類型的樣板、樣式和欄位清單。**不會動到你的筆記**，
但那個類型的每一張卡外觀都會變，改完去看一張卡確認一下。

Want it under another name, to compare side by side first?

想先用另一個名字裝起來比較看看：

```
python install_notetype.py --name "MW_WOTD (test)"
```

### Why a script and not an .apkg ／ 為什麼不是 .apkg

An `.apkg` carries a note type inside a collection, so building one means
making a throwaway note in a real collection and exporting it — and the
note type inside would have to be named something other than
`MW_Word_of_the_day`, because that name is already taken in the collection
it was built from. A hundred lines of readable Python that you can diff
beat a binary you have to trust.

`.apkg` 是把筆記類型包在一個 collection 裡，所以要做一個就得在真的
collection 裡建一張用完就丟的筆記再匯出 —— 而且裡面那個筆記類型還不能叫
`MW_Word_of_the_day`，因為在匯出的那個 collection 裡這個名字已經被佔走了。
一百行看得懂、diff 得出來的 Python，比一個你只能選擇相信的二進位檔好。

---

## Fields ／ 欄位

| Field | What goes in it ／ 放什麼 |
| --- | --- |
| `Key` | `<word>_en_english`, for the duplicate check ／ 去重用 |
| `Word` | The headword. The template reads this to colour the word inside the example sentence. ／ 單字本身。樣板靠這個欄位去例句裡找字上色。 |
| `Context` | The first example sentence, **plain text** ／ 第一句例句，**純文字** |
| `Context2` | The second example sentence, same rules ／ 第二句例句，規則相同 |
| `FrontContext` | Front of the card ／ 卡片正面 |
| `Back` | Back of the card ／ 卡片背面 |
| `BackDefOnly` | Back without the headword, for a reverse card ／ 不含單字的背面，反向卡用 |
| `Reverse` | `1` to generate the reverse card ／ 填 `1` 就產生反向卡 |
| `VocabAudio` | `[sound:...]` for the word ／ 單字發音 |
| `Context Audio` | `[sound:...]` for the first sentence ／ 第一句的發音 |
| `Context Audio 2` | `[sound:...]` for the second ／ 第二句的發音 |

A card shows two sentences, one per `Context` field, each with its own play
button. Leaving `Context2` empty is fine — the second row simply does not
appear, and the card looks as it did when there was only one sentence.

一張卡顯示兩個例句，各佔一個 `Context` 欄位，各有一顆播放鍵。`Context2` 留空
也沒關係，第二列就不會出現，版面跟只有一句的時候一樣。

Why `Context` is plain text: Anki's phrase search is defeated by any inline
tag **between** the words, so a sentence wrapped in `<em>` stops being
findable by searching the phrase. The template colours the target word
itself, from `Word`, so the sentence needs no markup of its own.

`Context` 為什麼要純文字：Anki 的片語搜尋只要詞與詞**之間**夾了標籤就會失效，
所以整句包在 `<em>` 裡的例句，用句子去搜就搜不到。樣板會自己依 `Word` 欄位
把目標單字找出來上色，句子本身不需要任何標記。

---

## What the template does ／ 樣板在做什麼

Four things, all in the JS at the bottom of `Back.html`:

四件事，都在 `Back.html` 底部的 JS 裡：

1. Moves the example block — both sentences — into the card body, after
   the definition. It lives outside the card in the template so the layout
   does not depend on whether the fields are empty.
   把例句區塊（兩句一起）搬進卡片內部、接在釋義後面。它在樣板裡是放在卡片
   外的，這樣版面不會因為欄位空不空而不同。
2. Moves every play button where it belongs: the headword's next to the
   respelling, each sentence's to the right of that sentence and centred
   on it, the position `eggrolls-JLPT10k-v3.5` gives `.SentAudio`. The
   n-th sentence gets the n-th audio field, so a card with sound for only
   the first sentence does not hand that button to the second. Both are
   Anki's own `.replay-button`, shown as they are and styled by one block
   of CSS, so the two look and behave alike. Neither is re-skinned and no
   click is forwarded: the native button already works on the desktop,
   AnkiMobile and AnkiDroid. A field with no audio leaves its slot empty
   and `:empty` hides it.
   把每一顆播放鍵搬到該在的位置：單字的放在音標旁邊，例句的放在各自那一句
   右側、垂直置中（`eggrolls-JLPT10k-v3.5` 給 `.SentAudio` 的位置）。第 n 句
   配第 n 個音檔欄位，所以只有第一句有聲音的卡，不會把那顆按鍵讓給第二句。兩顆都是
   Anki 原生的 `.replay-button`，直接顯示，共用同一段 CSS，所以長得一樣、
   行為也一樣。都不再重新包裝、也不轉發點擊，因為原生按鈕在桌面版、
   AnkiMobile、AnkiDroid 上本來就能用。欄位沒有音檔時槽是空的，`:empty`
   負責藏起來。
3. Supplies the headword's slot when a card lacks it. Notes written by
   AnkiPop carry an empty `.audio-button-anki` span after the respelling;
   cards imported from elsewhere may not, and those get one built —
   appended to the respelling row, or in a new row under the headword
   when there is no respelling at all.
   卡片沒有插槽時自己補一個。AnkiPop 寫的卡在音標後面就帶著一個空的
   `.audio-button-anki`；從別處匯入的卡未必有，那些由 JS 補上 ——
   有音標就掛在音標那一行，連音標都沒有的就在標題下面補一行。
4. Finds the headword inside each example sentence and wraps it in
   `.context-target` so it can be coloured. It reads the `Word` field
   rather than trusting markup in `Context`, matches with its own word
   boundary (JavaScript's `\b` does not form a boundary before an accented
   letter, so `élan` would be missed), and walks text nodes only, so tag
   attributes — a URL in a link, say — are never touched.
   在每一句例句裡找出目標單字，包上 `.context-target` 以便上色。它讀 `Word` 欄位，
   不去相信 `Context` 自己的標記；詞界自己做，因為 JavaScript 的 `\b` 在重音
   字母前面不成立（`élan` 會整個抓不到）；而且只走文字節點，所以標籤屬性 ——
   例如連結裡的網址 —— 絕對不會被動到。

---

## Licence ／ 授權

MIT, like the rest of the project.

**The stylesheet here was written from scratch for this repository.** If
you have cards that came from a dictionary browser extension, yours is not
this file: only the class names are shared, because those are the interface
the templates and the importer address. Every declaration in
`styling.css` is original, which is also why it is 6 KB instead of 37 KB —
two thirds of the rules in a stylesheet like that are for the extension's
own interface and a card never uses them.

這裡的樣式表是**為這個專案重新寫的**。如果你的卡片是從某個字典瀏覽器擴充套件
來的，你那份和這份不是同一個東西：只有 class 名稱一樣，因為那是樣板和匯入程式
所依賴的介面。`styling.css` 裡的每一條宣告都是原創的 —— 這也是為什麼它只有
6 KB 而不是 37 KB：那種樣式表裡有三分之二的規則是給擴充套件自己的介面用的，
卡片根本用不到。
