"""
00_download_data.py — 数据集下载（HTTP Range 分片并行，curl 实现）

数据来源：阿里天池《淘宝移动端用户行为数据集》（tianchi_mobile_recommend_train_user，
2014-11-18 ~ 2014-12-18，6 字段小时粒度日志）。
公开镜像：https://www.kaggle.com/datasets/yijiajia/taobao-userbehavior

用法：
    python etl/00_download_data.py --url <zip_url> --out data/xxx.zip --workers 16
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import os
import re
import subprocess
import sys
import time

CHUNK_MIN = 4 * 1024 * 1024
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0 Safari/537.36")


def content_length(url: str) -> int:
    p = subprocess.run(
        ["curl", "-sL", "--max-time", "60", "-r", "0-0", "-D", "-", "-o", os.devnull,
         "-A", UA, "-e", "https://www.kaggle.com/", url],
        capture_output=True, text=True,
    )
    m = re.search(r"content-range:\s*bytes\s+\d+-\d+/(\d+)", p.stdout, re.I)
    if not m:
        raise RuntimeError("服务器未返回 Content-Range，无法分片下载")
    return int(m.group(1))


def download_range(url: str, start: int, end: int, part: str, retries: int = 8) -> None:
    expected = end - start + 1
    for attempt in range(1, retries + 1):
        if os.path.exists(part) and os.path.getsize(part) == expected:
            return
        p = subprocess.run(
            ["curl", "-sL", "--fail", "--max-time", "600",
             "-r", f"{start}-{end}", "-A", UA, "-e", "https://www.kaggle.com/",
             url, "-o", part],
            capture_output=True, text=True,
        )
        if p.returncode == 0 and os.path.exists(part) and os.path.getsize(part) == expected:
            return
        print(f"[retry {attempt}] {os.path.basename(part)} rc={p.returncode}")
        time.sleep(2 * attempt)
    raise RuntimeError(f"分片下载失败: {part}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="https://www.kaggle.com/api/v1/datasets/download/yijiajia/taobao-userbehavior")
    ap.add_argument("--out", default="data/taobao_behavior_sample.zip")
    ap.add_argument("--workers", type=int, default=16)
    ap.add_argument("--size", type=int, default=134707448,
                    help="压缩包字节数（默认 128MB 子集；完整版为 949807480）")
    args = ap.parse_args()

    total = args.size
    if not total:
        total = content_length(args.url)
    print(f"文件总大小: {total/1048576:.1f} MB")
    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)

    chunk = max(CHUNK_MIN, total // (args.workers * 4))
    ranges = [(s, min(s + chunk - 1, total - 1)) for s in range(0, total, chunk)]
    parts = [f"{args.out}.part{i:04d}" for i in range(len(ranges))]
    print(f"分片数: {len(ranges)}，并行度: {args.workers}")

    t0 = time.time()
    with cf.ThreadPoolExecutor(max_workers=args.workers) as ex:
        futs = [ex.submit(download_range, args.url, s, e, p) for (s, e), p in zip(ranges, parts)]
        done = 0
        for f in cf.as_completed(futs):
            f.result()
            done += 1
            if done % 4 == 0 or done == len(futs):
                got = sum(os.path.getsize(p) for p in parts if os.path.exists(p))
                print(f"进度: {done}/{len(futs)} 分片, {got/1048576:.1f}/{total/1048576:.1f} MB")

    tmp = args.out + ".tmp"
    with open(tmp, "wb") as out:
        for p in parts:
            with open(p, "rb") as f:
                while True:
                    buf = f.read(1024 * 1024 * 8)
                    if not buf:
                        break
                    out.write(buf)
    os.replace(tmp, args.out)
    for p in parts:
        os.remove(p)
    print(f"完成: {args.out} ({os.path.getsize(args.out)/1048576:.1f} MB, {time.time()-t0:.0f}s)")


if __name__ == "__main__":
    sys.exit(main())
