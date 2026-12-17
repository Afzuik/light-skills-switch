"""Prepare a relocatable, universal Python runtime from the verified PSF installer."""

import pathlib
import shutil
import subprocess
import sys
import zipfile

source, contents = map(pathlib.Path, sys.argv[1:])
stdlib = source / "lib/python3.14"
res = contents / "Resources"
frameworks = contents / "Frameworks"
frameworks.mkdir()
library = frameworks / "libpython3.14.dylib"
shutil.copyfile(source / "Python", library)
shutil.copyfile(stdlib / "LICENSE.txt", res / "Python-LICENSE.txt")
(res / "Python-runtime.txt").write_text(
    "CPython 3.14.11, Python Software Foundation.\n"
    "Redistributed as a subset with a relocated library, isolated launcher, "
    "and zipped standard library. See Python-LICENSE.txt.\n"
)
subprocess.run(
    [
        "install_name_tool",
        "-id",
        "@executable_path/../Frameworks/" + library.name,
        library,
    ],
    check=True,
)
# Use CPython's built-in digest modules instead of external OpenSSL libraries.
modules = """
_bisect _blake2 _bz2 _codecs_cn _codecs_hk _codecs_iso2022 _codecs_jp
_codecs_kr _codecs_tw _csv _ctypes _decimal _heapq _json _lzma _md5
_multibytecodec _pickle _posixsubprocess _random _sha1 _sha2 _sha3 _socket
_struct _uuid array binascii fcntl grp math mmap select unicodedata zlib
"""
for name in modules.split():
    (ext,) = (stdlib / "lib-dynload").glob(name + ".*.so")
    shutil.copyfile(ext, frameworks / ext.name)
for binary in frameworks.iterdir():
    subprocess.run(["lipo", binary, "-verify_arch", "arm64", "x86_64"], check=True)
    links = subprocess.check_output(["otool", "-L", binary], text=True)
    for line in links.splitlines():
        if line.startswith("\t") and not line.strip().startswith(
            ("/System/", "/usr/lib/", "@executable_path/")
        ):
            raise RuntimeError("Unexpected runtime dependency: " + line)
    subprocess.run(["codesign", "--force", "-s", "-", binary], check=True)

skip = {
    "test",
    "tests",
    "site-packages",
    "idlelib",
    "tkinter",
    "turtledemo",
    "venv",
    "ensurepip",
    "unittest",
    "lib-dynload",
    "_pyrepl",
    "asyncio",
    "multiprocessing",
}
with zipfile.ZipFile(res / "stdlib.zip", "w") as out:
    for file in sorted(stdlib.rglob("*.py")):
        rel = file.relative_to(stdlib)
        if not skip.intersection(rel.parts) and not file.name.startswith(
            "_sysconfigdata"
        ):
            out.write(file, rel.as_posix())
