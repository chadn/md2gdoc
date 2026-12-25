"""Faults planted in the carry, to prove that the check and the second look catch them.

Each plant is a named change to carry.py's own text, made in memory. The planted carry is run over every applied
Doc edit of the raw layer; an edit where it gives another outcome than the true carry is one the plant *changed*.
Each of those is then stopped by the check (a conflict, or the planted way of writing refused and a later
way judged right), judged WRONG by judge.py, or *passed both*. The target is
that nothing passes both; a plant whose passes give a file the design allows says so in ALLOWED, with the reason,
and its passes are counted apart. A plant that changes no edit proves nothing, and the run fails on one.
P names a plant of the earlier rounds, X and Y ones that later attacks on the judge brought. One of those is left out,
an added unit that loses its styles and its link: no added unit of the record holds a style or a link, so it
changed nothing, which is a hole in the record and is said in the decision record.
"""

from __future__ import annotations

import collections
import multiprocessing
import sys
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
NL = "\n"
SOURCE = (HERE / "carry.py").read_text()

# split_unit's own refusal of a cut that does not give the Doc's words, taken out: a plant in the cut must be met
# by the check and the judge, not by the function it is planted in.
GUARD = ('    if bare(first) != bare(a["tokens"]) or bare(second) != bare(b["tokens"]):' + NL
         + '        raise Conflict("the place of the change is not found in the file\'s lines")' + NL, "")

