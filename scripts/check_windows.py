"""Exercise Start.cmd and the official embedded runtime on a clean Windows runner.

Only the pinned Python archive is fetched. The application itself is offline,
with a temporary profile, no browser, no bot credentials and an ephemeral port.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from urllib.request import ProxyHandler, Request, build_opener, urlopen
from zipfile import ZipFile

URL = "https://www.python.org/ftp/python/3.14.11/python-3.14.11-embed-amd64.zip"
SHA256 = "52b9775fe08eb7344068fb2ea161482cd78fdccbbe921603271cd60aaaec5964"
ROOT = Path(__file__).resolve().parents[1]


def extract(archive: Path, target: Path):
    if hashlib.sha256(archive.read_bytes()).hexdigest() != SHA256:
        raise ValueError("Unexpected embedded Python archive")
    with ZipFile(archive) as z:
        z.extractall(target)
    path = target / "python314._pth"
    content = path.read_text(encoding="utf-8")
    if "\n.\n" not in content:
        raise ValueError("Unexpected Python path configuration")
    path.write_text(content.replace("\n.\n", "\n.\n..\n", 1), encoding="utf-8", newline="\r\n")


def test_start(folder):
    env = {k: v for k, v in os.environ.items() if not k.startswith("EREBOR_")}
    env["EREBOR_DATA_DIR"] = str(folder / "user data")
    output = folder / "test-console.txt"
    with output.open("wb") as f:
        proc = subprocess.Popen(
            ["cmd.exe", "/d", "/c", "Start.cmd", "--offline", "--no-browser", "--port", "0"],
            cwd=folder,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=f,
            stderr=subprocess.STDOUT,
        )
        try:
            deadline = time.monotonic() + 35
            while proc.poll() is None and time.monotonic() < deadline:
                log = output.read_text(encoding="utf-8", errors="replace")
                url = re.search(r"http://127\.0\.0\.1:[0-9]+/", log)
                if url:
                    break
                time.sleep(0.2)
            else:
                raise RuntimeError(
                    "Server did not start. " + output.read_text(errors="replace")[:1800]
                )
            opener = build_opener(ProxyHandler({}))
            with opener.open(url.group(), timeout=5) as r:
                token = re.search(rb'name="erebor" content="([^"]+)"', r.read()).group(1)
            req = Request(url.group() + "api/state", headers={"X-Erebor": token.decode("ascii")})
            with opener.open(req, timeout=5) as r:
                data = json.load(r)
            if (
                not data["sync"]["offline"]
                or data["state"]["entries"]
                or len(data["markets"]) < 104
            ):
                raise RuntimeError("Unexpected local state")
            print("Windows launcher and SQLite passed.", len(data["markets"]), "bundled markets.")
        finally:
            if proc.poll() is None:
                subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], check=False)
                proc.wait(timeout=15)


def main():
    if os.name != "nt":
        raise SystemExit("Windows x64 only")
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp) / "Эребор test"
        folder.mkdir()
        archive = Path(tmp) / "python.zip"
        with urlopen(URL, timeout=40) as r, archive.open("wb") as f:
            shutil.copyfileobj(r, f)
        extract(archive, folder / "runtime")
        for file in [
            *ROOT.glob("*.py"),
            ROOT / "catalog.json",
            ROOT / "exchanges.json",
            ROOT / "Start.cmd",
        ]:
            shutil.copy2(file, folder)
        for name in ["web", "resources"]:
            if (ROOT / name).is_dir():
                shutil.copytree(ROOT / name, folder / name)
        test_start(folder)


if __name__ == "__main__":
    main()
