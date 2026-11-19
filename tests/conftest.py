"""pytest 公共配置与夹具。

测试全部在本机回环上完成：不依赖外网，不占用固定端口（统一 bind 到 :0 再读端口号）。
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from apps.server import SessionServer  # noqa: E402


@pytest.fixture()
def shared_dir(tmp_path: Path) -> Path:
    shared = tmp_path / "shared"
    shared.mkdir()
    return shared


@pytest.fixture()
def server(shared_dir: Path):
    thread = SessionServer(shared_dir)
    thread.start()
    try:
        yield thread
    finally:
        thread.stop()
