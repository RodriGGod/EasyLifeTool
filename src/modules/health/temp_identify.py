"""
What is this temporary folder? Name patterns that are known for certain, then
what is inside. When neither tells, the answer is "unknown", never "safe".

Levels:
    "safe"     leftovers that the program does not need, or makes again
    "review"   recognised, but look at it first
    "unknown"  not identified
"""
import ctypes
import os
import re

# Things a person may have made or be missing. Their presence always means "review".
PERSONAL_EXTENSIONS = {
    ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".odt", ".ods", ".pdf", ".psd", ".ai", ".kra", ".blend",
    ".fbx", ".unity", ".unitypackage", ".prproj", ".aep", ".veg", ".mp4", ".mov", ".mkv", ".avi", ".jpg", ".jpeg",
    ".heic", ".raw", ".wav", ".flac", ".sav", ".kdbx", ".pst", ".p12", ".pfx",
}
JUNK_EXTENSIONS = {".tmp", ".temp", ".log", ".etl", ".dmp", ".mdmp"}
INSTALLER_EXTENSIONS = {".exe", ".msi", ".msix", ".cab"}

_AGAIN = "If a program needs it, it makes it again."
_DONE = "The program that made it has finished with it."

# (pattern, level, label, what happens if it is deleted). First match wins.
KNOWN_FOLDERS = [(re.compile(pattern, re.IGNORECASE), level, label, effect) for pattern, level, label, effect in (
    (r"_MEI\d+$", "safe", "Leftovers of closed Python apps", "They unpack here each time they open. " + _DONE),
    (r"\.net$", "safe", "Unpacked .NET apps", _AGAIN),
    (r"ns[a-z0-9]{2,6}\.tmp$", "safe", "Installer leftovers (NSIS)", _DONE),
    (r"is-[A-Z0-9]{5}\.tmp$", "safe", "Installer leftovers (Inno Setup)", _DONE),
    (r"7zS[0-9A-F]+(\.tmp)?$", "safe", "Installer leftovers (7-Zip)", _DONE),
    (r"\.opera$|opera installer", "safe", "Opera installer and updater", _AGAIN),
    (r"(scoped_dir|chrome_|edge_BITS_|msedge_)", "safe", "Chrome, Edge and similar apps", _AGAIN),
    (r"(npm-|npx-|yarn--|pip-|pnpm-)", "safe", "Code package downloads (npm, pip)", _AGAIN),
    (r"vscode-typescript", "safe", "VS Code code-completion cache", _AGAIN),
    (r"hsperfdata_", "safe", "Java performance data", _AGAIN),
    (r"(VBCSCompiler|MSBuildTemp)", "safe", "Visual Studio build files", _AGAIN),
    (r"(VSTelem|VSLogs|VSFeedback|servicehub$)", "safe", "Visual Studio logs", _AGAIN),
    (r"pytest-of-", "safe", "Python test runs", _AGAIN),
    (r"(7zO|7zE|Rar\$|wz[0-9a-f]{4}$)", "review", "Files opened from inside a ZIP or RAR",
     "If you edited one there and did not save it elsewhere, that is the only copy."),
)]

_RANDOM_NAME = re.compile(
    r"\{?[0-9A-F]{8}-([0-9A-F]{4}-){3}[0-9A-F]{12}\}?(\.tmp)?$|[0-9A-F]{8,}(\.tmp)?$", re.IGNORECASE)


def _answer(level, label, effect):
    return {"level": level, "label": label, "effect": effect}


def identify(entry, company_of=None):
    """
    Args:
        entry: {"name", "is_dir", "files" (count), "size", "extensions" (set),
                "programs" (paths of its .exe and .dll, best candidates first)}
        company_of: function(path) -> company name or None (for tests)
    """
    company_of = company_of or file_company
    extensions = entry["extensions"]

    if entry["is_dir"] and entry["files"] == 0:
        return _answer("safe", "Empty folders", "There is nothing inside.")
    if extensions & PERSONAL_EXTENSIONS:
        where = "Folders" if entry["is_dir"] else "Loose files"
        return _answer("review", f"{where} with documents, photos, audio or video",
                       "They may be copies, or something of yours. Open them before deciding.")
    if not entry["is_dir"]:
        if extensions <= JUNK_EXTENSIONS and extensions:
            return _answer("safe", "Loose logs and .tmp files", "Only useful to investigate a past error.")
        if extensions <= INSTALLER_EXTENSIONS and extensions:
            return _answer("review", "Loose installers", "Already installed programs do not need them.")
        return _answer("unknown", "Other loose files", "EZLife cannot tell which program made them.")

    for pattern, level, label, effect in KNOWN_FOLDERS:
        if pattern.match(entry["name"]):
            return _answer(level, label, effect)

    companies = list(filter(None, (company_of(path) for path in entry["programs"])))
    if companies:
        # Microsoft libraries travel inside everybody's programs: they are the last clue
        company = next((c for c in companies if not c.lower().startswith("microsoft")), companies[0])
        return _answer("review", f"Program files from {company}",
                       "Usually what an installer or updater left behind. If that program works, it can go.")
    if extensions <= JUNK_EXTENSIONS and extensions:
        return _answer("safe", "Folders with only logs and .tmp files", "Only useful to investigate a past error.")
    if _RANDOM_NAME.match(entry["name"]):
        return _answer("unknown", "Folders with random names", "EZLife cannot tell which program made them.")
    return _answer("unknown", entry["name"], "EZLife cannot tell which program made it.")


def file_company(path, field="CompanyName"):
    """CompanyName (or another text field) from the version data of an .exe or .dll, or None."""
    version = ctypes.WinDLL("version")
    size = version.GetFileVersionInfoSizeW(ctypes.c_wchar_p(path), None)
    if not size:
        return None
    data = ctypes.create_string_buffer(size)
    if not version.GetFileVersionInfoW(ctypes.c_wchar_p(path), 0, size, data):
        return None

    def query(block):
        pointer, length = ctypes.c_void_p(), ctypes.c_uint()
        found = version.VerQueryValueW(data, ctypes.c_wchar_p(block), ctypes.byref(pointer), ctypes.byref(length))
        return (pointer.value, length.value) if found and length.value else (None, 0)

    address, length = query(r"\VarFileInfo\Translation")
    if not address or length < 4:
        return None
    language, codepage = (ctypes.c_uint16 * 2).from_address(address)
    address, _ = query(rf"\StringFileInfo\{language:04x}{codepage:04x}\{field}")
    return (ctypes.wstring_at(address).strip() or None) if address else None


def rank_programs(programs, limit=4):
    """[(size, path)] -> paths most likely to name the program: .exe first, then the biggest."""
    ordered = sorted(programs, key=lambda p: (os.path.splitext(p[1])[1].lower() != ".exe", -p[0]))
    return [path for _, path in ordered[:limit]]
