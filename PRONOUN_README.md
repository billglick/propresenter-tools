# Pronoun Converter — ProPresenter Tools

Worship songs often sing *about* God in the third person — "He is
good", "His love endures". Some services call for singing *to* God
instead — "You are good", "Your love endures". ProPresenter has no
way to do that swap, and there is no plugin system for adding one,
so this tool does it from the outside: it converts a song's lyrics
ahead of time, and a person reviews the result before it ever
reaches a screen.

`pronoun_converter.py` takes a plain-text lyrics file, writes a
converted "You" version, and writes a review report listing every
changed line side by side plus every line it refused to guess at.
The reviewed variant is then imported into ProPresenter as a second
arrangement of the same song.

Standard library only, Python 3.9+. Nothing to install, and the
tool never talks to ProPresenter or any account.

## Quick start

```sh
# writes song-you-version.txt and song-review.md next to song.txt
python3 pronoun_converter.py song.txt

# choose the output names yourself
python3 pronoun_converter.py song.txt -o song-you.txt --report song-review.md

# report only, no converted file
python3 pronoun_converter.py song.txt --report-only

# run the built-in checks (31 of them)
python3 pronoun_converter.py --selftest
```

Input format: plain text, one block of lines per slide or section,
blocks separated by blank lines. A section label on its own line —
`Verse 1:`, `Chorus:`, `[Bridge]` — is preserved untouched and used
to label lines in the report.

A sample is included: `sample-song-original.txt` (lyrics written for
this tool's test, not a published song), with its outputs
`sample-song-you-version.txt` and `sample-song-review.md`.

## The rules

All rules are case-aware: a capitalised pronoun at the start of a
line produces a capitalised replacement, a lowercase mid-line
pronoun a lowercase one.

### Pronouns

| Original | Converted | Notes |
| --- | --- | --- |
| He | You | subject |
| Him | You | object ("trust in Him" → "trust in You") |
| His + noun | Your | possessive adjective ("His love" → "Your love") |
| His (standing alone) | Yours | "the glory is His" → "the glory is Yours"; judged by what follows — a noun means *Your*, a verb like *is*, punctuation, or end of line means *Yours* |
| Himself | Yourself | |

### Verb agreement

When a verb directly follows the converted pronoun, it is adjusted:

| Original | Converted |
| --- | --- |
| He is | You are |
| He was | You were |
| He has | You have |
| He does | You do |
| He reigns / loves / leads | You reign / love / lead (third-person -s dropped) |
| He watches / passes / blesses | You watch / pass / bless (-es dropped after s, x, z, ch, sh, o) |
| He carries / cries | You carry / cry (-ies → -y) |
| He goes / lies / dies / says | You go / lie / die / say (irregular list) |
| He will / can / must … | unchanged (modals don't agree) |
| He made / gave … | unchanged (past tense doesn't agree) |

An adverb may sit between pronoun and verb: "He always leads" →
"You always lead", "He still has" → "You still have". Recognised
adverbs: always, never, ever, still, surely, truly, gently, softly,
forever, daily, often. If the verb after an adverb cannot be
converted confidently, the line is flagged instead.

### Lines the tool will NOT convert — it flags them

A flagged line is left **unchanged** in the converted file and
listed in the review report with its reason:

- **Quoted speech** — the line contains quotation marks; pronouns
  inside a quote may belong to the speaker.
- **Contractions** — "He's", "He'll", "He'd" can mean *He is* or
  *He has*; the tool will not guess.
- **Mixed address** — the line already uses *you/your* alongside a
  third-person pronoun, so who is who is ambiguous.
- **Possible human referent** — a lowercase mid-sentence
  *he/him/his* in a line that also mentions a person (the heuristic
  looks for words like *man, brother, friend, son, father, king,
  prophet…*) or names someone (a capitalised word that isn't a
  divine name like God, Lord, Jesus). Narrative lines about people
  in the story must keep their pronouns.
- **Unconvertible verb** — a verb right after the pronoun whose
  second-person form the spelling rules can't produce safely.

The heuristic is deliberately cautious: it would rather flag a line
that was fine than silently change a line that wasn't. Expect a
few false alarms in narrative songs.

## The review workflow

1. **Convert.** Run the tool on the song's lyrics text.
2. **Read the report.** Every changed line is shown side by side;
   check each one actually sings the same truth in the second
   person. Work through the flagged list and decide each line
   yourself.
3. **Fix by hand.** Edit the converted file directly for flagged
   lines that should change, and for anything the rules got wrong.
   **The converted file always needs a full human read-through
   before it is used in a service** — the report is a safety net,
   not a substitute for reading.
4. **Import as a second arrangement.** In ProPresenter, add the
   reviewed lyrics as a new arrangement of the same song (or a
   duplicate presentation named e.g. "Song Title (You version)"),
   using the same theme so the two versions look identical.
5. **In the service,** the operator switches arrangements at a
   natural break — between songs, or at a verse/chorus boundary —
   the same way they would switch any arrangement.

## Honest limits

- **No live rewriting.** The tool cannot change the words on the
  screen in the middle of a song. ProPresenter's API can trigger
  slides, messages, and arrangements, but it offers no way to edit
  the text of the slide currently being shown — so pronoun swaps
  happen at section breaks between two prepared arrangements,
  never mid-line or mid-word.
- **It prepares text files, not ProPresenter files.** Getting the
  variant into ProPresenter is the normal manual import; the tool
  does not write `.pro` files or touch the song library.
- **Grammar, not theology.** The rules handle pronouns and verb
  agreement. They cannot judge whether a line *should* change —
  a line about the Father, a Trinitarian formula, or a quote of
  scripture may read very differently in the second person. That
  judgement is exactly what the review step is for.
- **English only**, and tuned to common worship-lyric patterns.

## Booth notes

- Keep both arrangements in the playlist before the service; the
  swap is then one click on an arrangement the operator already
  knows.
- Agree the swap point with the worship leader ahead of time (a
  section break, not mid-verse) and note it in the run sheet.
- If a line on screen looks wrong mid-service, the fix is to
  switch back to the original arrangement at the next break —
  another reason to keep both versions side by side.
