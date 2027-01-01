#!/usr/bin/env python3
"""Write each combo's stats, as its author gave them, into combos.json.

Run from the repository root after combos.json or tools/stat_notes.json changes:
    python3 tools/build_stats.py          # write
    python3 tools/build_stats.py --check  # only report

Each combo whose author note ("n") names stats gets:
  sl  the line players see: "Sword main", "Melee + Defense + Fruit", "Sword or Fruit"
  st  the main damage stats in it, for the finder's Main stat filter
A combo whose author named none gets neither, and the site says so. Nothing here
is ever guessed from the moves.

Plain notes ("Fruit main", "Stats: Melee, Defense, Sword") are read by the rules
below. Any other wording needs a hand-read line in stat_notes.json: combo id ->
[line, note]. It only counts while the combo still has that exact note. An empty
line means the note does not really give stats. Notes the rules can't read and
nobody has read yet are listed by this script and show as not given.
"""
import json, os, re, sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
ORDER = ["Melee", "Defense", "Sword", "Gun", "Fruit"]
ST = r"(?:sword|melee|gun|fruit|defense)"
SEP = r"(?:\s*(?:,|;|/|&|\+|-|\band\b|\bor\b)\s*)+"
LIST = rf"{ST}(?:(?:{SEP}|\s+){ST})*"
BEFORE = re.compile(rf"\b({LIST}) (?:main|stat|hybrid|build)\b", re.I)
AFTER = re.compile(rf"\bstat\b ?[:=-]? ?(?:on|in|are|is|to)? ?:? ?({LIST})\b(?! (?:main|stat|hybrid|build))", re.I)
WORD = re.compile(r"\b(stat|main|maining|hybrid|maxed|points?|specs?)\b", re.I)
# Wording that can turn a plain reading around; such notes must be read by hand.
TRICKY = re.compile(r"\b(not|no|except|don.?t|if|also|better|instead|any|but|optional|less|least|without|either)\b|\b[01]\b", re.I)


def plain(n):
    """The note with one spelling for each stat and without amounts of 100+."""
    n = re.sub(r"stats?\s*:?\s*tba\b[.,/]?", " ", " " + n + " ", flags=re.I)
    for a, b in [(r"blox[- ]?fruits?\b", "fruit"), (r"\bdf\b", "fruit"), (r"mel ee", "melee"), (r"\b(def|defen[cs]e|defend|health)\b", "defense"),
                 (r"\b(sword|gun|fruit|melee|main|stat)s\b", r"\1"), (r"gunstats?", "gun stat"), (r"\bhybird\b", "hybrid"),
                 (r"(?<=melee)\s*:?\s*max\b|(?<=defense)\s*:?\s*max\b|(?<=sword)\s*:?\s*max\b|(?<=fruit)\s*:?\s*max\b", ""),
                 (r"(?<=sword|melee|fruit)[ :-]+\d[,.]?\d{3}\b|(?<=gun)[ :-]+\d[,.]?\d{3}\b|(?<=defense)[ :-]+\d[,.]?\d{3}\b", " "),
                 (r"\b\d[,.]?\d{3}\b(?=[ -]+" + ST + ")", " ")]:
        n = re.sub(a, b, n, flags=re.I)
    return re.sub(r"\s+([,.])", r"\1", re.sub(r"\s+", " ", n))


def line(words, sep):
    names = [x for x in ORDER if x in words]
    return names[0] + " main" if len(names) == 1 else sep.join(names)


def read(n):
    """(line, None) for a plain note, (None, why) for one that needs a person, (None, None) when it has no stats."""
    t = plain(n)
    ms = list(BEFORE.finditer(t)) + list(AFTER.finditer(t))
    left = [m for m in WORD.finditer(t) if not any(a.start() <= m.start() < a.end() for a in ms)]
    if not ms:
        return None, "stat word, no stats read" if left else None
    found = {tuple(sorted({x.capitalize() for x in re.findall(ST, m[1].lower())})) for m in ms}
    if len(found) > 1:
        return None, "names different stats"
    words = next(iter(found))
    if any(m.group() not in ("stat", "Stat", "STAT", "main", "Main") for m in left):
        return None, "more stat words"
    if any(TRICKY.search(t[max(0, m.start() - 25):m.end() + 25]) for m in ms) and (len(words) > 1 or re.search(r"hybrid|\bor\b", t, re.I)):
        return None, "tricky wording"
    txt = ms[0][1].lower()
    if words == ("Defense",):
        return None, "only defense"
    # "Fruit and Sword mains" means either kind of player.
    either = "Defense" not in words and (re.search(r"\bor\b|/", txt) or (len(words) == 2 and re.search(r"(?i)\b" + ST + r"s? (and|&) " + ST + r" mains\b", n)))
    return line(words, " or " if either else " + "), None


def mains(text):
    """Damage stats to filter by. Melee next to another stat is the usual base, not the main."""
    if text.startswith("Any"):
        out = [x for x in ("Fruit", "Gun", "Melee", "Sword") if x.lower() not in text]
        return out
    out = sorted(x for x in ORDER if x != "Defense" and x in text)
    if len(out) > 1 and "Melee" in out and not re.search(r"Melee or|or Melee$", text):
        out.remove("Melee")
    return out


def main():
    path = os.path.join(ROOT, "combos.json")
    raw = open(path, encoding="utf-8").read(); data = json.loads(raw)
    hand = json.load(open(os.path.join(ROOT, "tools", "stat_notes.json"), encoding="utf-8"))
    given = todo = 0
    for c in data["combos"]:
        n = c.get("n") or ""; h = hand.get(c["id"]); why = None
        if h and h[1] == n:
            text = h[0]
        else:
            text, why = read(n)
        if why:
            todo += 1; print("read by hand:", c["id"], "(" + why + ")", n[:160].replace("\n", " "))
        c.pop("sl", None); c.pop("st", None)
        if text:
            given += 1; c["sl"] = text
            if mains(text):
                c["st"] = mains(text)
    print(f"{given} combos with the author's stats, {len(data['combos']) - given} without, {todo} notes still to read")
    if "--check" not in sys.argv:
        # same layout as build_guides.py: header lines, then one combo per line
        head = raw.split('"combos":[', 1)[0]
        rows = ",\n".join(json.dumps(c, ensure_ascii=False, separators=(",", ":")) for c in data["combos"])
        with open(path, "w", encoding="utf-8") as f:
            f.write(head + '"combos":[\n' + rows + "\n]}\n")


if __name__ == "__main__":
    main()
