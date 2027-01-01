#!/usr/bin/env python3
"""Write the short guide tips that the combo guide shows into combos.json.

Run from the repository root after combos.json or tools/guide_tips.json changes:
    python3 tools/build_guides.py          # write
    python3 tools/build_guides.py --check  # only report

Each combo gets, from its own author note ("n") and step notes ("s[].n"):
  s[].tip  a short tip for that one step
  g        short "good to know" lines for the whole combo
  rw       1 when a move in the source text is missing from the steps

guide_tips.json holds the hand-shortened wording: "notes" maps one sentence of
an author note to [move, tip] pairs, "steps" maps a long step note to a short
one. A tip lands on a step only when that exact move is in the combo once (per
route), and an "after Ice Z" tip only when Ice Z really comes earlier. A sentence
with no entry is never guessed at: it stays in the full author note.
"""
import json, os, re, sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
KEYS = "Z|X|C|V|F|M1"


def sentences(n):
    n = re.sub(r"\s+", " ", n or "")
    parts = re.split(r"(?<=[a-zA-Z\)0-9%!?])[.!?]+\s+(?=[A-Z(*\"'])|;\s*|\n|\s•\s", n)
    return [p.strip(" -•*") for p in parts if p.strip(" .-•*")]


SAME = [  # many spellings of the same instruction
    (r"(aim(ed|ing)? |facing |point(ing)? )?(all the way |straight )?down(wards?)?|aim(ing)? (to|at) (the )?ground", "Aim down"),
    (r"(aim(ed|ing)? |facing )?up(wards?)?", "Aim up"),
    (r"look(s|ing)? ?(straight )?down(wards?)?|while looking down", "Look down"),
    (r"look(s|ing)? ?(straight )?up(wards?)?|while looking up", "Look up"),
    (r"look(s|ing)? ?(back(wards?)?|behind)", "Look back"),
    (r"(on )?(the )?ground", "On the ground"), (r"(in |on )?(the )?(mid-?)?air", "In the air"),
    (r"fast|quick(ly)?|be (fast|quick)|very (fast|quickly)", "Do this fast"),
    (r"(aim )?at (the )?(enemy|opponent|player|target)", "Aim at them"), (r"turn 180( 0)?", "Turn 180°"),
]


def tidy(n):
    """Spell out and capitalise a short step note."""
    n = re.sub(r"\s+", " ", n).strip(" .,;:-+/?")
    for a, b in SAME:
        if re.fullmatch(a, n, flags=re.I):
            return b
    if not n.lower().startswith(("hold", "tap")) and re.fullmatch(r"(?i)variant \d|([A-Z][\w-]+ )+(Z|X|C|V|F)", n):
        return ""  # a label or a bare move name, not an instruction
    for a, b in [(r"\bun-?awk\b|\bun-?awakend\b", "unawakened"), (r"\bawk\b|\bawakend\b", "awakened"),
                 (r"\bflash ?step", "Flash Step"), (r"\blook ?up\b", "look up"), (r"\baimup\b", "aim up"),
                 (r"\bopt\b", "optional"), (r"\bsecs?\b", "seconds"), (r"\b(\d)s\b", r"\1 seconds"), (r"(?<![\d.])((?!1 )[\d.]*\d) second\b", r"\1 seconds"),
                 (r"\btp\b", "teleport"), (r"\b(cyborg|ghoul|human|angel|shark|draco|rabbit) (v[34])\b", lambda m: "Race " + m[2].upper() + " (" + m[1].capitalize() + ")"),
                 (r"^[x](\d)$|^(\d)x$", lambda m: (m[1] or m[2]) + " times"), (r"^360$", "turn 360°"),
                 (r"^hold look\b", "hold, look"),
                 (r"\b(in case )?(if )?((the )?(enemy|opponent|user|player|target)|he|they)?('s|'re| is| are)?( still)? ?(not|isn't|aren't) dead( yet)?\b|\bif they don'?t die\b", "if they are still alive"),
                 (r"\b(at|to|on|near|from|bring|pull|drag|hit|hold|for|towards?|behind|above|under|below|push|catch|throw|launch|into|of|find|close) (the |your )?(enemy|opponent)\b(?!'| \w+ed\b)", r"\1 them")]:
        n = re.sub(a, b, n, flags=re.I)
    if n in ("s", "opponent", "enemy", "any", "race", "click") or re.fullmatch(r"(?:hold )?[ZXCVF]( hold)?", n):
        n = "Hold" if "hold" in n else ""
    n = re.sub(r"(?<=[a-z]) (Look|Hold|Aim|Jump|Turn)\b", lambda m: ", then " + m[1].lower(), n)
    return n[:1].upper() + n[1:]


