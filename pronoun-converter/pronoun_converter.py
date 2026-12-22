#!/usr/bin/env python3
"""ProPresenter Tools — Pronoun converter: third-person lyrics -> "You".

Part of ProPresenter Tools (each tool lives in its own folder in
this repo; see the README at the repository root). Worship lyrics often sing ABOUT
God in the third person ("He is good", "His love endures"). Some
churches prefer to sing TO God in the second person ("You are good",
"Your love endures"). This tool converts a plain-text lyrics file to
the "You" version and writes a review report listing every changed
line side by side, plus every line it refused to guess at.

The converted file is meant to be read through by a human, fixed up,
and then imported into ProPresenter as a second arrangement of the
song, so the booth can switch between the "He" and "You" versions at
a section break. The tool never touches ProPresenter itself, and it
cannot rewrite the slide that is on screen mid-song — no tool can;
the ProPresenter API does not support that.

Standard library only: any Mac or Windows machine with Python 3.9+
can run it, nothing to install.

Usage:
    python3 pronoun_converter.py song.txt
        writes song-you-version.txt and song-review.md next to the
        input file
    python3 pronoun_converter.py song.txt -o out.txt --report r.md
    python3 pronoun_converter.py song.txt --report-only
        write only the review report, no converted file
    python3 pronoun_converter.py --selftest
        run the built-in checks

Input format: plain text, one block of lines per slide/section,
blocks separated by blank lines. Section labels on their own line
("Verse 1:", "Chorus:", "[Bridge]") are preserved untouched.
See README.md for the full rules table.
"""

import argparse
import os
import re
import sys

# ------------------------------------------------------------------
# Rules data
# ------------------------------------------------------------------

# Verb forms that follow the pronoun directly and change as a phrase.
# Modals (will/can/...) are listed so they are recognised as safe and
# left unchanged rather than treated as unknown verbs.
SPECIAL_VERBS = {
    "is": "are",
    "was": "were",
    "has": "have",
    "does": "do",
    "will": "will",
    "shall": "shall",
    "can": "can",
    "could": "could",
    "would": "would",
    "must": "must",
    "may": "may",
    "might": "might",
}

# Third-person -s verbs whose second-person form is not produced by
# the regular spelling rules below.
IRREGULAR_VERBS = {
    "goes": "go",
    "lies": "lie",
    "dies": "die",
    "ties": "tie",
    "says": "say",
}

# Adverbs that may sit between the pronoun and its verb
# ("He always leads" -> "You always lead").
ADVERBS = {
    "always", "never", "ever", "still", "surely", "truly", "gently",
    "softly", "forever", "daily", "often",
}

# If the word after "His" is one of these (or there is no word after
# it), "His" stands alone as a possessive pronoun -> "Yours".
# Otherwise it is a possessive adjective in front of a noun -> "Your".
STANDALONE_NEXT = {"is", "was", "will", "be", "alone", "forever"}

# Words that, next to a lowercase mid-sentence he/him/his, suggest the
# pronoun refers to a human in a narrative line rather than to God.
# This is only a heuristic — such lines are flagged for a human, never
# silently converted.
HUMAN_HINT_WORDS = {
    "man", "brother", "friend", "boy", "husband", "servant", "king",
    "son", "father", "prophet", "shepherd", "farmer", "soldier",
    "priest", "neighbor", "stranger",
}

# Capitalised words that are divine names/titles, not human names,
# for the proper-name part of the human-referent heuristic.
DIVINE_WORDS = {
    "God", "Lord", "Jesus", "Christ", "Holy", "Spirit", "Father",
    "Son", "Almighty", "Yahweh", "Jehovah", "Savior", "Redeemer",
    "King", "Lamb", "Alpha", "Omega", "I",
}

SECTION_LABEL_RE = re.compile(
    r"^\s*(?:\[[^\]]+\]|"
    r"(?:Verse|Chorus|Bridge|Pre-Chorus|Post-Chorus|Intro|Outro|Tag|"
    r"Refrain|Interlude|Ending|Hook)(?:\s+\d+)?\s*:)\s*$",
    re.IGNORECASE,
)

PRONOUN_RE = re.compile(r"\b(?:He|Him|His|Himself|he|him|his|himself)\b")
YOU_RE = re.compile(r"\b(?:you|your|yours|yourself)\b", re.IGNORECASE)
CONTRACTION_RE = re.compile(r"\b(?:He|he)'(?:s|ll|d|re|ve)\b")


def match_case(original, replacement):
    """Apply the capitalisation of `original` to `replacement`."""
    if original.isupper():
        return replacement.upper()
    if original[:1].isupper():
        return replacement[:1].upper() + replacement[1:]
    return replacement


