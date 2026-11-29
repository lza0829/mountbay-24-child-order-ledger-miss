
"""测试夹具：每个用例独立数据目录，预置目录指向仓库 fixtures/。"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

后端根 = Path(__file__).resolve().parent.parent
if str(后端根) not in sys.path:
    sys.path.insert(0, str(后端根))

仓库根 = 后端根.parent


@pytest.fixture()
def 客户端(tmp_path, monkeypatch):
    monkeypatch.setenv("数据目录", str(tmp_path / "data"))
    monkeypatch.setenv("预置目录", str(仓库根 / "fixtures"))
    
    for 名 in list(sys.modules):
        if 名 == "app" or 名.startswith("app."):
            del sys.modules[名]
    from fastapi.testclient import TestClient
    from app.main import app

    with TestClient(app) as c:
        yield c


@pytest.fixture()
def 夹具(客户端):
    客户端.post("/演示/载入夹具")
    return 客户端