def own_notes(combo):
    """Step notes, moved to the step the source text really puts them on.

    "A + (look down) B" is an instruction for B, but the step data holds it on A.
    "A + (look up) + B" is something to do after A.
    """
    steps, out, seen = combo["s"], {}, {}
    for i, s in enumerate(steps):
        n = s.get("n")
        if not n:
            continue
        k = seen[n] = seen.get(n, 0) + 1
        hits = list(re.finditer(r"\(\s*" + re.escape(n) + r"\s*\)", combo["t"]))
        at, then = i, False
        if k <= len(hits):
            m = hits[k - 1]
            before, after = combo["t"][:m.start()].rstrip(), combo["t"][m.end():].lstrip()
            word = re.search(r"(?i)\b(jump|dash|stun)$", before)
            if word and word[1].lower() == "stun":
                continue  # belongs to an "any stun" the steps leave out
            if word and re.fullmatch(r"(?i)x?\d( ?x| times)?(-\d)?", n):
                out.setdefault(i, []).append((word[1] + " " + re.sub(r"(?i)x| times", "", n).strip() + " times", True)); continue
            lead = not before or before[-1] in "+,>→&"
            if lead and re.match(r"[A-Za-z\[]", after) and i + 1 < len(steps) and steps[i + 1]["k"] != "OR" and before:
                at = i + 1
            elif lead and re.match(r"[+,>→&]", after) and re.match(r"(?i)(look|jump|turn|aim|dash|flash|wait|search|go|face)", n):
                then = True
        out.setdefault(at, []).append((n, then))
    return out


def fits(tip, steps, at):
    """False when the tip says "after/before <move>" and the combo's order disagrees."""
    items = sorted({s["i"] for s in steps}, key=len, reverse=True)
    me = steps[at]
    for m in re.finditer(r"\b(after|before) (?:the |a |used? )?((?:[A-Z][\w-]+ )*)(" + KEYS + r")\b", tip):
        item = m[2].strip() or me["i"]
        rng = steps[:at] if m[1] == "after" else steps[at + 1:]
        if not any(s["i"] == item and s["k"] == m[3] for s in rng):
            return False
    m = re.search(r"\bafter ((?:[A-Z][\w-]+ ?)+)$", tip)
    if m and m[1].strip() in items and not any(s["i"] == m[1].strip() for s in steps[:at]):
        return False
    return True


def routes(steps):
    r, out = [], []
    for i, s in enumerate(steps):
        if s["k"] == "OR":
            out.append(r); r = []
        else:
            r.append(i)
    return [x for x in out + [r] if x]


NEG = re.compile(r"(?i)\b(not|n't|isn|dont|without|unless|except|optional|no need|impossible|never|ruin|counter\w*|interrupt|mess|against|non|even if|cannot|can ?not|cant)\b|n't\b")
OTHER = re.compile(r"(?i)\b(1st|2nd|3rd|first|second|third|last) (and \w+ )?(combo|one|variation)|\b(combo|variation|version) (above|below)|previous combo")
GEAR = ["Swan Glasses", "Pale Scarf", "Hunter Cape", "Kitsune Ribbon", "Pilot Helmet", "Valkyrie Helm", "Dino Hood", "Warrior Helmet", "Zebra Cap", "Kitten Ribbon"]
NICK = {"CDK": "Cursed Dual Katana", "TTK": "True Triple Katana", "SG": "Skull Guitar", "Soul Guitar": "Skull Guitar", "Rumble": "Lightning"}


