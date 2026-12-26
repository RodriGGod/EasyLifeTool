"""
What each running program is to the game booster: never listed, suggested to
close, better left open, or unknown. Pure tables and functions, no Windows calls.
"""
import os
import re

# Never listed, by the company in the program's version data (lower case, substring).
SECURITY_COMPANIES = (
    "avast", "avg technologies", "avira", "bitdefender", "eset", "kaspersky", "malwarebytes",
    "mcafee", "nortonlifelock", "gen digital", "symantec", "panda security", "sophos",
    "trend micro", "f-secure", "withsecure", "g data", "emsisoft", "webroot", "crowdstrike",
    "sentinelone", "comodo",
)
DRIVER_COMPANIES = (
    "nvidia", "advanced micro devices", "amd", "intel", "realtek", "qualcomm", "mediatek",
    "synaptics", "elan microelectronic", "conexant", "nahimic", "dolby", "waves audio",
)
# EZLife's own programs
OWN_NAMES = ("controlador.exe", "ezlife_config.exe", "ezlife_browser.exe", "ezlife_open.exe")

_BROWSER = "Web browser. Its tabs keep using memory and processor in the background."
_SYNC = "File sync. It uses disk and network while you play, and catches up when opened again."
_WORK = "Work or chat app. Not needed while playing."
_HELPER = "Background helper. It starts again with its program."
_LAUNCHER = "Game launcher. Many games need it, and games started from it can close with it."
_VOICE = "Voice chat. Leave it if you talk while playing."
_CAPTURE = "Recording or streaming. Leave it if you record or stream."
_DEVICE = "Software of your mouse, keyboard, headset or lights. Their settings can stop working without it."
_OVERLAY = "Performance monitor or overlay. Close it only if you do not use it in games."

# By exe name, lower case: (kind, why). "close" is suggested; "keep" is listed unticked.
KNOWN = {
    **dict.fromkeys(("chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe",
                     "opera_gx.exe", "vivaldi.exe", "arc.exe", "zen.exe", "librewolf.exe"), ("close", _BROWSER)),
    **dict.fromkeys(("onedrive.exe", "dropbox.exe", "googledrivefs.exe", "megasync.exe",
                     "icloudservices.exe", "iclouddrive.exe", "nextcloud.exe", "pcloud.exe"), ("close", _SYNC)),
    **dict.fromkeys(("teams.exe", "ms-teams.exe", "slack.exe", "zoom.exe", "outlook.exe", "olk.exe",
                     "winword.exe", "excel.exe", "powerpnt.exe", "onenote.exe", "skype.exe",
                     "telegram.exe", "whatsapp.exe", "thunderbird.exe", "notion.exe"), ("close", _WORK)),
    **dict.fromkeys(("creative cloud.exe", "ccxprocess.exe", "adobeipcbroker.exe", "coresync.exe",
                     "adobe desktop service.exe", "acrotray.exe", "jusched.exe",
                     "itunes helper.exe", "ituneshelper.exe"), ("close", _HELPER)),
    **dict.fromkeys(("steam.exe", "epicgameslauncher.exe", "battle.net.exe", "riotclientservices.exe",
                     "riotclientux.exe", "eadesktop.exe", "origin.exe", "upc.exe", "ubisoftconnect.exe",
                     "galaxyclient.exe", "xboxpcapp.exe", "gamebar.exe", "rockstar games launcher.exe",
                     "playnite.desktopapp.exe"), ("keep", _LAUNCHER)),
    **dict.fromkeys(("discord.exe", "discordptb.exe", "discordcanary.exe", "ts3client_win64.exe",
                     "teamspeak.exe", "mumble.exe", "guilded.exe"), ("keep", _VOICE)),
    **dict.fromkeys(("obs64.exe", "obs32.exe", "streamlabs obs.exe", "streamlabs desktop.exe",
                     "xsplit.core.exe", "streamdeck.exe", "voicemeeter.exe", "voicemeeterpro.exe",
                     "voicemeeter8.exe", "voicemeeter8x64.exe", "wavelink.exe", "medal.exe",
                     "streamer.bot.exe", "vtube studio.exe"), ("keep", _CAPTURE)),
    **dict.fromkeys(("lghub.exe", "lghub_agent.exe", "razer synapse 3.exe", "razerappengine.exe",
                     "icue.exe", "steelseriesgg.exe", "steelseriesggclient.exe", "armourycrate.exe",
                     "ngenuity.exe", "wootility.exe", "signalrgb.exe", "openrgb.exe"), ("keep", _DEVICE)),
    **dict.fromkeys(("msiafterburner.exe", "rtss.exe", "hwinfo64.exe", "fancontrol.exe",
                     "overwolf.exe", "playnite.fullscreenapp.exe"), ("keep", _OVERLAY)),
}


def _matches(company, names):
    """Is one of the names in the company, as whole words?"""
    company = (company or "").lower()
    return any(re.search(r"\b" + re.escape(name) + r"\b", company) for name in names)


def is_inside(path, folder):
    """Is `path` inside `folder`? Windows paths, whatever the case."""
    path, folder = path.replace("/", "\\").lower(), folder.replace("/", "\\").lower().rstrip("\\")
    return bool(folder) and path.startswith(folder + "\\")


def is_protected(exe, user, company_of, current_user, windows_dir):
    """
    Never offered: Windows itself, services and other users' programs, security
    products, driver software, and EZLife. `company_of(exe)` is only asked last.
    """
    if not exe or not user or user.lower() != current_user.lower():
        return True
    if is_inside(exe, windows_dir):
        return True
    if os.path.basename(exe.replace("\\", "/")).lower() in OWN_NAMES:
        return True
    company = company_of(exe)
    return _matches(company, SECURITY_COMPANIES) or _matches(company, DRIVER_COMPANIES)


def classify(exe_name, company):
    """
    Returns:
        (kind, why): kind is "close" (suggested), "keep" (better left open) or "other"
    """
    known = KNOWN.get(exe_name.lower())
    if known:
        return known
    maker = "Made by " + company + "." if company else "Its maker is not stated."
    return "other", "EZLife does not know this one. " + maker + " Close it only if you know you do not need it."
