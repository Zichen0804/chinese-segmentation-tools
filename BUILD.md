# Desktop build

The release packagers run from the repository root on Linux. Use Python 3.12 with openpyxl 3.1.5 and et_xmlfile 2.0.0, and Zig 0.14.1. The prebuilt desktop ZIPs include Python 3.10.17.

1. Create `portable/downloads`, `portable/release` and `reviewer/release`.
2. From the [20250409 python-build-standalone release](https://github.com/astral-sh/python-build-standalone/releases/tag/20250409), download the CPython 3.10.17 `install_only_stripped.tar.gz` archive for each target below. Verify the SHA256 sidecars. Place the archives in `portable/downloads` under the names shown.
   - `x86_64-pc-windows-msvc.tar.gz`
   - `aarch64-apple-darwin.tar.gz`
   - `x86_64-apple-darwin.tar.gz`
3. Make the Zig compiler and its bundled libraries available with its executable at `portable/downloads/zig/ziglang/zig`. Compile the launchers and package the apps with the following commands.

```sh
ZIG=portable/downloads/zig/ziglang/zig
"$ZIG" cc -target x86_64-windows-gnu -Os -s -municode -Wl,--subsystem,windows portable/build/win.c -o portable/build/ChineseVoting.exe
"$ZIG" cc -target aarch64-macos.12.0-none -Os portable/build/mac.c -o portable/build/mac-arm64
"$ZIG" cc -target x86_64-macos.12.0-none -Os portable/build/mac.c -o portable/build/mac-x64
python3 reviewer/build/build_launch.py
python3 portable/build/package.py
python3 reviewer/build/package.py
```

The two release directories contain the desktop ZIPs. The voting package includes the COMBO-SEG wheel in `portable/src/wheels`. Its checkpoint and the other model dependencies are fetched when running the application.
