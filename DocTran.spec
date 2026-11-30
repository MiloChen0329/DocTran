# PyInstaller specification for the Windows GUI distribution.
from PyInstaller.utils.hooks import collect_all

markitdown_datas, markitdown_binaries, markitdown_hiddenimports = collect_all("markitdown")
ezdxf_datas, ezdxf_binaries, ezdxf_hiddenimports = collect_all("ezdxf")
openpyxl_datas, openpyxl_binaries, openpyxl_hiddenimports = collect_all("openpyxl")

analysis = Analysis(
    ["doctran/gui.py"],
    pathex=[],
    binaries=markitdown_binaries + ezdxf_binaries + openpyxl_binaries,
    datas=markitdown_datas + ezdxf_datas + openpyxl_datas,
    hiddenimports=markitdown_hiddenimports + ezdxf_hiddenimports + openpyxl_hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(analysis.pure)
executable = EXE(
    pyz,
    analysis.scripts,
    [],
    exclude_binaries=True,
    name="DocTran",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
)
collection = COLLECT(
    executable,
    analysis.binaries,
    analysis.datas,
    strip=False,
    upx=True,
    name="DocTran",
)
