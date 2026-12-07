# -*- mode: python ; coding: utf-8 -*-
"""冻结运行时、公共资源与版本信息。"""

import os
import tomllib
from pathlib import Path
from PyInstaller.utils.hooks import collect_submodules

directory = Path(SPECPATH)
engine = directory.parents[1]
resources = Path(os.environ["HETIAN_BUILD_RESOURCES"])
version = tomllib.loads((engine / "pyproject.toml").read_text())["project"]["version"]
a = Analysis(
    [str(directory / "desktop_entry.py")],
    pathex=[str(engine / "src"), str(engine / "vendor/ibapi-10.50.02")],
    datas=[(str(resources / "config"), "config"), (str(resources / "licenses"), "licenses"),
           (str(resources / "web"), "ibkr_engine/web"), (str(resources / "news-fixtures"), "ibkr_engine/news/fixtures")],
    hiddenimports=collect_submodules("ibapi.protobuf") + collect_submodules("uvicorn") + ["google._upb._message"],
    excludes=["pytest", "tkinter", "IPython"],
)
exe = EXE(PYZ(a.pure), a.scripts, [], exclude_binaries=True, name="合天", console=False,
          strip=False, upx=False, target_arch="arm64")
collection = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="合天")
app = BUNDLE(collection, name="合天.app", bundle_identifier="com.ibkrai.hetian.desktop",
             version=version, info_plist={"CFBundleVersion": version})
