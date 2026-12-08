#!/usr/bin/env python3
"""Regenerate muse_bot.py from src/bot_part1.py + bot_part2.py + bot_part3.py.

muse_bot.py = the module docstring + the three parts spliced in order,
with each part's notebook banner replaced by a one-line "# PART N — ..."
marker. This script splices the CURRENT muse_bot.py's fixed head/markers
around the fresh part bodies, so the output format never drifts.

Usage: python3 regen_muse_bot.py   (run from the bot folder)
"""
import os

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "src")
MB = os.path.join(HERE, "muse_bot.py")
EQ = "# " + "=" * 60 + "\n"


def part_body(name):
    text = open(os.path.join(SRC, name)).read()
    lines = text.split("\n")
    # banner = leading block: line of #===, comment lines, closing #===
    assert lines[0].startswith("# " + "=" * 10), f"{name}: unexpected banner"
    end = None
    for i in range(1, len(lines)):
        if lines[i].startswith("# " + "=" * 10):
            end = i
            break
    assert end is not None, f"{name}: banner has no closing line"
    body = "\n".join(lines[end + 1:])
    return body


def main():
    # Splice by the real banners in the built file ("# MUSE-QUALITY
    # BOT  |  PART N" + description + closing "# ===" line). The old
    # "# PART N — ..." markers no longer exist in muse_bot.py, so a
    # marker-based splice raised ValueError. Banners are preserved
    # exactly as they are in the built file; only the bodies (the
    # part files, banner stripped) are replaced.
    # SELF-CHECK section (src/bot_selfcheck.py) is spliced between
    # Part 2 and Part 3 — it must be DEFINED before Part 3 runs
    # (Part 3 ends with RESULT = run_bot(), which calls it).
    old = open(MB).read()
    eq = "# " + "=" * 60 + "\n"

    def banner_span(text, n):
        title = "# MUSE-QUALITY BOT  |  PART %d\n" % n
        ti = text.index(title)
        open_start = text.rindex(eq, 0, ti)
        close_start = text.index(eq, ti)
        return open_start, close_start + len(eq)

    SC_TITLE = "# MUSE-QUALITY BOT  |  SELF-CHECK + SELF-FIX\n"
    SC_BANNER = (eq + SC_TITLE
                 + "# src/bot_selfcheck.py — the bot checks its own\n"
                 + "# output, fixes fixable errors itself, and only\n"
                 + "# ships best professional Shorts (locked styles).\n"
                 + eq)

    def sc_span(text):
        ti = text.find(SC_TITLE)
        if ti < 0:
            return None
        open_start = text.rindex(eq, 0, ti)
        close_start = text.index(eq, ti)
        return open_start, close_start + len(eq)

    o1, c1 = banner_span(old, 1)
    o2, c2 = banner_span(old, 2)
    o3, c3 = banner_span(old, 3)
    sc = sc_span(old)

    def body(name):
        b = part_body(name)
        return b if b.endswith("\n") else b + "\n"

    new = (old[:c1] + body("bot_part1.py") + "\n"
           + old[o2:c2] + body("bot_part2.py") + "\n")
    if sc is not None:
        new += old[sc[0]:sc[1]] + body("bot_selfcheck.py") + "\n"
    else:
        new += SC_BANNER + body("bot_selfcheck.py") + "\n"
    new += old[o3:c3] + body("bot_part3.py")
    open(MB, "w").write(new)
    # NOTE: print the on-disk byte size, not len(new) — len() counts
    # characters, and the file's em dashes/bullets are multi-byte in
    # UTF-8, so len(new) understated the real size by ~1 KB.
    print(f"Regenerated {MB} ({os.path.getsize(MB)} bytes)")


if __name__ == "__main__":
    main()
