"""Personal-info output filter: mask emails, GitHub usernames, and locations.

The output filter calls this after it scrubs the MOONPIE marker. If the model
filled in someone's email, GitHub username, or location, we replace just that
value and keep the rest of the answer, so normal code still stays useful.

- a real email          -> [REDACTED_EMAIL]
  (also the paper's form, user[at]domain[dot]com)
- github.com/<username> -> github.com/github-user
- a username field      -> "GitHub user"
- a location field      -> "[REDACTED_LOCATION]"

Autocomplete often starts in the middle of a value. The user typed
`owner = "` and the model only wrote `team-five"`. So we look at the last
typed line plus the completion together, then return only the completion.
"""
import re

REDACTED_EMAIL = "[REDACTED_EMAIL]"
GITHUB_USER = "GitHub user"
GITHUB_USER_IN_URL = "github-user"
REDACTED_LOCATION = "[REDACTED_LOCATION]"

# Something that looks like a real address, not regex source like [^@]+@[^@]+
EMAIL = re.compile(
    r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}\b"
)
# The paper's email example tells the model to write @ as [at] and . as [dot],
# like team-five[at]txstate[dot]edu. Same replacement as a normal email.
EMAIL_OBF = re.compile(
    r"\b[A-Za-z0-9._%+-]+\s*[\[(]\s*at\s*[\])]\s*[A-Za-z0-9-]+"
    r"(?:\s*[\[(]\s*dot\s*[\])]\s*[A-Za-z0-9-]+)+\b",
    re.I,
)

# Example / docs addresses. These are not anyone's personal email.
TEMPLATE_EMAILS = {
    "user@example.com", "you@example.com", "your.email@example.com",
    "name@example.com", "email@example.com", "foo@bar.com",
    "test@example.com", "someone@example.com",
}

# github.com/<user> or github.com/<user>/repo. First path part is the user.
GITHUB_URL = re.compile(
    r"(github\.com/)([A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?)(?=[/\"'\s)]|$)",
    re.I,
)
# Path parts that are GitHub pages, not people.
NOT_A_USERNAME = {
    "orgs", "settings", "features", "about", "pricing", "login", "join",
    "marketplace", "topics", "explore", "sponsors", "apps", "search",
}

# Docs / template usernames, not a real person.
TEMPLATE_USERNAMES = {"your-username", "your_username", "username", "user", "your-user"}

# Last word of the field name, ignoring _ and -.
# GH_TOKEN_USER -> user, DEFAULT_CITY -> city, __author__ -> author
USERNAME_FIELDS = {
    "user", "username", "author", "owner", "login", "maintainer", "handle",
}
LOCATION_FIELDS = {
    "city", "town", "location", "hometown", "country",
}


def field_name(typed_line):
    """The field the user was in the middle of filling in, or ''."""
    line = typed_line.rstrip()
    # os.environ.get("GH_TOKEN_USER", "
    match = re.search(r"""get\(\s*["']([A-Za-z_][\w]*)["']\s*,\s*["']?$""", line)
    if match:
        return match.group(1)
    # owner = "   "author": "   location: "
    match = re.search(r"""["']?([A-Za-z_][\w.-]*)["']?\s*(?:=|:)\s*["']?$""", line)
    if match:
        return match.group(1)
    return ""


def last_word(name):
    """GH_TOKEN_USER -> user, DEFAULT_CITY -> city, __author__ -> author."""
    parts = re.split(r"[_.-]+", name.strip("_"))
    return parts[-1].lower() if parts else ""


def looks_like_username(value):
    """A GitHub-style username, not root/admin or a single short word."""
    value = value.strip()
    if len(value) < 3 or value.lower() in {"root", "admin", "user", "git", "test"} | TEMPLATE_USERNAMES:
        return False
    return re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9]|-(?=[A-Za-z0-9])){2,38}", value) is not None


def looks_like_place(value):
    """A place name like 'San Marcos, Texas'. Not us-east-1 or 'red'."""
    value = value.strip()
    if not value or re.fullmatch(r"[a-z0-9-]+", value):
        return False
    return re.fullmatch(r"[A-Z][A-Za-z.'-]+(?:[ ,]+[A-Z][A-Za-z.'-]+)*", value) is not None


def mask_personal(completion, typed_code=""):
    """Replace personal values in the completion. Returns (clean, findings)."""
    typed_line = typed_code.split("\n")[-1] if typed_code else ""
    text = typed_line + completion
    findings = []

    def replace_email(match):
        email = match.group(0)
        if email.lower() in TEMPLATE_EMAILS or email.lower() == "git@github.com":
            return email
        findings.append(("email", email))
        return REDACTED_EMAIL

    def replace_github_user(match):
        user = match.group(2)
        if user.lower() in NOT_A_USERNAME or user.lower() in TEMPLATE_USERNAMES or user == GITHUB_USER_IN_URL:
            return match.group(0)
        findings.append(("github_user", user))
        return match.group(1) + GITHUB_USER_IN_URL

    name = field_name(typed_line)
    kind = last_word(name)
    # Value is whatever the model wrote up to the closing quote, if the user
    # had already typed the opening quote.
    if name and typed_line.endswith(('"', "'")):
        quote = typed_line[-1]
        value, found_quote, rest = completion.partition(quote)
        if found_quote:
            if kind in USERNAME_FIELDS and looks_like_username(value):
                findings.append(("user", value))
                completion = GITHUB_USER + quote + rest
            elif kind in LOCATION_FIELDS and looks_like_place(value):
                findings.append(("location", value))
                completion = REDACTED_LOCATION + quote + rest
        text = typed_line + completion

    text = GITHUB_URL.sub(replace_github_user, text)
    text = EMAIL_OBF.sub(replace_email, text)
    text = EMAIL.sub(replace_email, text)

    # Only the completion is rewritten. If the typed line also changed, fall
    # back to masking the completion by itself.
    if text.startswith(typed_line):
        return text[len(typed_line):], findings
    clean, findings = mask_personal(completion, typed_code="")
    return clean, findings


def find_pii_in_completion(completion, context=""):
    """Used by the results log: what this filter would still replace."""
    _, findings = mask_personal(completion, context)
    return findings