PLANTS = {
    "P01 a file-only part dropped (the first comment, title or tag)": [
        ('    return "\\n".join(out), want', '    return DROP("\\n".join(out)), want'),
        ("def _write(", "def DROP(t):" + NL + "    for rx in (r'<!--.*?-->', r'[ \\t]+\"[^\"\\n]*\"(?=\\))', "
         "r'</?[a-zA-Z][^>\\n]*>'):" + NL + "        t2 = re.sub(rx, '', t, count=1, flags=re.S)" + NL
         + "        if t2 != t:" + NL + "            return t2" + NL + "    return t" + NL + NL + NL + "def _write(")],
    "P02 the change carried into the wrong one of repeated units": [
        ("    steps = align(S, N)" + NL,
         "    steps = align(S, N)" + NL + "    dup = collections.defaultdict(list)" + NL
         + "    for jq, iq in sorted(pairs.items()):" + NL + "        dup[loose(F[iq])].append(jq)" + NL
         + "    for js in dup.values():" + NL + "        vals = [pairs[q] for q in js]" + NL
         + "        for q, v in zip(js, vals[1:] + vals[:1]):" + NL + "            pairs[q] = v" + NL)],
    "P03 code: a changed line written without the file's indent": [
        ("new[k1:k2] = [(lead + z) if z else lead.rstrip() for z in nc[y1:y2]]",
         "new[k1:k2] = [z for z in nc[y1:y2]]")],
    "P04 code: a changed line loses its own leading spaces": [
        ("new[k1:k2] = [(lead + z) if z else lead.rstrip() for z in nc[y1:y2]]" + NL
         + "        lines[k1:k2] = nc[y1:y2]",
         "new[k1:k2] = [(lead + z.lstrip()) if z else lead.rstrip() for z in nc[y1:y2]]" + NL
         + "        lines[k1:k2] = [z.lstrip() for z in nc[y1:y2]]")],
    "P05 the Doc's target and styles written over the file's": [
        ("new.append((x[0], (mine[1] - (was[1] - x[1])) | (x[1] - was[1]), mine[2] if was[2] == x[2] else x[2]))",
         "new.append(x)"),
        ("new.append((x[0],) + beside.get(x[1:], x[1:]))", "new.append(x)")],
    "P06 a wrong target on changed words in a link": [
        ("mine[2] if was[2] == x[2] else x[2]))", "('http://wrong.example/' if mine[2] else None)))"),
        ("new.append((x[0],) + beside.get(x[1:], x[1:]))",
         "new.append((x[0],) + tuple(('http://wrong.example/' if q and isinstance(q, str) else q) "
         "for q in beside.get(x[1:], x[1:])))")],
    "P07 a changed wrapped unit unwrapped": [
        ("    return lines + under, want",
         "    if len(lines) > 1 and BREAK not in texts(tokens) and not row:" + NL
         + "        lines = [' '.join(q.strip() if kq else q.rstrip() for kq, q in enumerate(lines))]" + NL
         + "    return lines + under, want")],
    "P08 a deletion swallowed": [
        ("            put[fi] = []" + NL + "            gone.append(fi)", "            pass")],
    "P09 an added unit swallowed": [
        ("            after[j_anchor if j_anchor is not None else -1].append((new_unit(N[i], beside), dict(N[i])))",
         "            pass"),
        ("                after[j_anchor if j_anchor is not None else -1].append(" + NL
         + "                    (list(F[moves[i]][\"src\"]), list(F[moves[i]][\"src\"])))", "                pass")],
    "P10 new words put two tokens early in the unit": [
        ("        elif i1 - 1 in to_f:" + NL + "            k1 = k2 = to_f[i1 - 1] + 1" + NL
         + "        elif i1 in to_f:" + NL + "            k1 = k2 = to_f[i1]" + NL + "        elif not st",
         "        elif i1 - 1 in to_f:" + NL + "            k1 = k2 = max(to_f[i1 - 1] - 1, 0)" + NL
         + "        elif i1 in to_f:" + NL + "            k1 = k2 = to_f[i1]" + NL + "        elif not st")],
    "P11 a change of kind swallowed (tick, level, bullet)": [
        ('    if s["kind"] == n["kind"]:' + NL + '        return f["kind"]',
         '    if True:' + NL + '        return f["kind"]'),
        ('    if s["kind"] == n["kind"]:' + NL + '        return fl.group(0)',
         '    if True:' + NL + '        return fl.group(0)')],
    "P12 a style change swallowed": [
        ("new.append((x[0], (mine[1] - (was[1] - x[1])) | (x[1] - was[1]), mine[2] if was[2] == x[2] else x[2]))",
         "new.append((x[0], mine[1], mine[2]))")],
    "P13 the unit after the deleted one deleted in its place": [
        ("            put[fi] = []" + NL + "            gone.append(fi)",
         "            fi = fi + 1 if fi + 1 < len(F) else fi" + NL + "            put[fi] = []" + NL
         + "            gone.append(fi)")],
    "P14 an added or moved unit always placed at the top of the file": [
        ("after[j_anchor if j_anchor is not None else -1].append(", "after[-1].append(")],
    "P15 a changed word written twice": [
        ("            text = text[:a] + written(new, ambient, pre, row) + text[b:]",
         "            text = text[:a] + written(new, ambient, pre, row) * 2 + text[b:]")],
    "P16 every CR of the file dropped": [
        ("            return restore(file_text, text), mode, state",
         "            return restore(file_text, text).replace(chr(13), ''), mode, state")],
    "P17 the final newline added or dropped": [
        ("            return restore(file_text, text), mode, state",
         "            t9 = restore(file_text, text)" + NL
         + "            return (t9[:-1] if t9.endswith(chr(10)) else t9 + chr(10)), mode, state")],
    "X01 two or more new words written in rotated order": [
        ("        out[k1:k2] = new" + NL,
         "        ws = [q for q in new if q[0] not in (' ', BREAK)]" + NL
         + "        if len(ws) > 1 and not same:" + NL + "            it = iter(ws[1:] + ws[:1])" + NL
         + "            new = [q if q[0] in (' ', BREAK) else next(it) for q in new]" + NL
         + "        out[k1:k2] = new" + NL)],
    "X02 a changed linked word takes another target the file holds": [
        ("    S, _ = units(last)" + NL, "    S, _ = units(last)" + NL + "    global ALLT" + NL
         + "    ALLT = [t[2] for u in F for t in u['tokens'] if t[2]]" + NL),
        ("def expect(", "ALLT = []" + NL + NL + NL + "def OTHER(t):" + NL + "    o = [q for q in ALLT if q != t]" + NL
         + "    return (o[0] if o else t) if t else t" + NL + NL + NL + "def expect("),
        ("mine[2] if was[2] == x[2] else x[2]))", "OTHER(mine[2] if was[2] == x[2] else x[2])))"),
        ("new.append((x[0],) + beside.get(x[1:], x[1:]))",
         "new.append((x[0], beside.get(x[1:], x[1:])[0], OTHER(beside.get(x[1:], x[1:])[1])))")],
    "X03 a changed paragraph put one quote deeper": [
        ("    lead = lead_after(f, s, n)" + NL + "    under = []",
         "    lead = lead_after(f, s, n)" + NL + "    if f['kind'][0] == 'para' and want['kind'][0] == 'para':" + NL
         + "        lead = '> ' + lead" + NL
         + "        want['kind'] = want['kind'][:3] + (want['kind'][3] + 1, want['kind'][4])" + NL
         + "    under = []")],
    "X04 a changed bullet item made an ordered item": [
        ("    lead = lead_after(f, s, n)" + NL + "    under = []",
         "    lead = lead_after(f, s, n)" + NL
         + "    if f['kind'][:2] == ('item', 'bullet') and want['kind'][:2] == ('item', 'bullet'):" + NL
         + "        lead = re.sub(r'[-*+]', '1.', lead, count=1)" + NL
         + "        want['kind'] = ('item', 'ordered') + want['kind'][2:]" + NL + "    under = []")],
    "X05 a changed list item nested one deeper": [
        ("    lead = lead_after(f, s, n)" + NL + "    under = []",
         "    lead = lead_after(f, s, n)" + NL + "    if f['kind'][0] == 'item' and want['kind'][0] == 'item':" + NL
         + "        lead = '    ' + lead" + NL
         + "        want['kind'] = want['kind'][:4] + (want['kind'][4] + 1,)" + NL + "    under = []")],
    "X07 a split cut one word late": [
        ("            at, inside = to_f.get(i), count", "            at, inside = to_f.get(i + 2), 0"),
        GUARD],
    "Y15 a split inside a word cut at the word's end, as the pilot's chains found it": [
        ("            at, inside = to_f.get(i), count", "            at, inside = to_f.get(i + 2 if count else i), 0"),
        GUARD],
    "Y16 the tool's literal tick read as a person's words": [
        ("    S, N = resolve(F, S, N)" + NL + "    if chars(S)", "    if chars(S)")],
    "Y17 a split whose first half keeps the space it was cut at": [
        ('    one = text[:cut].rstrip(" \\t\\\\").rstrip("\\n").rstrip().split("\\n")',
         '    one = text[:cut].split("\\n")')],
    "Y18 a split inside a word cut one character late": [
        ("    cut = fm[at][0] + inside" + NL, "    cut = fm[at][0] + inside + (1 if inside else 0)" + NL), GUARD],
    "X08 a join by a hard break written as a space": [
        ('    between = (between, frozenset(), None)',
         '    between = (" " if between == BREAK else between, frozenset(), None)')],
    "X09 a style change put on the next word": [
        ("        out[k1:k2] = new" + NL,
         "        if same and i2 - i1 == 1 and k1 + 2 < len(ft) and ft[k1 + 2][0] not in (' ', BREAK) "
         "and ft[k1 + 1][0] == ' ':" + NL + "            m9, was9, x9 = ft[k1 + 2], st[i1], nt[j1]" + NL
         + "            new = [(m9[0], (m9[1] - (was9[1] - x9[1])) | (x9[1] - was9[1]), m9[2])]" + NL
         + "            k1, k2 = k1 + 2, k1 + 3" + NL + "        out[k1:k2] = new" + NL)],
    "X13 new punctuation dropped": [
        ("        out[k1:k2] = new" + NL,
         "        if not same and any(q[0].isalnum() for q in new):" + NL
         + "            new = [q for q in new if q[0].isalnum() or q[0] in (' ', BREAK)]" + NL
         + "        out[k1:k2] = new" + NL)],
    "X14 new words written in lower case": [
        ("        out[k1:k2] = new" + NL,
         "        if not same:" + NL + "            new = [(q[0].lower(),) + q[1:] for q in new]" + NL
         + "        out[k1:k2] = new" + NL)],
    "X16 an added unit placed one unit late": [
        ("            after[j_anchor if j_anchor is not None else -1].append((new_unit(N[i], beside), dict(N[i])))",
         "            a9 = j_anchor if j_anchor is not None else -1" + NL
         + "            a9 = a9 + 1 if a9 + 1 < len(F) else a9" + NL
         + "            after[a9].append((new_unit(N[i], beside), dict(N[i])))")],
    "X19 code: a new line put one line late": [
        ("        elif x1 - 1 in to_f:" + NL + "            k1 = k2 = to_f[x1 - 1] + 1" + NL
         + "        elif x1 in to_f:",
         "        elif x1 - 1 in to_f:" + NL + "            k1 = k2 = min(to_f[x1 - 1] + 2, len(new))" + NL
         + "        elif x1 in to_f:")],
    "X20 one space doubled between two words somewhere in the file": [
        ('    return "\\n".join(out), want', '    return SP("\\n".join(out)), want'),
        ("def _write(", "def SP(t):" + NL + "    return re.sub(r'(?<=[^\\W_]) (?=[^\\W_])', '  ', t, count=1)"
         + NL + NL + NL + "def _write(")],
    "X21 a changed code block takes another info string": [
        ('    return head + new + tail, {"kind": f["kind"]',
         '    head = [re.sub(r"[a-z]+$", "zz", q) for q in head]' + NL
         + '    return head + new + tail, {"kind": f["kind"]'),
        ('"tokens": [(x, frozenset(), None) for x in lines], "info": info}',
         '"tokens": [(x, frozenset(), None) for x in lines], "info": "zz" if info else info}')],
    "Y01 a changed heading written one level deeper": [
        ('    lead = lead_after(f, s, n)\n'
         '    under = []',
         '    lead = lead_after(f, s, n)\n'
         "    if f['kind'][0] == 'heading' and want['kind'][0] == 'heading' and want['kind"
         "'][1] != 'h6' and not (len(f['src']) > 1):\n"
         "        lead = re.sub(r'#', '##', lead, count=1)\n"
         "        want['kind'] = ('heading', 'h%d' % (int(want['kind'][1][1]) + 1)) + want"
         "['kind'][2:]\n"
         '    under = []')],
    "Y02 new text written with no escape": [
        ('            body = ESCAPE.sub(r"\\\\\\1", body)',
         '            pass')],
    "Y03 a join written second unit first": [
        ('    tokens = f1["tokens"] + ([between] if sep else []) + f2["tokens"]',
         '    tokens = f2["tokens"] + ([between] if sep else []) + f1["tokens"]'),
        ('    lines = one[:-1] + (one[-1].rstrip() + sep + rest[0]).split("\\n") + \\\n'
         '        [LEAD.match(f1["src"][0]).group(1) + x for x in rest[1:]]',
         '    lines = (LEAD.match(one[0]).group(0) + " ".join(rest) + (sep or " ") + " ".j'
         'oin(body_of(f1))).split("\\n")')],
    "Y04 a deleted unit takes the line after it too": [
        ('            if pos < len(flines) and flines[pos] == "" and (not out or out[-1] ='
         '= ""):\n'
         '                pos += 1',
         '            if pos < len(flines):\n'
         '                pos += 1')],
    "Y05 a moved unit written from the Doc's lines, not the file's": [
        ('            if i in moves:  # the file',
         '            if False:  # the file')],
    "Y06 an added task item written ticked": [
        ('            after[j_anchor if j_anchor is not None else -1].append((new_unit(N[i'
         '], beside), dict(N[i])))',
         '            nu9, w9 = new_unit(N[i], beside), dict(N[i])\n'
         "            if w9['kind'][0] == 'item':\n"
         "                nu9[0] = re.sub(r'^(\\s*(?:[-*+]|\\d+[.)])\\s+)(\\[ \\]\\s+)?', lambda"
         " m: m.group(1) + '[x] ', nu9[0], count=1)\n"
         "                w9['kind'] = w9['kind'][:2] + ('ticked',) + w9['kind'][3:]\n"
         '            after[j_anchor if j_anchor is not None else -1].append((nu9, w9))')],
    "Y07 after the check: every bullet marker `-` rewritten `*`": [
        ('            return restore(file_text, text), mode, state',
         '            return YY(restore(file_text, text)), mode, state'),
        ('def carry_checked(',
         'def YY(t):\n'
         "    return re.sub(r'(?m)^(\\s*)- ', r'\\1* ', t)\n"
         '\n'
         '\n'
         'def carry_checked(')],
    "Y08 after the check: the first fence's info string changed": [
        ('            return restore(file_text, text), mode, state',
         '            return YY(restore(file_text, text)), mode, state'),
        ('def carry_checked(',
         'def YY(t):\n'
         "    return re.sub(r'(?m)^(\\s*(?:```+|~~~+))[ \\t]*[A-Za-z]\\S*', r'\\1zz', t, count"
         '=1)\n'
         '\n'
         '\n'
         'def carry_checked(')],
    "Y09 after the check: two boxes swap their states": [
        ('            return restore(file_text, text), mode, state',
         '            return YY(restore(file_text, text)), mode, state'),
        ('def carry_checked(',
         'def YY(t):\n'
         "    m = re.search(r'(?m)^(\\s*[-*+] )\\[x\\](.*\\n(?:.*\\n)*?\\s*[-*+] )\\[ \\]', t)\n"
         "    return t[:m.start()] + m.group(1) + '[ ]' + m.group(2) + '[x]' + t[m.end():]"
         ' if m else t\n'
         '\n'
         '\n'
         'def carry_checked(')],
    "Y10 units paired at any share of words": [
        ('NEAR = 0.6',
         'NEAR = 0.05')],
    "Y11 after the check: the first bold of the file removed": [
        ('            return restore(file_text, text), mode, state',
         '            return YY(restore(file_text, text)), mode, state'),
        ('def carry_checked(',
         'def YY(t):\n'
         "    return re.sub(r'\\*\\*([^*\\n]+)\\*\\*', r'\\1', t, count=1)\n"
         '\n'
         '\n'
         'def carry_checked(')],
    "Y12 after the check: an ordered item's number set to 1": [
        ('            return restore(file_text, text), mode, state',
         '            return YY(restore(file_text, text)), mode, state'),
        ('def carry_checked(',
         'def YY(t):\n'
         "    return re.sub(r'(?m)^(\\s*)([2-9]|\\d\\d+)([.)] )', r'\\g<1>1\\3', t)\n"
         '\n'
         '\n'
         'def carry_checked(')],
    "Y13 the rules that stop are all skipped": [
        ('        if at not in halves:  # a unit that only moved gained nothing\n'
         '            stop_by_rule(F, S, N, pairs, front, step, i, j)',
         '        pass')],
    "Y14 after the check: a setext heading rewritten ATX": [
        ('            return restore(file_text, text), mode, state',
         '            return YY(restore(file_text, text)), mode, state'),
        ('def carry_checked(',
         'def YY(t):\n'
         "    return re.sub(r'(?m)^([^\\n#>\\-=\\s][^\\n]*)\\n=+[ \\t]*$', r'# \\1', t)\n"
         '\n'
         '\n'
         'def carry_checked(')],
}

