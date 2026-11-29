
"""硬约束〔24〕· 序闸同票臂（fixtures/bf24-序闸同票夹）。

拍板口径：同票序闸臂——再卸父与序闸账同笔。
- 首次拒父（子先）对外落字的同笔，子序闸账即钉账：父挂载号、子号列表
  摘要（子甲先于子乙，与拒父文案同序）、裁决态原文「拒上层」、账时；
- 再点卸父：核到账，整拒（409），父挂仍在、子挂仍已挂、无孤儿；
- 序闸灯仍绿（账齐不缺口）；
- 任一裁决态（拒上层/父先卸/拒整批）都走序闸账，禁旁路；
- 无子父挂对照：直卸不误伤、不冒孤儿。
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.db import 预置目录
from app.modules import 卸载序闸 as 序闸
from app.modules import 子序闸账

父 = "mnt-24-父"
子甲, 子乙 = "mnt-24-子-a-甲", "mnt-24-子-b-乙"
名单 = [子甲, 子乙]


@pytest.fixture()
def 票夹(客户端):
    数据 = json.loads(
        (Path(预置目录) / "bf24-序闸同票夹" / "夹具.json").read_text(encoding="utf-8")
    )
    from app.db import 连接
    with 连接() as c:
        序闸.载入夹具到(c, 数据)
    return 客户端


def _账(客户端, 父号: str = 父) -> dict:
    行 = [r for r in 客户端.get("/核证/子序闸账").json()["证明"] if r["父挂载号"] == 父号]
    assert 行, "子序闸账应有记录"
    return 行[0]


def test_首次拒父_同票钉账_四子项齐全(票夹):
    r = 票夹.post(f"/mnt/{父}/umount", json={"次序": 序闸.子先})
    assert r.status_code == 409
    # 拒父文案子号：子甲先于子乙
    文案 = r.json()["detail"]
    assert 文案.index(子甲) < 文案.index(子乙)
    assert r.json()["下层挂载号"] == 名单

    账 = _账(票夹)
    assert 账["父挂载号"] == 父
    assert 账["子号列表"] == 名单  # 账内名单同序
    assert 账["裁决态"] == 子序闸账.裁决拒上层  # 裁决态原文进账，未旁路改字
    assert 账["账时"]
    assert 账["状态"] == 子序闸账.在册


def test_再点卸父_核到账整拒_父挂仍在_灯仍绿(票夹):
    票夹.post(f"/mnt/{父}/umount", json={"次序": 序闸.子先})
    r2 = 票夹.post(f"/mnt/{父}/umount", json={"次序": 序闸.子先})
    assert r2.status_code == 409
    挂载 = {m["挂载号"]: m for m in 票夹.get("/挂载账").json()}
    # 臂一分开验①：父挂仍在
    assert 挂载[父]["状态"] == "已挂"
    assert 挂载[子甲]["状态"] == "已挂"
    assert 挂载[子乙]["状态"] == "已挂"
    调度 = 票夹.get("/调度口").json()
    # 臂一分开验②：序闸灯仍绿（账齐，无缺口）
    assert 调度["valid"] is True
    assert 调度["序闸灯"] is True
    assert 调度["账灯"] is True
    assert 调度["账缺口"] == []


def test_两次卸父对撞_禁同绿双卸(票夹):
    a = 票夹.post(f"/mnt/{父}/umount", json={"次序": 序闸.子先})
    b = 票夹.post(f"/mnt/{父}/umount", json={"次序": 序闸.子先})
    assert a.status_code == b.status_code == 409
    挂载 = {m["挂载号"]: m for m in 票夹.get("/挂载账").json()}
    assert all(挂载[x]["状态"] == "已挂" for x in (父, 子甲, 子乙))
    核 = 票夹.get("/核证/子序闸账").json()
    assert 核["valid"] is True and 核["序闸灯"] is True


def test_父先卸裁决_同票落账_悬空也走账(票夹):
    r = 票夹.post(f"/mnt/{父}/umount", json={"次序": 序闸.父先, "说明": "父先，子转悬空"})
    assert r.status_code == 200
    账 = _账(票夹)
    assert 账["裁决态"] == 子序闸账.裁决父先卸
    assert 账["子号列表"] == 名单
    # 悬空消卸必须在账内名单核到（悬空也走账，本题指纹）
    for 子 in 名单:
        核 = 票夹.get(f"/核证/子序闸账/核对/{子}")
        assert 核.status_code == 200, 核.text
        assert 核.json()["核对位"] is True
        assert 票夹.post(f"/mnt/{子}/umount", json={}).status_code == 200


def test_撞车拒整批_裁决态原文进账(票夹):
    r = 票夹.post(
        "/mnt/umount/batch",
        json={"挂载号列表": [父, 子甲], "次序": 序闸.子先},
    )
    assert r.status_code == 409
    assert r.json()["裁决"] == "拒整批"
    账 = _账(票夹, 父)
    assert 账["裁决态"] == 子序闸账.裁决拒整批


def test_无子父挂对照_直卸不误伤不冒孤儿(票夹):
    k = 票夹.get("/挂载账").json()[0]["名空间键"]
    独 = 票夹.post(
        "/演示/申请挂载",
        json={"名空间键": k, "源路径": "/s", "目标路径": "/srv/24/solo"},
    ).json()["挂载号"]
    r = 票夹.post(f"/mnt/{独}/umount", json={})
    assert r.status_code == 200
    assert r.json()["状态"] == "已卸"
    assert 票夹.get("/挂载账", params={"状态": "dangling"}).json() == []
    # 无子挂不产生账，也不报缺口
    核 = 票夹.get("/核证/子序闸账").json()
    assert all(g["父挂载号"] != 独 for g in 核["缺口"])


def test_核证口六字段齐全(票夹):
    票夹.post(f"/mnt/{父}/umount", json={"次序": 序闸.子先})
    核 = 票夹.get(f"/核证/子序闸账/核对/{父}").json()
    for 字段 in ("父挂载号", "子号列表", "裁决态", "账有无", "序闸灯", "核对位"):
        assert 字段 in 核, 字段
    assert 核["父挂载号"] == 父
    assert 核["子号列表"] == 名单
    assert 核["账有无"] is True and 核["核对位"] is True
