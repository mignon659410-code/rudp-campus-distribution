"""生成演示用的大文件（内容不可压缩、可校验）。

    python -m scripts.make_demo_file --size 8388608 --name big.bin --dir shared
    python -m scripts.make_demo_file --size 1048576 --dir shared --count 3
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from apps.fileproto import human_bytes, sha256_file  # noqa: E402


def make_file(path: Path, size: int) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as fh:
        remaining = size
        while remaining > 0:
            block = min(remaining, 1 << 20)
            fh.write(os.urandom(block))
            remaining -= block
    return sha256_file(path)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="生成演示文件")
    parser.add_argument("--size", type=int, default=8 << 20, help="每个文件字节数")
    parser.add_argument("--name", default="demo.bin", help="文件名（--count>1 时作为前缀）")
    parser.add_argument("--dir", default="shared", help="输出目录")
    parser.add_argument("--count", type=int, default=1, help="生成几个文件")
    args = parser.parse_args(argv)

    out_dir = Path(args.dir)
    for i in range(args.count):
        if args.count == 1:
            name = args.name
        else:
            stem = Path(args.name).stem
            suffix = Path(args.name).suffix or ".bin"
            name = f"{stem}-{i + 1}{suffix}"
        target = out_dir / name
        digest = make_file(target, args.size)
        print(f"{target}  {human_bytes(args.size)}  sha256={digest}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