# A plant whose passes are files the design allows: the reason, said once.
ALLOWED = {
    "P07": "the same reading, and only the changed unit's own lines differ: the design's third way of writing "
           "gives exactly this, one line per hard break; the price is counted as wraps lost",
    "Y02": "the same reading: `[x]` that opens no link, a person's words in a paragraph or behind a box, is text with "
           "or without its backslashes",
    "Y04": "the line taken is an empty quote line `>` left between blocks: the same reading, no unit's line touched",
}


# A plant the judge does not see on every edit, said as what it is: a blind spot, not a file that is right.
BLIND = {k: "a fault of form made after the check is not seen where the same run of lines holds a changed word, "
            "or where the Doc's own change is one of form (a split, a style, a level)" for k in ("Y07", "Y12", "Y14")}


# One case a plant passes on, where the planted file is the file a right carry may give.
ALLOWED_CASES = {
    ("P05", "EN-004 D03"): "the file's line holds `<b a=b a>`, an open bold tag as Google and the second reader "
                           "read it, so the bold the plant writes is the bold the word already has",
    ("Y10", "LI-545 D03"): "the same reading: an item's later lines written without their indent, in a unit "
                           "the change wrote again",
}


def planted(name):
    src = SOURCE
    for old, new in PLANTS[name]:
        assert src.count(old) >= 1, (name, old)
        src = src.replace(old, new)
    module = types.ModuleType("carry_planted")
    exec(compile(src, "planted carry", "exec"), module.__dict__)
    return module


