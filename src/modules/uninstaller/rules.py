"""
What each program is, what happens without it, and whether to consider removing
it. Pure functions.

A recommendation always carries its reason. Size alone is never one, and neither
is the lack of a last-opened date.

kind:    "app", "game" or "system" (drivers and parts that other programs need)
advice:  "retired"  its maker no longer fixes its security holes
         "extra"    usually arrives together with something else
         "unused"   not opened for a long time, as far as Windows knows
         "broken"   its files are already gone, only the entry is left
         "keep"     removing it breaks other things
         None       nothing to say: it is up to the user
"""
import re
import time

UNUSED_DAYS = 180
DAY = 86400


def _table(rows):
    return [(re.compile(pattern, re.IGNORECASE), *rest) for pattern, *rest in rows]


# (pattern, what it is, why). Dates are the end of support announced by the maker.
RETIRED = _table([
    (r"adobe flash player", "Old plug-in for videos and games on web pages.",
     "Adobe ended it in December 2020 and browsers no longer use it."),
    (r"adobe shockwave", "Old plug-in for games on web pages.", "Adobe ended it in 2019."),
    (r"microsoft silverlight", "Old plug-in for videos on web pages.", "Microsoft ended it in October 2021."),
    (r"^quicktime", "Apple's old video player.", "Apple stopped fixing the Windows version in 2016."),
    (r"^java\b.*\b[67]\b( update|$)", "Old version of Java, which some programs use to run.",
     "It no longer gets free security fixes. If something needs Java, install a current version."),
    (r"^python 2\.", "Old version of the Python language.", "It has had no fixes since January 2020."),
    (r"^skype\b(?!.*business)", "Calls and chat.", "Microsoft closed the service in May 2025."),
])

# (pattern, what it is)
EXTRAS = _table([
    (r"mcafee security scan", "A scanner that checks for an antivirus. It does not protect the PC."),
    (r"webadvisor", "Browser add-on from McAfee that rates web pages."),
    (r"norton security scan", "A scanner that offers Norton's antivirus. It does not protect the PC."),
    (r"(avast|avg) secure browser", "A browser that comes with Avast and AVG."),
    (r"web companion", "Browser helper from Adaware."),
    (r"wildtangent", "Trial games that come with new PCs."),
    (r"\btoolbar\b|\bbing bar\b", "A bar added to the browser."),
])

_BREAKS = "Programs and games that use it may stop opening."

# (pattern, what it is, what happens without it)
SYSTEM = _table([
    (r"visual c\+\+.*(redistributable|runtime)", "Microsoft libraries that many programs and games share. "
     "Having several years at once is normal: each program uses its own.", _BREAKS),
    (r"microsoft (asp)?\.net|windows desktop runtime|\.net (framework|runtime)", "Microsoft libraries that many programs share.", _BREAKS),
    (r"webview2", "The part of Edge that other apps use to draw their windows, EZLife included.", _BREAKS),
    (r"\bdirectx\b|\bxna framework\b|\bopenal\b|\bphysx\b|vulkan run", "Graphics or sound libraries for games.", _BREAKS),
    (r"easy ?anti-?cheat|battleye|riot vanguard|faceit ac", "Anti-cheat system.",
     "The online games that require it will not let you play."),
    (r"nvidia.*(driver|controlador)|amd (software|chipset|radeon)|intel.*(driver|graphics|chipset|controlador)|realtek",
     "Driver, or the program that manages it.", "Graphics, sound or network may work worse or stop."),
    (r"^(?!.*(booster|easy|updater|genius|hub)).*\b(drivers?|controlador(es)?)\b", "Driver: lets Windows use a device.",
     "The device it belongs to may stop working."),
    (r"microsoft update health tools", "Microsoft tool that helps Windows updates install.",
     "Windows may install it again on its own."),
])

