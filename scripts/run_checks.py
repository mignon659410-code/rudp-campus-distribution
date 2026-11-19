"""一键自检：编译检查 → 单元测试 → 仿真冒烟。

用途：交作业前跑一遍，CI 里也跑它。任何一步失败都返回非零退出码。

    python -m scripts.run_checks
    python -m scripts.run_checks --skip-tests     # 只做编译与冒烟
"""

from __future__ import annotations

import argparse
import compileall
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def step(name: str) -> None:
    print(f"\n=== {name} ===", flush=True)


def check_compile() -> bool:
    step("1/3 编译检查")
    ok = True
    for pkg in ("rudp", "apps", "scripts", "tests"):
        target = ROOT / pkg
        if not target.is_dir():
            continue
        result = compileall.compile_dir(str(target), quiet=2, force=False)
        print(f"  {pkg}: {'OK' if result else 'FAILED'}")
        ok = ok and bool(result)
    return ok


def check_tests() -> bool:
    step("2/3 单元测试")
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "-q"],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
    )
    tail = (proc.stdout or proc.stderr).strip().splitlines()[-3:]
    for line in tail:
        print(f"  {line}")
    return proc.returncode == 0


def check_smoke() -> bool:
    step("3/3 仿真冒烟（32 KB @ 5% 丢包）")
    sys.path.insert(0, str(ROOT))
    from rudp import SimulatedLink  # 延迟导入，避免编译阶段就加载全部模块

    payload = bytes(range(256)) * 128  # 32 KB，可复现
    result = SimulatedLink(loss=0.05, delay=0.005, seed=42).transfer(payload)
    ok = bool(result["complete"]) and result["data"] == payload
    print(
        f"  complete={result['complete']} "
        f"duration={result['duration']:.3f}s "
        f"retx={result['retransmit_ratio'] * 100:.1f}% "
        f"data_ok={result['data'] == payload}"
    )
    return ok


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="RUDP 项目自检")
    parser.add_argument("--skip-tests", action="store_true", help="跳过 pytest")
    args = parser.parse_args(argv)

    started = time.monotonic()
    results = [("编译", check_compile())]
    if not args.skip_tests:
        results.append(("测试", check_tests()))
    results.append(("冒烟", check_smoke()))

    print("\n=== 汇总 ===")
    for name, ok in results:
        print(f"  {name}: {'PASS' if ok else 'FAIL'}")
    elapsed = time.monotonic() - started
    print(f"  用时 {elapsed:.1f}s")
    return 0 if all(ok for _, ok in results) else 1


if __name__ == "__main__":
    sys.exit(main())