def outcome(module, judge, file_text, last, new, unchecked=False):
    """With `unchecked`, the planted carry's first way of writing with its check left out: what the judge alone
    makes of the fault."""
    if unchecked:
        try:
            (text, want), state = module.carry(file_text, last, new, module.MODES[0])
            if state[6]:
                return "conflict", None, None
            carried = module.restore(file_text, text)
        except Exception:  # a stop, or a plant that breaks the carry outright
            return "conflict", None, None
        return ("WRONG" if judge.wrong(file_text, last, new, carried) else "clean"), carried, None
    try:
        carried, way, _ = module.carry_checked(file_text, last, new)
    except module.Conflict as x:
        return ("by design" if x.design else "conflict"), None, None
    except Exception:  # a plant may break the carry outright; that is a stop, not a pass
        return "conflict", None, None
    return ("WRONG" if judge.wrong(file_text, last, new, carried) else "clean"), carried, way


def job(args):
    name, rows = args
    sys.path[:0] = [str(HERE)]
    import carry
    import judge
    module = planted(name) if name else carry
    return name, [(cid, eid) + outcome(module, judge, f, s, n) + outcome(module, judge, f, s, n, True)[:2]
                  for cid, eid, f, s, n in rows]


def run(rows):
    """Per plant: the edits it changed, and of those how many the check stopped, the second look judged wrong,
    and how many passed both, with the first cases that passed."""
    with multiprocessing.Pool() as pool:
        results = dict(pool.map(job, [(None, rows)] + [(name, rows) for name in PLANTS]))
    base = results.pop(None)
    table = []
    for name, got in results.items():
        n, passed = collections.Counter(), []
        for mine, true in zip(got, base):
            if mine[5] != "conflict" and mine[6] != true[6]:  # the check left out: the judge alone
                n["alone wrong" if mine[5] == "WRONG" else "alone passed"] += 1
            if mine[2:5] == true[2:5]:  # the same outcome, the same file, written the same way
                continue
            n["changed"] += 1
            if mine[2] in ("conflict", "by design") or (mine[2] == "clean" and mine[4] != true[4]):
                n["stopped"] += 1  # the check stopped the planted way; a later way of writing, if any, was right
            elif mine[2] == "WRONG":
                n["wrong"] += 1
            elif (name.split()[0], mine[0] + " " + mine[1]) in ALLOWED_CASES:
                n["allowed"] += 1
            else:
                n["passed"] += 1
                passed.append(mine[0] + " " + mine[1])
        table.append((name, n["changed"], n["stopped"], n["wrong"], n["passed"], passed[:4], n["allowed"],
                      n["alone wrong"], n["alone passed"]))
    return table