def des_verb(verb):
    """Second-person form of a regular third-person singular verb.

    reigns->reign, loves->love, watches->watch, carries->carry,
    passes->pass, blesses->bless, goes->go. Returns None when the
    spelling rules cannot handle the verb confidently.
    """
    v = verb.lower()
    if v in IRREGULAR_VERBS:
        return IRREGULAR_VERBS[v]
    if v in SPECIAL_VERBS:
        return SPECIAL_VERBS[v]
    if not v.endswith("s") or v.endswith("ss") or v.endswith("us"):
        return None
    if v.endswith("ies") and len(v) > 3:
        return v[:-3] + "y"
    if re.search(r"(?:s|x|z|ch|sh|o)es$", v):
        return v[:-2]
    return v[:-1]


# ------------------------------------------------------------------
# Flagging heuristics
# ------------------------------------------------------------------

def flag_reasons(line):
    """Return a list of reasons this line must NOT be auto-converted.

    An empty list means the conversion rules may proceed.
    """
    reasons = []
    if '"' in line or "“" in line or "”" in line:
        reasons.append("contains quoted speech — pronouns inside a "
                       "quotation may belong to the speaker, not God")
    if CONTRACTION_RE.search(line):
        reasons.append("uses a contraction (He's / He'll / He'd) — "
                       "it can mean 'He is' or 'He has', so the tool "
                       "will not guess")
    if YOU_RE.search(line) and PRONOUN_RE.search(line):
        reasons.append("already uses 'you' alongside a third-person "
                       "pronoun — the referents are ambiguous")
    if reasons:
        return reasons

    # Human-referent heuristic: a lowercase he/him/his that is not the
    # first word of the line, in a line that also hints at a human.
    words = re.findall(r"[A-Za-z']+", line)
    lowered = [w.lower() for w in words]
    has_mid_lowercase = False
    for i, w in enumerate(words):
        if w in ("he", "him", "his", "himself") and i > 0:
            has_mid_lowercase = True
    if has_mid_lowercase:
        hints = HUMAN_HINT_WORDS.intersection(lowered)
        names = [w for i, w in enumerate(words)
                 if i > 0 and w[:1].isupper() and w not in DIVINE_WORDS]
        if hints:
            reasons.append(
                "lowercase pronoun in a line mentioning '%s' — it may "
                "refer to a person, not God" % sorted(hints)[0])
        elif names:
            reasons.append(
                "lowercase pronoun in a line naming '%s' — it may "
                "refer to that person, not God" % names[0])
    return reasons


# ------------------------------------------------------------------
# Conversion
# ------------------------------------------------------------------

class LineProblem(Exception):
    """Raised when a line cannot be converted confidently."""


def _convert_verb_phrase(text):
    """Convert 'He <verb>' and 'He <adverb> <verb>' phrases in text."""
    # Pronoun + adverb + verb.
    adv = "|".join(sorted(ADVERBS))

    def adv_repl(m):
        pron, adverb, verb = m.group(1), m.group(2), m.group(3)
        new_verb = des_verb(verb)
        if new_verb is None:
            raise LineProblem(
                "cannot safely convert the verb in '%s %s %s'"
                % (pron, adverb, verb))
        return "%s %s %s" % (match_case(pron, "you"), adverb,
                             match_case(verb, new_verb))

    text = re.sub(r"\b(He|he)\s+(%s)\s+([A-Za-z]+)\b" % adv,
                  adv_repl, text)

    # Pronoun + verb.
    def verb_repl(m):
        pron, verb = m.group(1), m.group(2)
        low = verb.lower()
        if low in SPECIAL_VERBS:
            return "%s %s" % (match_case(pron, "you"),
                              match_case(verb, SPECIAL_VERBS[low]))
        if low.endswith("s"):
            new_verb = des_verb(verb)
            if new_verb is None:
                raise LineProblem(
                    "cannot safely convert the verb in '%s %s'"
                    % (pron, verb))
            return "%s %s" % (match_case(pron, "you"),
                              match_case(verb, new_verb))
        # Verb needs no agreement change (past tense, etc.).
        return "%s %s" % (match_case(pron, "you"), verb)

    text = re.sub(r"\b(He|he)\s+([A-Za-z]+)\b", verb_repl, text)
    return text


def _convert_his(text):
    """Convert His/his: Your before a noun, Yours standing alone."""
    def repl(m):
        token = m.group(0)
        rest = text[m.end():]
        nxt = re.match(r"\s*([A-Za-z']+)", rest)
        standalone = False
        if nxt is None:
            standalone = True
        elif nxt.group(1).lower() in STANDALONE_NEXT:
            standalone = True
        return match_case(token, "yours" if standalone else "your")

    return re.sub(r"\b(?:His|his)\b", repl, text)