# (pattern, what it is, what happens without it or "")
KNOWN = _table([
    (r"^steam$", "Valve's game store and launcher.", "The games installed from Steam are deleted with it."),
    (r"epic games launcher", "Epic's game store and launcher.", "Its games do not open without it."),
    (r"^(ea app|origin)$", "EA's game store and launcher.", "Its games do not open without it."),
    (r"ubisoft connect|^uplay", "Ubisoft's game store and launcher.",
     "Ubisoft games do not open without it, including those bought on Steam."),
    (r"^battle\.net", "Blizzard's game store and launcher.", "Its games do not open without it."),
    (r"driver booster|driver easy|driver genius|driver updater", "Finds and installs drivers.",
     "Drivers already installed stay."),
    (r"google chrome|mozilla firefox|^brave|^opera|^vivaldi|microsoft edge$", "Web browser.",
     "Passwords and bookmarks that are not synced to an account can be lost."),
    (r"visual studio code|^cursor|^sublime text|^notepad\+\+", "Code editor.", "Your code is not deleted."),
    (r"^unity\b", "Unity game engine.", "Your projects stay, but you need this version to open them without converting."),
    (r"^blender", "3D modelling and animation.", "Your files stay."),
    (r"7-zip|winrar|^winzip", "Opens and creates ZIP, RAR and similar files.", ""),
    (r"vlc media player|^mpc-|media player classic|^k-lite", "Plays video and music.", ""),
    (r"^obs studio", "Records and streams the screen.", "Export your scenes first if you want to keep them."),
    (r"^discord", "Voice and text chat.", "Your account and messages stay online."),
    (r"^spotify", "Music streaming.", "Your account and playlists stay online; downloaded songs go."),
    (r"onedrive", "Syncs your files with Microsoft's cloud.",
     "Files that are only in the cloud are no longer seen from this PC."),
    (r"^git( |$)", "Keeps versions of code. Other code programs use it.", "Code editors lose their Git functions."),
    (r"^node\.js", "Runs JavaScript programs. Used to develop.", "Web projects on this PC will not run."),
    (r"^python (3|launcher)", "Python language. Used to develop and by some programs.",
     "Scripts and projects that use this version will not run."),
    (r"^java\b|openjdk|temurin", "Java, which some programs and games need.", "Those programs will not open."),
])

_GAME = re.compile(r"steam://uninstall|uplay://|riotclientservices|blizzard uninstaller|\\epic games\\", re.IGNORECASE)
_LAUNCHERS = re.compile(r"steam$|launcher|connect|riot client|^battle\.net|^ea app|^origin$|galaxy", re.IGNORECASE)


def is_game(program):
    if program["steam_id"]:
        return True
    if _LAUNCHERS.search(program["name"]):
        return False
    traces = " ".join(filter(None, (*(program["command"] or ()), program["folder"])))
    return bool(_GAME.search(traces)) or program["publisher"].lower() in ("gog.com", "riot games, inc")


def _find(table, name):
    return next((rest for pattern, *rest in table if pattern.search(name)), None)


def describe(program):
    """
    Returns:
        dict: {"kind", "what", "effect"}. `what` is "" when EZLife does not know it.
    """
    name = program["name"]
    if is_game(program):
        if program["steam_id"]:
            return {"kind": "game", "what": "Game installed from Steam.",
                    "effect": "It stays in your Steam library, so you can install it again. Saves that are not in "
                              "Steam Cloud can be lost."}
        return {"kind": "game", "what": "Game.",
                "effect": "Its files are deleted. Saves kept only on this PC can be lost."}
    system = _find(SYSTEM, name)
    if system:
        return {"kind": "system", "what": system[0], "effect": system[1]}
    known = _find(KNOWN, name)
    if known:
        return {"kind": "app", "what": known[0], "effect": known[1] or "Your files stay."}
    old = _find(RETIRED, name) or _find(EXTRAS, name)
    if old:
        return {"kind": "app", "what": old[0], "effect": "Your files stay."}
    return {"kind": "app", "what": "",
            "effect": "The program goes. Your documents normally stay; its settings may be deleted."}


def recommend(program, kind, now=None):
    """
    Returns:
        dict: {"advice", "reason"}
    """
    now = time.time() if now is None else now
    if program["own"]:
        return {"advice": None, "reason": "This is EZLife itself. Remove it from Windows if you want to."}
    if program["folder_missing"] and (program["uninstaller_missing"] or not program["command"]):
        return {"advice": "broken", "reason": "Its folder and its uninstaller no longer exist. The entry takes up no "
                "space; Windows offers to take it off the list if you uninstall it from Installed apps."}
    if kind == "system":
        return {"advice": "keep", "reason": "Other things on your PC depend on it."}
    retired = _find(RETIRED, program["name"])
    if retired:
        return {"advice": "retired", "reason": retired[1]}
    if _find(EXTRAS, program["name"]):
        return {"advice": "extra", "reason": "It usually gets installed along with another program. "
                "If you did not choose it, you do not need it."}
    if program["last_used"]:
        days = int((now - program["last_used"]) // DAY)
        # A recent installation means that someone wanted it recently
        if days >= UNUSED_DAYS and now - program["installed"] >= UNUSED_DAYS * DAY:
            return {"advice": "unused", "reason": f"Last opened {days // 30} months ago, as far as Windows knows. "
                    "Openings from another program may not be counted."}
    return {"advice": None, "reason": ""}


def present(program, now=None):
    """A program for the UI: without command, with its explanation."""
    now = time.time() if now is None else now
    about = describe(program)
    days = None if program["last_used"] is None else max(0, int((now - program["last_used"]) // DAY))
    return {
        **{key: program[key] for key in ("id", "name", "publisher", "version", "folder", "size", "running")},
        **about,
        **recommend(program, about["kind"], now),
        "installed": time.strftime("%Y-%m-%d", time.localtime(program["installed"])),
        "last_used_days": days,
        "removable": bool(program["command"]) and not program["own"] and not program["uninstaller_missing"],
    }
