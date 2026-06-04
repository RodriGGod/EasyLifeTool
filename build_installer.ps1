# Script para compilar EZLife Tool (PyInstaller + Inno Setup)
# - Hace build limpio con PyInstaller (--clean --noconfirm) para que sea reproducible
# - Luego arma el instalador con Inno Setup

Write-Host "====================================" -ForegroundColor Cyan
Write-Host "  EZLife Tool - Build Installer" -ForegroundColor Cyan
Write-Host "====================================" -ForegroundColor Cyan
Write-Host ""

$ErrorActionPreference = "Stop"
$repoRoot = Split-Path -Parent $MyInvocation.MyCommand.Definition
$srcDir = Join-Path $repoRoot "src"
# Build onedir combinado: los 3 exe quedan en dist\EZLife con _internal compartido.
$distDir = Join-Path $srcDir "dist\EZLife"

# -------- 1) Compilar los 3 .exe con PyInstaller (spec combinado onedir) --------

$pyinstaller = "pyinstaller"
try {
    & $pyinstaller --version | Out-Null
} catch {
    Write-Host "Error: PyInstaller no encontrado en PATH." -ForegroundColor Red
    Write-Host "   Instalalo con: pip install pyinstaller" -ForegroundColor Yellow
    exit 1
}

Write-Host "Compilando con PyInstaller (onedir combinado, build limpio, sin UPX)..." -ForegroundColor Green
Push-Location $srcDir
try {
    & $pyinstaller --clean --noconfirm ezlife.spec
    if ($LASTEXITCODE -ne 0) {
        Write-Host "Error al compilar ezlife.spec" -ForegroundColor Red
        exit 1
    }
} finally {
    Pop-Location
}

# -------- 2) Verificar que existen los .exe esperados --------

$exeFiles = @(
    (Join-Path $distDir "EZLife_Config.exe"),
    (Join-Path $distDir "controlador.exe"),
    (Join-Path $distDir "EZLife_Browser.exe")
)

$missing = @()
foreach ($file in $exeFiles) {
    if (-not (Test-Path $file)) {
        $missing += $file
    }
}

if ($missing.Count -gt 0) {
    Write-Host "Error: faltan archivos compilados:" -ForegroundColor Red
    $missing | ForEach-Object { Write-Host "   - $_" -ForegroundColor Yellow }
    exit 1
}

# -------- 3) Compilar el instalador Inno Setup --------

$iscc = "C:\Program Files (x86)\Inno Setup 6\ISCC.exe"

if (-not (Test-Path $iscc)) {
    Write-Host "Error: Inno Setup no encontrado en: $iscc" -ForegroundColor Red
    Write-Host "   Instalalo desde: https://jrsoftware.org/isdl.php" -ForegroundColor Yellow
    exit 1
}

Write-Host ""
Write-Host "Compilando instalador..." -ForegroundColor Green
& $iscc "setup_script.iss"

if ($LASTEXITCODE -ne 0) {
    Write-Host "Error al compilar el instalador" -ForegroundColor Red
    exit 1
}

Write-Host ""
Write-Host "Instalador compilado exitosamente!" -ForegroundColor Green

$outputFile = "Output\EZLifeInstaller.exe"
if (Test-Path $outputFile) {
    $size = (Get-Item $outputFile).Length / 1MB
    Write-Host "Ubicacion: $outputFile" -ForegroundColor Cyan
    Write-Host "Tamano: $([math]::Round($size, 2)) MB" -ForegroundColor Cyan
    Write-Host ""
    Write-Host "Deseas abrir la carpeta Output? (S/N)" -ForegroundColor Yellow
    $response = Read-Host
    if ($response -eq "S" -or $response -eq "s") {
        explorer.exe "Output"
    }
}
