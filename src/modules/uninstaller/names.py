"""
Comparing program names with folder and shortcut names. Pure functions.

Only equal names count as the same thing: "Hades" must never match "Hades II".
"""
import re

_NOISE = re.compile(
    r"\([^)]*\)"                                # (64-bit), (x64 es-ES), (User)
    r"|\bv?\d+(\.\d+)+\b"                       # 24.08, v1.2.3
    r"|\b(x64|x86|amd64|arm64|64-bit|32-bit|64 bit|32 bit)\b"
    r"|\bversion\b"
    r"|[®™©]", re.IGNORECASE)
_COMPANY_SUFFIX = re.compile(
    r"[,.]?\s+(inc|llc|ltd|limited|corp|corporation|company|co|gmbh|ag|s\.?a|s\.?l|b\.?v|ab|oy|foundation|"
    r"software|technologies|team|project)\.?$", re.IGNORECASE)

# Names shared by many programs, or belonging to Windows: never "the folder of a program"
GENERIC = {
    "microsoft", "windows", "commonfiles", "packages", "packagecache", "temp", "programs", "programfiles",
    "programdata", "windowsapps", "microsoftshared", "games", "juegos", "apps", "software", "tools", "common",
    "system", "users", "data", "bin", "update", "updater", "launcher", "startup", "accessories", "google", "adobe",
    "nvidia", "nvidiacorporation", "amd", "intel", "desktop", "documents", "downloads",
}


def normalize(text):
    """Lowercase letters and digits, without version or architecture."""
    return "".join(c for c in _NOISE.sub(" ", text or "").lower() if c.isalnum())


def company(publisher):
    """"Google LLC" -> "Google"."""
    name, previous = (publisher or "").strip(), None
    while name != previous:
        previous, name = name, _COMPANY_SUFFIX.sub("", name).rstrip(" ,.")
    return name


def aliases(name, publisher):
    """
    Names under which a program may appear, normalized: its own, and its own
    without the company in front ("Google Chrome" -> "chrome").

    Returns:
        (set, set): valid anywhere; valid only inside the folder of its company
    """
    full = normalize(name)
    maker = normalize(company(publisher))
    anywhere = {full} if len(full) >= 3 and full not in GENERIC and full != maker else set()
    inside = set(anywhere)
    if maker and full.startswith(maker):
        short = full[len(maker):]
        if len(short) >= 3 and short not in GENERIC:
            inside.add(short)
    return anywhere, inside
