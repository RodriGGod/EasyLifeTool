"""
Read-only: which drivers are installed, what PC this is, and which driver
updates Windows Update offers for it. Each function returns plain data and
raises when it cannot read it; the judgement lives in rules.py.
"""
from modules.health.collectors import _powershell

_CATCH = "} catch { [Console]::Error.WriteLine($_.Exception.Message); exit 1 }"


def installed():
    """
    Every device that has a driver, as Device Manager knows it, and the maker
    of the PC and of its motherboard.

    Returns:
        dict: {"devices": [{"name", "device_class", "manufacturer", "provider",
               "version", "date", "hardware_id"}], "pc": {...}}
    """
    return _powershell(
        "$ErrorActionPreference = 'Stop'; try { "
        "$list = @(Get-CimInstance -ClassName Win32_PnPSignedDriver | "
        "Where-Object { $_.DeviceName -and $_.DriverVersion } | ForEach-Object { @{ "
        "name = $_.DeviceName; device_class = $_.DeviceClass; manufacturer = $_.Manufacturer; "
        "provider = $_.DriverProviderName; version = $_.DriverVersion; "
        "date = $(if ($_.DriverDate) { $_.DriverDate.ToString('yyyy-MM-dd') } else { $null }); "
        "hardware_id = $_.HardWareID } }); "
        "$pc = Get-CimInstance -ClassName Win32_ComputerSystem; "
        "$board = Get-CimInstance -ClassName Win32_BaseBoard | Select-Object -First 1; "
        "@{ devices = $list; pc = @{ manufacturer = $pc.Manufacturer; model = $pc.Model; "
        "board_manufacturer = $board.Manufacturer; board_model = $board.Product } } "
        "| ConvertTo-Json -Compress -Depth 4 " + _CATCH,
        timeout=120,
    )


def pending():
    """
    Ask Windows Update which driver updates it has for this PC. Can take minutes.

    Returns:
        dict: {"updates": [{"id", "title", "model", "manufacturer", "provider",
               "device_class", "date", "hardware_id", "size", "optional"}]}
    """
    return _powershell(
        "$ErrorActionPreference = 'Stop'; try { "
        "$session = New-Object -ComObject Microsoft.Update.Session; "
        "$found = $session.CreateUpdateSearcher().Search("
        "'IsInstalled=0 and IsHidden=0 and Type=''Driver'''); "
        "$list = @($found.Updates | ForEach-Object { @{ "
        "id = $_.Identity.UpdateID; title = $_.Title; model = $_.DriverModel; "
        "manufacturer = $_.DriverManufacturer; provider = $_.DriverProvider; "
        "device_class = $_.DriverClass; "
        "date = $(if ($_.DriverVerDate) { ([datetime]$_.DriverVerDate).ToString('yyyy-MM-dd') } else { $null }); "
        "hardware_id = $_.DriverHardwareID; size = [double]$_.MaxDownloadSize; "
        "optional = [bool]$_.BrowseOnly } }); "
        "@{ updates = $list } | ConvertTo-Json -Compress -Depth 4 " + _CATCH,
        timeout=300,
    )