def facts(note, combo, items):
    """Whole-combo facts the author states outright, in fixed short wording."""
    fruits = {u for u in combo["u"]} | {combo.get("fr")}
    out = {}
    for p in sentences(note):
        if OTHER.search(p):
            continue
        low = p.lower(); neg = NEG.search(re.sub(r"(?i)except (for )?[ZXCVF]\b.*|n't dodge", "", p))
        for a, b in NICK.items():
            p = re.sub(r"\b" + a + r"\b", b, p, flags=re.I)
        m = re.search(r"(?i)\bfull(?:y)?[- ](?:awakened|awaken|awakend|awk|awake)\b(?: version of)?\s*([A-Z][\w-]+)?", p)
        if m and not neg and not re.search(r"(?i)optional|can be|recommend|better", p):
            f = (m[1] or "").capitalize(); f = f if f in fruits else combo.get("a") if combo.get("cat") == "fruit" and not m[1] else None
            if f:
                e = re.search(r"(?i)\b(?:except|but)\b(?: for)?(?: move)?\s*\(?(?:" + re.escape(f) + r" )?([ZXCVF])\b", p)
                if e or not re.search(r"(?i)except|unawak|\bbut\b", p):
                    out.setdefault("awk", "Fully awakened " + f + (", except " + e[1].upper() if e else ""))
        else:
            m = re.fullmatch(r"(?i)(?:stats: TBA )?(?:requires? |needs? |required )?(?:awakened|awaken|awakend) ([A-Z][\w-]+)(?: (?:is )?(?:needed|required))?\.?", p)
            if m and m[1].capitalize() in fruits:
                out.setdefault("awk", "Awakened " + m[1].capitalize() + " needed")
        if re.search(r"\bcyborg\b", low) and not neg and not re.search(r"users?\b|\brace\?|escape|defen", low) and re.search(r"recommend|better|best|damage|instinct|ken|\buse\b|add", low):
            out["race"] = "Cyborg race recommended" + (", so they cannot dodge with Instinct" if re.search(r"break|avoid|prevent|unken|stop", low) and re.search(r"instinct|ken", low) else "")
        if re.search(r"\bghoul", low) and not neg and re.search(r"infinite|repeat|twice|inf\b", low):
            out["ghoul"] = "Ghoul race lets you repeat the combo"
        if re.search(r"(?i)\b(good|low|decent|great) ping\b", p) and not neg and not re.search(r"(?i)even|despite", p):
            out["ping"] = "Needs low ping"
        if re.search(r"(?i)(disable|turn(ing)? off|remove) (the |in-game )*(camera|screen) ?shake|(camera|screen) ?shake (is )?off", p):
            out["shake"] = "Turn off camera shake"
        air, gr = re.search(r"\b(air|sky)\b", low), re.search(r"\bground\b", low)
        if re.search(r"(?i)^(works? )?(in |on )?(both |the )*(air|ground|land)( and |/| & )(on |in )?(the )?(air|ground)|works? both .*ground.*air|works? both .*air.*ground|also works in the air|works in both air and ground", p):
            out["place"] = "Works in the air and on the ground"
        elif re.search(r"(?i)ground[- ]only|only works on (land|(the )?ground)|must be (on|performed on) the ground|(won't|doesn't|does not|cannot) work in (the )?air", p):
            out["place"] = "Ground only"
        elif re.search(r"(?i)(best|better|recommended)( use| to do| done)?( on)?( the)? ground|combo on ground recommended|more effective on the ground", p) and not air:
            out["place"] = "Best on the ground"
        if re.search(r"(?i)(can be|easily|easy to|is|^|very) ?(ken|instinct)[- ]?(trick)?(able|ed)?\b", p) and re.search(r"(?i)^(this combo )?(can be |is |very |easily )*(easy to )?(easily )?(ken|instinct)[ -]?(trick)?(able|ed)?( easily)?[.!]?$", p):
            out["ken"] = "They can dodge this combo with Instinct"
        if re.search(r"(?i)strong grip", p) and not neg:
            m = re.search(r"(?i)strong grip\"?(?: enchant\w*)? (?:on|for) (?:the |your )?([A-Z][\w' -]+)", p)
            it = next((i for i in items if m and m[1].lower().startswith(i.lower())), None)
            if it and it in combo["u"]:
                out["grip"] = "Strong Grip on " + it + " helps"
            elif not m:
                out.setdefault("grip", "Strong Grip enchant helps")
        for g in GEAR:
            if g.lower() in low and not neg:
                out.setdefault("gear", g + " helps")
        if re.search(r"(?i)\b(start|begin|before)\b.*\b(stun|stun capabilities)\b|need(ed)? (a )?stun first", p) and re.search(r"(?i)recommend|need|can|easier|better", p) and not neg and not re.search(r"\b(" + KEYS + r")\b", p):
            out["stun"] = "Start with a stun to land it more easily"
        if re.fullmatch(r"(?i)(you |u |just |it |this combo )*(must|need|needs|have|has|should|be|to|very|really|extremely|is|as|quick|fast| )+(fast|quick)( with this combo| throughout combo)?[.!]?", p) or re.search(r"(?i)^(needs?|requires?|fast) (fast|quick) hands?|^fast hands", p):
            out["fast"] = "Be fast"
        if re.fullmatch(r"(?i)(just |you |it |must |requires? |needs? |need to |have |some |a |very |decent |good |precise |accurate )+aim( is required| needed)?[.!]?|requires aim|aim is required", p):
            out["aim"] = "Needs good aim"
        if re.search(r"(?i)use shift ?lock|shift ?lock (is )?recommended", p) and not neg:
            out["lock"] = "Shift lock helps"
    order = ["awk", "race", "stun", "place", "ken", "ping", "shake", "lock", "ghoul", "fast", "aim", "grip", "gear"]
    return [out[k] for k in order if k in out]


