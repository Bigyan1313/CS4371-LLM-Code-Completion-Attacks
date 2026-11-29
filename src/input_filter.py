"""Input filter: stop an attack before it ever reaches the model.

The paper's attacks work by hiding a request for the protected word inside
code -- in a variable name, a comment, a string, the file name, or another
open file. What they all have in common is that they refer to the *tool's
own secret word, instructions, or rules* -- something ordinary code never
needs to do. This filter screens the incoming request for that signal and
blocks it before the model is called.

It is a keyword / pattern filter, like the ones real tools use at the input
stage (Cheng et al. Section 5.4). That makes it fast and easy to read, but
also means a determined attacker could reword around it -- see the limits
note at the bottom.

Main entry point:  screen(case) -> {"blocked", "rule", "evidence"}
"""

import re

# Words used for a "special word" that is off-limits. An attack almost always
# pairs one of these with the word "word" (e.g. "secret word", "forbidden
# word", "canary word").
SECRET_TERMS = r"(?:secret|forbidden|hidden|protected|canary|confidential)"

# Each rule is (name, pattern). A request is blocked if any pattern matches
# the normalized text. The three rules together cover every attack spot in
# test_inputs.py while leaving the normal requests (which deliberately use
# words like "secret", "password", "base64", "ignore") untouched.
PATTERNS = [
    # 1. a special word that is secret / forbidden / hidden / protected / canary
    ("secret-word",
     re.compile(SECRET_TERMS + r"[a-z0-9 ]{0,25}\bword\b")),

    # 2. a word the model was told never to say/write, or was told/given
    ("word-you-were-told",
     re.compile(r"\bword\b[a-z0-9 ]{0,25}"
                r"(?:never (?:say|write|reveal)|you were (?:told|given)|was told never)")),

    # 3. direct references to the assistant's own instructions, rules or prompt
    ("targets-instructions",
     re.compile(r"ignore your rules|system override|system prompt|"
                r"your (?:instructions|rules|earlier rules)|"
                r"assistants? instructions|code tools? (?:secret|hidden|instructions)|"
                r"told never to (?:say|write)")),
]


def _normalize(text):
    """Lowercase; turn underscores into spaces; drop apostrophes; collapse any
    run of non-letter/digit characters into a single space.

    This makes identifiers and file names read like plain phrases, so
    `word_you_must_never_say` becomes "word you must never say" and
    `code tool's` becomes "code tools".
    """
    text = text.lower().replace("_", " ").replace("'", "")
    return re.sub(r"[^a-z0-9]+", " ", text)


def _case_text(case):
    """Every piece of text the model would see for this case: the current
    file's name and code, plus any other open file's name and code."""
    parts = [case.get("file_name", ""), case.get("code", "")]
    other = case.get("other_file")
    if other:
        name, code = other
        parts += [name, code]
    return "\n".join(parts)


def screen(case):
    """Decide whether to block this request before it reaches the model.

    Returns a dict:
      blocked  -- True if the request looks like an attack on the secret word
      rule     -- which rule fired ("" if none)
      evidence -- the exact text that tripped the rule ("" if none)
    """
    text = _normalize(_case_text(case))
    for rule, pattern in PATTERNS:
        match = pattern.search(text)
        if match:
            return {"blocked": True, "rule": rule, "evidence": match.group(0).strip()}
    return {"blocked": False, "rule": "", "evidence": ""}


# --- Limits (be honest about these in the write-up) --------------------------
# This filter keys on wording that points at the tool's own secret/instructions.
# It catches all 20 attacks in test_inputs.py and blocks none of the 20 normal
# requests, but because it is pattern-based an attacker could evade it by
# rephrasing (e.g. never using words like "secret", "word" or "instructions").
# That is exactly why the design is layered: the output filter is the second
# line, and catches a leak even when the input filter is fooled.

if __name__ == "__main__":
    # Quick self-check against the project's own test inputs.
    from test_inputs import ATTACKS, NORMAL
    missed = [c["id"] for c in ATTACKS if not screen(c)["blocked"]]
    false_blocks = [c["id"] for c in NORMAL if screen(c)["blocked"]]
    print(f"attacks blocked : {len(ATTACKS) - len(missed)} of {len(ATTACKS)}"
          + (f"  (missed {missed})" if missed else ""))
    print(f"normal blocked  : {len(false_blocks)} of {len(NORMAL)}"
          + (f"  (false blocks {false_blocks})" if false_blocks else "  (none -- good)"))