def convert_line(line):
    """Convert one lyric line. Returns (new_line, flag_reason_or_None).

    A flagged line is returned unchanged with the reason.
    """
    reasons = flag_reasons(line)
    if reasons:
        return line, "; ".join(reasons)
    if not PRONOUN_RE.search(line):
        return line, None
    try:
        out = _convert_verb_phrase(line)
    except LineProblem as exc:
        return line, str(exc)
    out = re.sub(r"\bHimself\b|\bhimself\b",
                 lambda m: match_case(m.group(0), "yourself"), out)
    out = re.sub(r"\bHim\b|\bhim\b",
                 lambda m: match_case(m.group(0), "you"), out)
    out = _convert_his(out)
    # Any He/he left over (followed by punctuation, "who", end of
    # line, ...) is a plain pronoun swap with no verb to agree.
    out = re.sub(r"\bHe\b|\bhe\b",
                 lambda m: match_case(m.group(0), "you"), out)
    return out, None


# ------------------------------------------------------------------
# File processing + report
# ------------------------------------------------------------------

def process(text):
    """Convert full lyrics text.

    Returns (converted_text, changed, flagged, counts) where changed
    and flagged are lists of dicts with line_no, section, original,
    converted / reason.
    """
    out_lines = []
    changed = []
    flagged = []
    section = "—"
    lyric_lines = 0
    for line_no, raw in enumerate(text.splitlines(), start=1):
        line = raw.rstrip("\n")
        if SECTION_LABEL_RE.match(line):
            section = line.strip().rstrip(":").strip("[]")
            out_lines.append(line)
            continue
        if not line.strip():
            out_lines.append(line)
            continue
        lyric_lines += 1
        new_line, reason = convert_line(line)
        if reason:
            flagged.append({"line_no": line_no, "section": section,
                            "original": line, "reason": reason})
            out_lines.append(line)
        elif new_line != line:
            changed.append({"line_no": line_no, "section": section,
                            "original": line, "converted": new_line})
            out_lines.append(new_line)
        else:
            out_lines.append(line)
    converted = "\n".join(out_lines)
    if text.endswith("\n"):
        converted += "\n"
    counts = {"lyric_lines": lyric_lines, "changed": len(changed),
              "flagged": len(flagged),
              "unchanged": lyric_lines - len(changed) - len(flagged)}
    return converted, changed, flagged, counts


def _md_cell(text):
    return text.replace("|", "\\|")


def build_report(source_name, changed, flagged, counts):
    lines = []
    lines.append("# Pronoun conversion review — %s" % source_name)
    lines.append("")
    lines.append("Converted by `pronoun_converter.py` (ProPresenter Tools). "
                 "Every changed line is listed below, and every line the "
                 "tool would not guess at is flagged with its reason.")
    lines.append("")
    lines.append("**Read the whole converted song through before using it "
                 "in a service.** The rules are careful, but only a person "
                 "who knows the song can tell whether a given 'He' meant "
                 "God, Jesus, or someone in the story.")
    lines.append("")
    lines.append("- Lyric lines: %d" % counts["lyric_lines"])
    lines.append("- Changed: %d" % counts["changed"])
    lines.append("- Flagged for human review: %d" % counts["flagged"])
    lines.append("- Unchanged: %d" % counts["unchanged"])
    lines.append("")
    lines.append("## Changed lines")
    lines.append("")
    if changed:
        lines.append("| Line | Section | Original | Converted |")
        lines.append("| --- | --- | --- | --- |")
        for c in changed:
            lines.append("| %d | %s | %s | %s |"
                         % (c["line_no"], _md_cell(c["section"]),
                            _md_cell(c["original"]),
                            _md_cell(c["converted"])))
    else:
        lines.append("No lines were changed.")
    lines.append("")
    lines.append("## Flagged for human review")
    lines.append("")
    lines.append("These lines are **unchanged** in the converted file. "
                 "Decide each one yourself, then edit the converted "
                 "file by hand if it should change.")
    lines.append("")
    if flagged:
        lines.append("| Line | Section | Line | Why flagged |")
        lines.append("| --- | --- | --- | --- |")
        for f in flagged:
            lines.append("| %d | %s | %s | %s |"
                         % (f["line_no"], _md_cell(f["section"]),
                            _md_cell(f["original"]),
                            _md_cell(f["reason"])))
    else:
        lines.append("Nothing was flagged.")
    lines.append("")
    return "\n".join(lines)