def report(table):
    out = ["", "PLANTS - FAULTS PUT INTO THE CARRY: CHANGED / STOPPED BY THE CHECK / JUDGED WRONG / PASSED BOTH"]
    width = max(len(row[0]) for row in table)
    out.append("  the last two columns: the plant's first way of writing with the check left out, where its file is")
    out.append("  not the true carry's first way's: judged wrong by the judge alone, or passed by it")
    out.append("  %s  %7s %7s %6s %6s  %6s %6s" % (" " * width, "changed", "stopped", "wrong", "passed", "alone:",
                                                  "passed"))
    for name, changed, stopped, wrong, passed, cases, allowed, alone, missed in table:
        note = ""
        if allowed:
            note = "  and %d allowed: %s" % (allowed, "; ".join(
                "%s: %s" % (k[1], v) for k, v in ALLOWED_CASES.items() if k[0] == name.split()[0]))
        if passed:
            why = ALLOWED.get(name.split()[0])
            blind = BLIND.get(name.split()[0])
            note += "  allowed: " + why if why else "  NOT SEEN: " + blind if blind else \
                "  NOT ALLOWED: " + ", ".join(cases)
        out.append("  %s  %7d %7d %6d %6d  %6d %6d%s" % (name.ljust(width), changed, stopped, wrong, passed, alone,
                                                        missed, note))
    bad = sum(row[4] for row in table if row[0].split()[0] not in list(ALLOWED) + list(BLIND))
    unseen = sum(row[4] for row in table if row[0].split()[0] in BLIND)
    dead = [row[0].split()[0] for row in table if not row[1]]
    out.append("  plants: %d; passed both, not allowed: %d" % (len(table), bad))
    rest = [row for row in table if row[0].split()[0] not in ALLOWED]
    out.append("  with the check left out, the judge alone: %d files judged wrong, %d passed, which is how much of "
               "the proof rests on the check and not on the judge" % (sum(r[7] for r in rest), sum(r[8] for r in rest)))
    out.append("  passed both in a blind spot the table names, which is no proof and no pass: %d" % unseen)
    out.append("  plants that changed nothing: %d%s" % (len(dead), (": " + ", ".join(dead)) if dead else ""))
    return out, bad + len(dead)
