#!/usr/bin/env python3
"""Download Qwen3-VL-Embedding-2B and the optional CPU visual runtime for TraceFS.

Standard library only (Python 3.12+). Reads manifest.json and runtime-manifest.json
next to this script.

    # model only
    python download.py --out "C:\\path\\to\\TraceFS\\models\\Qwen3-VL-Embedding-2B"

    # model + portable runtime (no conda / system Python needed afterwards)
    python download.py --out "C:\\path\\to\\TraceFS\\models\\Qwen3-VL-Embedding-2B" `
                       --runtime-dir "C:\\path\\to\\TraceFS\\runtime\\visual-py312"

    # only the runtime
    python download.py --runtime-only --runtime-dir "C:\\path\\to\\TraceFS\\runtime\\visual-py312"

    # verify existing files only
    python download.py --check-only --out ... --runtime-dir ...

The 4.25 GB model.safetensors is stored as three release assets because GitHub
limits each release asset to 2 GiB. They are raw slices, concatenated in order.
The runtime ZIP contains an embedded Python 3.12.7 and all packages; extract it
and point TRACEFS_VISUAL_PYTHON at <runtime-dir>/python/python.exe.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

CHUNK = 8 * 1024 * 1024
TIMEOUT = 120


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        while block := f.read(CHUNK):
            digest.update(block)
    return digest.hexdigest()


def fetch(url: str, part: Path, size: int, expected: str, attempts: int = 5) -> None:
    """Resume into part until it has the expected size and SHA-256."""
    for attempt in range(1, attempts + 1):
        try:
            start = part.stat().st_size if part.exists() else 0
            if start > size:
                part.unlink()
                start = 0
            if start == size:
                if sha256_file(part) == expected:
                    return
                part.unlink()
                start = 0
            request = urllib.request.Request(url, headers={"User-Agent": "TraceFS-model-downloader/1.0"})
            if start:
                request.add_header("Range", f"bytes={start}-")
            with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
                if response.status == 206:
                    mode = "ab"
                elif response.status == 200:
                    mode = "wb"
                    start = 0
                else:
                    raise ValueError(f"unexpected HTTP {response.status}")
                done = start
                last = 0.0
                with part.open(mode) as out:
                    while block := response.read(CHUNK):
                        out.write(block)
                        done += len(block)
                        now = time.monotonic()
                        if now - last >= 1.0:
                            print(f"\r    {part.name}: {done/1048576:8.1f}/{size/1048576:.1f} MiB "
                                  f"({done*100/size:5.1f}%)", end="", flush=True)
                            last = now
                print()
            if part.stat().st_size != size:
                raise ValueError(f"got {part.stat().st_size} bytes, expected {size}")
            if sha256_file(part) != expected:
                part.unlink()
                raise ValueError("sha256 mismatch")
            return
        except urllib.error.HTTPError as exc:
            if exc.code == 416 and part.exists() and sha256_file(part) == expected:
                return
            if exc.code in (401, 403, 404):
                raise SystemExit(f"下载失败 HTTP {exc.code}: {url}")
            print(f"\n    尝试 {attempt}/{attempts} 失败: HTTP {exc.code}", file=sys.stderr)
        except (OSError, ValueError, urllib.error.URLError) as exc:
            print(f"\n    尝试 {attempt}/{attempts} 失败: {exc}", file=sys.stderr)
        if attempt < attempts:
            time.sleep(min(30, 2 ** attempt))
    raise SystemExit(f"下载失败: {part.name}")


def verify(out: Path, manifest: dict, verbose: bool = True) -> list[str]:
    bad = []
    total = 0
    for name, meta in manifest["files"].items():
        path = out / name
        if not path.is_file():
            bad.append(f"{name}: missing")
            continue
        total += path.stat().st_size
        if path.stat().st_size != meta["size"]:
            bad.append(f"{name}: size {path.stat().st_size} != {meta['size']}")
        elif sha256_file(path) != meta["sha256"]:
            bad.append(f"{name}: sha256 mismatch")
        elif verbose:
            print(f"OK  {name}  ({meta['size']:,} bytes)")
    if total != manifest["total_bytes"]:
        bad.append(f"total: {total:,} != {manifest['total_bytes']:,}")
    return bad


def safe_extract(archive: Path, dest: Path) -> None:
    dest = dest.resolve()
    with zipfile.ZipFile(archive) as z:
        for info in z.infolist():
            target = (dest / info.filename).resolve()
            if not target.is_relative_to(dest):
                raise SystemExit(f"ZIP 内含越界路径: {info.filename}")
        z.extractall(dest)


def runtime_ready(python_exe: Path) -> bool:
    if not python_exe.is_file():
        return False
    try:
        p = subprocess.run(
            [str(python_exe), "-I", "-B", "-c",
             "import torch, transformers, torchvision, numpy, PIL"],
            capture_output=True, timeout=180)
        return p.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def handle_runtime(runtime: dict, runtime_dir: Path, base_url: str, check_only: bool) -> int:
    archive = runtime["archive"]
    python_exe = runtime_dir / runtime["layout"]["python_exe"]
    if check_only:
        if not python_exe.is_file():
            print(f"runtime missing: {python_exe}", file=sys.stderr)
            return 1
        if not runtime_ready(python_exe):
            print("runtime import check failed", file=sys.stderr)
            return 1
        print(f"OK  runtime python: {python_exe}")
        return 0
    if runtime_ready(python_exe):
        print(f"跳过 runtime（已存在且导入检查通过）: {python_exe}")
        return 0
    runtime_dir.mkdir(parents=True, exist_ok=True)
    base = base_url.rstrip("/") or runtime["release"]["base_url"].rstrip("/")
    part = runtime_dir / (archive["name"] + ".part")
    print(f"下载 runtime: {base}/{archive['name']}")
    fetch(f"{base}/{archive['name']}", part, archive["size"], archive["sha256"])
    print(f"解压 runtime 到 {runtime_dir}")
    safe_extract(part, runtime_dir)
    part.unlink(missing_ok=True)
    if not runtime_ready(python_exe):
        print("解压后的 runtime 导入检查失败", file=sys.stderr)
        return 1
    print(f"OK  runtime python: {python_exe}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=Path(__file__).resolve().with_name("manifest.json"))
    parser.add_argument("--runtime-manifest", type=Path,
                        default=Path(__file__).resolve().with_name("runtime-manifest.json"))
    parser.add_argument("--out", type=Path, default=Path("models/Qwen3-VL-Embedding-2B"))
    parser.add_argument("--runtime-dir", type=Path, default=None)
    parser.add_argument("--runtime-only", action="store_true")
    parser.add_argument("--base-url", default="", help="覆盖 manifest 中的 release.base_url（镜像用）")
    parser.add_argument("--check-only", action="store_true")
    args = parser.parse_args()

    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    out = args.out.expanduser().resolve()

    want_runtime = args.runtime_only or args.runtime_dir is not None
    if want_runtime:
        if not args.runtime_manifest.is_file():
            raise SystemExit(f"缺少 runtime-manifest.json: {args.runtime_manifest}")
        runtime = json.loads(args.runtime_manifest.read_text(encoding="utf-8"))
        runtime_dir = (args.runtime_dir or Path("runtime/visual-py312")).expanduser().resolve()
        rc = handle_runtime(runtime, runtime_dir, args.base_url, args.check_only)
        if rc:
            return rc
        if args.runtime_only:
            return 0

    if args.check_only:
        bad = verify(out, manifest)
        if bad:
            print("校验失败：", file=sys.stderr)
            for item in bad:
                print("  " + item, file=sys.stderr)
            return 1
        print(f"全部 {len(manifest['files'])} 个文件校验通过，共 {manifest['total_bytes']:,} 字节。")
        return 0

    base = args.base_url.rstrip("/") or manifest["release"]["base_url"].rstrip("/")
    out.mkdir(parents=True, exist_ok=True)
    print(f"目标目录: {out}\n下载源: {base}")
    part_meta = {p["name"]: p for p in manifest.get("parts", [])}
    for name, meta in manifest["files"].items():
        dest = out / name
        if dest.is_file() and dest.stat().st_size == meta["size"] and sha256_file(dest) == meta["sha256"]:
            print(f"跳过 {name}（已存在且校验通过）")
            continue
        if "parts" in meta:
            paths = []
            for part_name in meta["parts"]:
                pm = part_meta[part_name]
                part_path = out / part_name
                if not part_path.is_file() or sha256_file(part_path) != pm["sha256"]:
                    download_part = part_path.with_name(part_path.name + ".part")
                    fetch(f"{base}/{part_name}", download_part, pm["size"], pm["sha256"])
                    download_part.replace(part_path)
                paths.append(part_path)
            tmp = out / (name + ".assembling")
            with tmp.open("wb") as w:
                for p in paths:
                    with p.open("rb") as r:
                        while block := r.read(CHUNK):
                            w.write(block)
            if tmp.stat().st_size != meta["size"] or sha256_file(tmp) != meta["sha256"]:
                tmp.unlink(missing_ok=True)
                raise SystemExit(f"{name} 拼接后校验失败")
            tmp.replace(dest)
            for p in paths:
                p.unlink(missing_ok=True)
            print(f"OK  {name}  ({meta['size']:,} bytes, 由 {len(paths)} 个分片拼接)")
        else:
            part = dest.with_name(dest.name + ".part")
            fetch(f"{base}/{name}", part, meta["size"], meta["sha256"])
            part.replace(dest)
            print(f"OK  {name}  ({meta['size']:,} bytes)")
    bad = verify(out, manifest)
    if bad:
        print("校验失败：", file=sys.stderr)
        for item in bad:
            print("  " + item, file=sys.stderr)
        return 1
    print(f"完成：全部文件通过 SHA-256 校验，共 {manifest['total_bytes']:,} 字节。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
