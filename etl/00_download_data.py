"""Download the pinned public ZIP; validate CRC and retain source evidence."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import time
from urllib.request import Request, urlopen
import zipfile

DEFAULT_URL = "https://www.kaggle.com/api/v1/datasets/download/yijiajia/taobao-userbehavior?datasetVersionNumber=1"
DEFAULT_OUT = Path(__file__).resolve().parents[1] / "data/taobao_behavior_sample.zip"
HEADERS = {"User-Agent": "kaggle-api-v1.7.4", "Accept": "application/octet-stream"}


def content_length(url: str) -> int:
    req = Request(url, headers={**HEADERS, "Range": "bytes=0-0"})
    with urlopen(req, timeout=60) as response:
        match = re.fullmatch(r"bytes 0-0/(\d+)", response.headers.get("Content-Range", ""))
        if response.status != 206 or not match or len(response.read(2)) != 1:
            raise RuntimeError("数据源没有返回有效的 Range 响应，可能为 HTML 验证页面")
        return int(match[1])


def validate_zip(path: Path) -> None:
    with zipfile.ZipFile(path) as archive:
        if not any(n.lower().endswith(".csv") for n in archive.namelist()):
            raise ValueError("ZIP 内没有 CSV 数据")
        bad = archive.testzip()
        if bad:
            raise ValueError(f"ZIP CRC 校验失败: {bad}")


def file_sha256(path: Path) -> str:
    sha = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(8 * 1024 * 1024), b""):
            sha.update(chunk)
    return sha.hexdigest()


def write_provenance(path: Path, url: str) -> None:
    manifest = {
        "dataset": "tianchi_mobile_recommend_train_user",
        "source_url": url,
        "mirror": "https://www.kaggle.com/datasets/yijiajia/taobao-userbehavior",
        "dataset_version": 1 if url == DEFAULT_URL else None,
        "bytes": path.stat().st_size,
        "sha256": file_sha256(path),
        "zip_crc_verified": True,
        "verified_at": datetime.now(timezone.utc).isoformat(),
    }
    path.with_suffix(".source.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")


def download_range(url: str, start: int, end: int, total: int, part: Path) -> None:
    expected = end - start + 1
    # Do not trust previous parts: a server may have returned an HTML challenge.
    for attempt in range(3):
        try:
            req = Request(url, headers={**HEADERS, "Range": f"bytes={start}-{end}"})
            with urlopen(req, timeout=90) as response:
                if response.status != 206 or response.headers.get("Content-Range") != f"bytes {start}-{end}/{total}":
                    raise RuntimeError("Range 响应与请求不匹配")
                received = 0
                with part.open("wb") as output:
                    while data := response.read(1024 * 1024):
                        received += len(data)
                        if received > expected:
                            raise RuntimeError("服务器返回了过多数据")
                        output.write(data)
                if received != expected:
                    raise RuntimeError(f"分片长度错误: {received} != {expected}")
            return
        except Exception:
            if attempt == 2:
                raise
            time.sleep(attempt + 1)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default=DEFAULT_URL)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--size", type=int, default=0, help="可选的预期字节数，默认探测远端真实长度")
    args = parser.parse_args()
    if args.workers < 1 or args.size < 0:
        parser.error("workers 必须为正数，size 不得为负数")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    if args.out.exists():
        validate_zip(args.out)
        manifest_path = args.out.with_suffix(".source.json")
        if not manifest_path.is_file():
            raise ValueError("缓存 ZIP 缺少来源审计，不能推定它来自当前 URL；请下载到新的输出路径")
        saved = json.loads(manifest_path.read_text(encoding="utf-8"))
        if saved.get("source_url") != args.url:
            raise ValueError("缓存来源 URL 与请求不同；请使用新的输出路径，不能覆盖原来源记录")
        size = args.out.stat().st_size
        if saved.get("bytes") != size or saved.get("sha256") != file_sha256(args.out):
            raise ValueError("缓存 ZIP 与来源审计的长度或 SHA-256 不匹配")
        if args.size and args.size != size:
            raise ValueError("缓存 ZIP 与显式指定的预期长度不匹配")
        print(f"本地数据已通过 ZIP CRC 与 SHA-256 校验: {args.out}", flush=True)
        return
    total = content_length(args.url)
    if args.size and total != args.size:
        raise RuntimeError(f"源文件大小变化: 实际 {total}，预期 {args.size}")
    chunk = max(4 * 1024 * 1024, (total + args.workers * 2 - 1) // (args.workers * 2))
    ranges = [(s, min(s + chunk - 1, total - 1)) for s in range(0, total, chunk)]
    parts = [args.out.with_name(args.out.name + f".part{i:04d}") for i in range(len(ranges))]
    print(f"下载 {total:,} 字节，{len(parts)} 个分片，并发 {args.workers}", flush=True)
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = [pool.submit(download_range, args.url, lo, hi, total, part)
                   for (lo, hi), part in zip(ranges, parts)]
        for i, future in enumerate(futures, 1):
            future.result()
            print(f"分片完成 {i}/{len(parts)}", flush=True)
    temporary = args.out.with_name(args.out.name + ".tmp")
    try:
        with temporary.open("wb") as output:
            for part in parts:
                with part.open("rb") as source:
                    for data in iter(lambda: source.read(8 * 1024 * 1024), b""):
                        output.write(data)
        validate_zip(temporary)
        temporary.replace(args.out)
        write_provenance(args.out, args.url)
    finally:
        temporary.unlink(missing_ok=True)
        for part in parts:
            part.unlink(missing_ok=True)
    print(f"下载完成并通过 ZIP CRC 校验: {args.out}", flush=True)


if __name__ == "__main__":
    main()