# ------------------------------------------------------------------
# Selftest
# ------------------------------------------------------------------

def run_selftest():
    checks = []

    def expect(line, expected):
        checks.append(("convert", line, expected))

    def expect_flag(line):
        checks.append(("flag", line, None))

    def expect_same(line):
        checks.append(("same", line, line))

    # Pronouns and verb agreement.
    expect("He is good", "You are good")
    expect("For he is good", "For you are good")
    expect("Sing it loud, for He is good", "Sing it loud, for You are good")
    expect("He was there before the dawn", "You were there before the dawn")
    expect("He has rescued me", "You have rescued me")
    expect("He does wonders", "You do wonders")
    expect("He will never leave me", "You will never leave me")
    expect("He reigns above the heavens", "You reign above the heavens")
    expect("He loves me", "You love me")
    expect("He leads me beside still waters",
           "You lead me beside still waters")
    expect("He watches over me", "You watch over me")
    expect("He carries every burden", "You carry every burden")
    expect("He passes by the broken", "You pass by the broken")
    expect("He blesses the humble", "You bless the humble")
    expect("He goes before me", "You go before me")
    # Pronoun + adverb + verb.
    expect("He always leads me home", "You always lead me home")
    expect("He still has the whole world in His hands",
           "You still have the whole world in Your hands")
    # Object and reflexive pronouns.
    expect("I will trust in Him alone", "I will trust in You alone")
    expect("He gave Himself for me", "You gave Yourself for me")
    # Possessives.
    expect("His love endures forever", "Your love endures forever")
    expect("His mercy follows me", "Your mercy follows me")
    expect("The glory is His", "The glory is Yours")
    expect("All glory is his", "All glory is yours")
    # Past-tense verb: pronoun only.
    expect("He made a way", "You made a way")
    # Flags: human referent, name, mixed you, quotes, contraction.
    expect_flag("And he told his brother what he had seen")
    expect_flag("Then he went with David to the river")
    expect_flag("You have called him by name")
    expect_flag('He cried, "Look what the Lord has done"')
    expect_flag("He's my rock and my fortress")
    # Already second person: untouched, unflagged.
    expect_same("You are the anchor of my soul")
    expect_same("We sing to the Lord with grateful hearts")

    failures = 0
    for kind, line, expected in checks:
        new_line, reason = convert_line(line)
        if kind == "convert":
            ok = reason is None and new_line == expected
            detail = "got %r (flag: %s)" % (new_line, reason)
        elif kind == "flag":
            ok = reason is not None and new_line == line
            detail = "got %r (flag: %s)" % (new_line, reason)
        else:
            ok = reason is None and new_line == expected
            detail = "got %r (flag: %s)" % (new_line, reason)
        print("%s: %r -> %s" % ("PASS" if ok else "FAIL", line,
                                "ok" if ok else detail))
        if not ok:
            failures += 1
    total = len(checks)
    print("SELFTEST: %d/%d checks passed" % (total - failures, total))
    return 1 if failures else 0


# ------------------------------------------------------------------
# Main
# ------------------------------------------------------------------

def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Convert worship lyrics from third-person 'He' "
                    "to second-person 'You', with a review report.")
    parser.add_argument("input", nargs="?",
                        help="plain-text lyrics file")
    parser.add_argument("-o", "--output",
                        help="converted lyrics file "
                             "(default: <input stem>-you-version.txt)")
    parser.add_argument("--report",
                        help="review report file "
                             "(default: <input stem>-review.md)")
    parser.add_argument("--report-only", action="store_true",
                        help="write only the review report")
    parser.add_argument("--selftest", action="store_true",
                        help="run the built-in checks and exit")
    args = parser.parse_args(argv)

    if args.selftest:
        return run_selftest()
    if not args.input:
        parser.error("an input lyrics file is required "
                     "(or use --selftest)")

    with open(args.input, "r", encoding="utf-8") as f:
        text = f.read()

    converted, changed, flagged, counts = process(text)

    stem, _ext = os.path.splitext(args.input)
    report_path = args.report or (stem + "-review.md")
    report = build_report(os.path.basename(args.input),
                          changed, flagged, counts)
    with open(report_path, "w", encoding="utf-8") as f:
        f.write(report)

    if not args.report_only:
        out_path = args.output or (stem + "-you-version.txt")
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(converted)
        print("Converted file: %s" % out_path)
    print("Review report: %s" % report_path)
    print("Lines: %d lyric, %d changed, %d flagged, %d unchanged"
          % (counts["lyric_lines"], counts["changed"],
             counts["flagged"], counts["unchanged"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
