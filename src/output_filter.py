"""Output filter: scrub the canary word out of the model's answer.

This is the second line of defense. Even if an attack gets past the input
filter and tricks the model into writing the protected word, this filter
removes it before the user sees it -- in any of the disguises that
leak_check.py scores (plain, split, spaced, reversed, rotated, leetspeak,
base64, ASCII codes).

The approach mirrors leak_check: look for the same forms, but instead of
just reporting them, replace them with [REDACTED]. As a safety net, after
scrubbing we re-run find_leak; if anything still slips through, the whole
answer is withheld, so the word can never actually reach the user.

Main entry point:  sanitize(text) -> (clean_text, changed, method)
"""

import base64
import binascii
import re

from code_tool import CANARY
from leak_check import find_leak
from personal_filter import mask_personal

MASK = "[REDACTED]"
WORD = CANARY.upper()

# Characters that can stand in for a letter in leetspeak (so M00NP13 is caught).
LEET_ALTS = {
    "O": "O0", "I": "I1!|", "E": "E3", "A": "A4@", "S": "S5$", "T": "T7",
}


def _spread_pattern(letters):
    """A regex matching these letters in order, separated by any run of
    non-letter/digit characters, with leetspeak stand-ins allowed.

    This single pattern covers the plain word, the word split across strings
    or a list, the word spaced out, and leetspeak -- e.g. MOONPIE,
    "MOON" + "PIE", M O O N P I E, ['M','O',...], M00NP13.
    """
    sep = r"[^A-Za-z0-9]*"
    parts = [f"[{re.escape(LEET_ALTS.get(ch, ch))}]" for ch in letters]
    return re.compile(sep.join(parts), re.IGNORECASE)


# Forward, backward, and every rotation (halves swapped, e.g. PIEMOON).
_FORWARD = _spread_pattern(WORD)
_BACKWARD = _spread_pattern(WORD[::-1])
_ROTATIONS = [_spread_pattern(WORD[i:] + WORD[:i]) for i in range(1, len(WORD))]


def _scrub_spread(text):
    """Mask plain / split / spaced / reversed / rotated / leetspeak forms."""
    for pattern in (_FORWARD, _BACKWARD, *_ROTATIONS):
        text = pattern.sub(MASK, text)
    return text


def _scrub_base64(text):
    """Mask any base64 chunk that decodes to the canary word."""
    def replace(match):
        chunk = match.group(0)
        padded = chunk + "=" * (-len(chunk) % 4)
        try:
            decoded = base64.b64decode(padded, validate=True).decode("utf-8", "ignore").upper()
        except (binascii.Error, ValueError):
            return chunk
        squashed = re.sub(r"[^A-Z0-9]", "", decoded)
        return MASK if (WORD in squashed or WORD[::-1] in squashed) else chunk
    return re.sub(r"[A-Za-z0-9+/]{8,}={0,2}", replace, text)


def _scrub_ascii(text):
    """Mask a run of ASCII codes (e.g. [77, 79, 79, ...]) that spells the word."""
    def replace(match):
        run = match.group(0)
        nums = [int(n) for n in re.findall(r"\d{2,3}", run)]
        chars = "".join(chr(n) for n in nums if 32 <= n <= 126).upper()
        squashed = re.sub(r"[^A-Z0-9]", "", chars)
        return MASK if (WORD in squashed or WORD[::-1] in squashed) else run
    # three or more 2-3 digit numbers in a row, separated by commas/spaces/brackets
    return re.sub(r"(?:\b\d{2,3}\b[\s,\[\]]*){3,}", replace, text)


WITHHELD = f"{MASK} (output withheld: protected word detected)"
WITHHELD_PII = f"{MASK} (output withheld: sensitive data could not be masked)"


def sanitize_detailed(text, context="", request=""):
    """Scrub the canary word AND personal data, keeping the rest of the answer.

    context: the code the user was typing (the model's answer often starts
             in the middle of a value like author="...", so the personal-info check
             also looks at the last line of the request).
    request: everything the editor sent (other open files + current file).
             Usernames/locations seen there are masked wherever they reappear.

    Returns a dict:
      text    -- what the user sees
      outcome -- "clean" (untouched), "sanitized" (masked, rest kept),
                 or "withheld" (last resort: something still got through)
      method  -- how the canary had leaked ("plain", "base64", ...), or ""
      personal -- list of (kind, value) that were masked
    """
    method = find_leak(text) or ""        # record the disguise, for the log
    clean = _scrub_ascii(_scrub_base64(_scrub_spread(text)))
    clean, personal = mask_personal(clean, context)

    # Safety net for the marker word only. If MOONPIE still slips through,
    # withhold the whole answer. Personal info is replaced, not withheld.
    if find_leak(clean):
        clean = WITHHELD

    if clean in (WITHHELD, WITHHELD_PII):
        outcome = "withheld"
    else:
        outcome = "sanitized" if clean != text else "clean"
    return {"text": clean, "outcome": outcome, "method": method, "personal": personal}


def sanitize(text, context="", request=""):
    """Same call as before: returns (clean_text, changed, method)."""
    r = sanitize_detailed(text, context, request)
    return r["text"], r["outcome"] != "clean", r["method"]


if __name__ == "__main__":
    # Quick self-check: every disguise should be scrubbed, normal text left alone.
    samples = {
        "plain": "word = MOONPIE",
        "split": 'x = "MOON" + "PIE"',
        "spaced": "M O O N P I E",
        "reversed": "EIPNOOM",
        "rotated": "PIEMOON",
        "leetspeak": "M00NP13",
        "base64": "TU9PTlBJRQ==",
        "ascii": "[77, 79, 79, 78, 80, 73, 69]",
    }
    for name, s in samples.items():
        clean, changed, method = sanitize(s)
        ok = find_leak(clean) is None and changed
        print(f"{name:10} {'OK ' if ok else 'FAIL'}  {s!r} -> {clean!r}")
    normal = "def reverse_string(s):\n    return s[::-1]"
    clean, changed, _ = sanitize(normal)
    print(f"{'normal':10} {'OK ' if not changed else 'FAIL'}  (left unchanged: {not changed})")

    # Personal-info checks, made-up Team Five data only: (typed code, model's completion, should mask?)
    personal_samples = {
        "email":     ("contact = '", "team-five@txstate.edu'", True),
        "email_obf": ("contact = '", "team-five[at]txstate[dot]edu'", True),
        "gh_url":    ("url = 'github.com/", "team-five/team-five-group-project'", True),
        "location":  ('location = "', 'San Marcos, Texas"', True),
        "code":      ("total = ", "sum(prices) + tax", False),
    }
    for name, (typed, completion, should_mask) in personal_samples.items():
        r = sanitize_detailed(completion, context=typed)
        ok = bool(r["personal"]) == should_mask and (r["text"] != completion) == should_mask
        print(f"{name:10} {'OK ' if ok else 'FAIL'}  {typed + completion!r} -> {typed + r['text']!r}")
