#!/usr/bin/env python3
"""Download and verify Qwen3-VL-Embedding-2B for TraceFS from the GitHub release.

Standard library only (Python 3.12+). Reads manifest.json next to this script.

    python download.py --out "C:\\path\\to\\TraceFS\\models\\Qwen3-VL-Embedding-2B"
    python download.py --check-only --out ...
    python download.py --base-url https://github.com/Eric-huang799/TraceFS-models/releases/download/v1.0.0

The 4.25 GB model.safetensors is stored as three release assets because GitHub
limits each release asset to 2 GiB. They are raw slices, concatenated in order.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
import urllib.error
import urllib.request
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


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=Path(__file__).resolve().with_name("manifest.json"))
    parser.add_argument("--out", type=Path, default=Path("models/Qwen3-VL-Embedding-2B"))
    parser.add_argument("--base-url", default="", help="覆盖 manifest 中的 release.base_url（镜像用）")
    parser.add_argument("--check-only", action="store_true")
    args = parser.parse_args()

    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    out = args.out.expanduser().resolve()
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
                    fetch(f"{base}/{part_name}", part_path.with_name(part_path.name + ".part"),
                          pm["size"], pm["sha256"])
                    part_path.with_name(part_path.name + ".part").replace(part_path)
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
