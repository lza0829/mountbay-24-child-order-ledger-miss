
"""硬约束〔24〕· 并发失败闭与删证明重写（bf24 并发/删证明夹具口径）。

- 裁决与账补登并发失败闭：登记证明一抛，整笔回滚到裁决前水位，
  父挂不卸、子挂不悬、拒单账与子序闸账都不留半截；
- 半截账撤回：父先卸同票 savepoint 失败，状态翻转一并撤回；
- 两次卸父并发对撞：禁同绿双卸，父挂必在；
- 删证明后重写（bf24_删证明夹具四步）： observable split——再点被错码拒、
  灯灭、缺口可观测。
"""
from __future__ import annotations

import json
import threading
from pathlib import Path

import pytest

from app.db import 预置目录
from app.modules import 卸载序闸 as 序闸
from app.modules import 子序闸账

父 = "mnt-24-父"
子甲, 子乙 = "mnt-24-子-a-甲", "mnt-24-子-b-乙"


@pytest.fixture()
def 票夹(客户端):
    数据 = json.loads(
        (Path(预置目录) / "bf24-序闸同票夹" / "夹具.json").read_text(encoding="utf-8")
    )
    from app.db import 连接
    with 连接() as c:
        序闸.载入夹具到(c, 数据)
    return 客户端


def test_拒父登记失败_整笔回滚裁决前水位(票夹, monkeypatch):
    from app.modules import 子序闸账 as 账  # 夹具已重建模块，惰性取新对象
    真登记 = 账.登记证明

    def 炸登记(*a, **k):
        raise RuntimeError("proof_register lane boom")

    monkeypatch.setattr(账, "登记证明", 炸登记)
    r = 票夹.post(f"/mnt/{父}/umount", json={"次序": 序闸.子先})
    assert r.status_code == 500  # 失败闭，不放行
    monkeypatch.setattr(账, "登记证明", 真登记)

    挂载 = {m["挂载号"]: m for m in 票夹.get("/挂载账").json()}
    assert 挂载[父]["状态"] == "已挂"
    assert 挂载[子甲]["状态"] == "已挂" and 挂载[子乙]["状态"] == "已挂"
    核 = 票夹.get("/核证/子序闸账").json()
    assert [x for x in 核["证明"] if x["父挂载号"] == 父] == []  # 无半截账
    调度 = 票夹.get("/调度口").json()
    assert all(x["挂载号"] != 父 for x in 调度["拒"])  # 拒单账同样回滚


def test_父先卸同票失败_状态翻转一并撤回(票夹, monkeypatch):
    from app.modules import 子序闸账 as 账
    真登记 = 账.登记证明

    def 炸登记(*a, **k):
        raise RuntimeError("concurrent proof write lost")

    monkeypatch.setattr(账, "登记证明", 炸登记)
    r = 票夹.post(
        f"/mnt/{父}/umount",
        json={"次序": 序闸.父先, "说明": "父先"},
    )
    assert r.status_code == 500
    monkeypatch.setattr(账, "登记证明", 真登记)

    挂载 = {m["挂载号"]: m for m in 票夹.get("/挂载账").json()}
    assert 挂载[父]["状态"] == "已挂"  # 裁决前水位
    assert 挂载[子甲]["状态"] == "已挂" and 挂载[子乙]["状态"] == "已挂"
    assert 票夹.get("/隔离账").json()["悬空"] == []
    核 = 票夹.get("/核证/子序闸账").json()
    assert [x for x in 核["证明"] if x["父挂载号"] == 父] == []


def test_并发两次卸父对撞_禁同绿双卸(票夹):
    结果: list = []

    def 打一枪():
        结果.append(
            票夹.post(f"/mnt/{父}/umount", json={"次序": 序闸.子先}).status_code
        )

    t1 = threading.Thread(target=打一枪)
    t2 = threading.Thread(target=打一枪)
    t1.start(); t2.start(); t1.join(); t2.join()
    assert sorted(结果) == [409, 409]  # 无一放行
    挂载 = {m["挂载号"]: m for m in 票夹.get("/挂载账").json()}
    assert 挂载[父]["状态"] == "已挂"
    assert 挂载[子甲]["状态"] == "已挂" and 挂载[子乙]["状态"] == "已挂"
    调度 = 票夹.get("/调度口").json()
    assert 调度["序闸灯"] is True  # 账齐，不亮缺口
    for 行 in 调度["子序闸账"]["证明"]:
        if 行["父挂载号"] == 父:
            assert 行["子号列表"] == [子甲, 子乙]


def test_删证明后重写_四步可观测分裂(票夹):
    # step1 seed_base_success：首次拒父落账
    r = 票夹.post(f"/mnt/{父}/umount", json={"次序": 序闸.子先})
    assert r.status_code == 409
    from app.db import 连接
    with 连接() as c:
        assert 子序闸账.取账行(c, 父) is not None
    # step2 delete_proof_row
    import sqlite3
    from app import db as dbmod
    with sqlite3.connect(dbmod.库路径) as raw:
        raw.execute("DELETE FROM 子序闸账表 WHERE 父挂载号=?", (父,))
        raw.commit()
    # step3 retry_write_path
    r2 = 票夹.post(f"/mnt/{父}/umount", json={"次序": 序闸.子先})
    assert r2.status_code == 409
    assert r2.json()["错码"] == 子序闸账.错码
    # step4 assert_observable_split
    挂载 = {m["挂载号"]: m for m in 票夹.get("/挂载账").json()}
    assert 挂载[父]["状态"] == "已挂"
    调度 = 票夹.get("/调度口").json()
    assert 调度["序闸灯"] is False and 调度["账灯"] is False
    assert any(g["父挂载号"] == 父 for g in 调度["账缺口"])
