# -*- mode: python ; coding: utf-8 -*-
#
# Build combinado ONEDIR para EZLife Tool.
#
# Compila los CUATRO ejecutables en UNA sola carpeta (dist/EZLife) con un
# unico _internal compartido, de modo que los cuatro .exe queden codo con codo.
# Esto es obligatorio porque core/paths.get_install_dir() localiza los exe via
# os.path.dirname(sys.executable): TODOS deben vivir en el mismo directorio.
#
# Por que onedir y no onefile:
#   - onefile se autoextrae a %TEMP% en CADA arranque -> es el principal
#     disparador heuristico de antivirus en binarios PyInstaller, ademas de
#     ralentizar el primer arranque.
#   - onedir no extrae nada en runtime: menos falsos positivos y arranque rapido.
#
# Endurecimiento AV ya aplicado: sin UPX, version resource embebida e icono valido.

block_cipher = None

# --- GUI de configuracion (main.py -> EZLife_Config.exe) ---
a_config = Analysis(
    ['main.py'],
    pathex=[],
    binaries=[],
    datas=[('ui/web', 'ui/web')],
    hiddenimports=['core', 'modules', 'ui', 'utils'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

# --- Controlador en segundo plano (controlador.py -> controlador.exe) ---
a_controlador = Analysis(
    ['controlador.py'],
    pathex=[],
    binaries=[],
    datas=[],
    hiddenimports=['core', 'modules', 'utils'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

# --- Proxy/navegador (proxy.py -> EZLife_Browser.exe) ---
a_browser = Analysis(
    ['proxy.py'],
    pathex=[],
    binaries=[],
    datas=[],
    hiddenimports=['core', 'modules'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

# --- Abridor de archivos (open_file.py -> EZLife_Open.exe) ---
a_open = Analysis(
    ['open_file.py'],
    pathex=[],
    binaries=[],
    datas=[],
    hiddenimports=['core', 'modules'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz_config = PYZ(a_config.pure, a_config.zipped_data, cipher=block_cipher)
pyz_controlador = PYZ(a_controlador.pure, a_controlador.zipped_data, cipher=block_cipher)
pyz_browser = PYZ(a_browser.pure, a_browser.zipped_data, cipher=block_cipher)
pyz_open = PYZ(a_open.pure, a_open.zipped_data, cipher=block_cipher)

# En onedir: exclude_binaries=True. Las binaries/datas NO van al EXE,
# van al COLLECT compartido de mas abajo.
exe_config = EXE(
    pyz_config,
    a_config.scripts,
    [],
    exclude_binaries=True,
    name='EZLife_Config',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon='resources/EZlifeLogo.ico',
    version='version_config.txt',
)

exe_controlador = EXE(
    pyz_controlador,
    a_controlador.scripts,
    [],
    exclude_binaries=True,
    name='controlador',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon='resources/EZlifeLogo.ico',
    version='version_controlador.txt',
)

exe_browser = EXE(
    pyz_browser,
    a_browser.scripts,
    [],
    exclude_binaries=True,
    name='EZLife_Browser',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon='resources/EZbrowserLogo.ico',
    version='version_browser.txt',
)

exe_open = EXE(
    pyz_open,
    a_open.scripts,
    [],
    exclude_binaries=True,
    name='EZLife_Open',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon='resources/EZlifeLogo.ico',
    version='version_open.txt',
)

# COLLECT unico: los 4 exe al nivel superior de dist/EZLife y un _internal
# compartido. COLLECT deduplica las binaries comunes (runtime de Python, DLLs).
coll = COLLECT(
    exe_config,
    a_config.binaries,
    a_config.zipfiles,
    a_config.datas,
    exe_controlador,
    a_controlador.binaries,
    a_controlador.zipfiles,
    a_controlador.datas,
    exe_browser,
    a_browser.binaries,
    a_browser.zipfiles,
    a_browser.datas,
    exe_open,
    a_open.binaries,
    a_open.zipfiles,
    a_open.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='EZLife',
)