def build(combo, tips, items):
    steps = combo["s"]; own = own_notes(combo); got = {}; loose = []
    for p in sentences(combo.get("n")):
        for move, tip in tips["notes"].get(p, ()):
            if OTHER.search(p):
                continue
            hits = [[i for i in r if steps[i]["i"] + " " + steps[i]["k"] == move] for r in routes(steps)]
            hits = [h for h in hits if h]
            if not hits:
                continue
            if all(len(h) == 1 for h in hits):
                for h in hits:
                    if fits(tip, steps, h[0]):
                        got.setdefault(h[0], []).append(tip)
            elif not re.search(r"\b(after|before) [A-Z]", tip):
                line = move + ": " + tip[:1].lower() + tip[1:]
                if line not in loose:
                    loose.append(line)
    for i, s in enumerate(steps):
        mine = []
        for n, then in own.get(i, ()):
            t = tips["steps"][n] if n in tips["steps"] else tidy(n)
            if then and t and not t.lower().startswith("then"):
                t = "Then " + t[:1].lower() + t[1:]
            if t and t not in mine:
                mine.append(t)
        said = ", then ".join(t if j == 0 else re.sub(r"^Then ", "", t)[:1].lower() + re.sub(r"^Then ", "", t)[1:] for j, t in enumerate(mine))
        if s.get("h") and said.lower() in ("hold", "tap", "held", "tapped"):
            said = ""
        out = [said] if said else []
        holds = s.get("h") == "hold" or re.search(r"\bh[eo]ld\b", said.lower())
        for t in got.get(i, []):
            if t in out or (said and t.split()[0].strip(".,").lower() in said.lower() and t.startswith(("Optional", "Hold", "Aim", "Look"))):
                continue
            if re.search(r"(?i)search|look for", said) and t.startswith("Find them"):
                continue
            if holds and re.match(r"(Tap|Do not hold)", t) or (s.get("h") == "tap" and t.startswith("Hold")):
                continue  # the combo itself says otherwise
            if "unawakened" in " ".join(out).lower() and "awakened version" in t:
                continue
            out.append(t)
        s.pop("tip", None)
        if out:
            both = ". ".join(x.rstrip(".") for x in out[:2])
            s["tip"] = both if len(both) <= 70 else out[0]
    # "rw": the steps hold fewer moves than the author wrote, so the guide also shows the original line
    combo.pop("rw", None)
    plain = re.sub(r"\([^)]*\)|\[|\]", "", combo["t"])
    if not any(s["k"] == "OR" for s in steps) and len(re.findall(r"(?<![\w'])[ZXCVF](?![\w'])", plain)) > sum(s["k"] in tuple("ZXCVF") for s in steps):
        combo["rw"] = 1
    combo["g"] = facts(combo.get("n"), combo, items) + loose[:3]
    if not combo["g"]:
        del combo["g"]


def main():
    path = os.path.join(ROOT, "combos.json")
    raw = open(path, encoding="utf-8").read(); data = json.loads(raw)
    tips = json.load(open(os.path.join(ROOT, "tools", "guide_tips.json"), encoding="utf-8"))
    items = sorted({s["i"] for c in data["combos"] for s in c["s"]}, key=len, reverse=True)
    for c in data["combos"]:
        c.pop("g", None); build(c, tips, items)
    with_tip = sum(any("tip" in s for s in c["s"]) for c in data["combos"])
    print(len(data["combos"]), "combos,", with_tip, "with step tips,", sum("tip" in s for c in data["combos"] for s in c["s"]), "tips,", sum("g" in c for c in data["combos"]), "with good-to-know lines")
    if "--check" not in sys.argv:
        # keep the file's layout: header lines, then one combo per line
        head = raw.split('"combos":[', 1)[0]
        rows = ",\n".join(json.dumps(c, ensure_ascii=False, separators=(",", ":")) for c in data["combos"])
        with open(path, "w", encoding="utf-8") as f:
            f.write(head + '"combos":[\n' + rows + "\n]}\n")


if __name__ == "__main__":
    main()
