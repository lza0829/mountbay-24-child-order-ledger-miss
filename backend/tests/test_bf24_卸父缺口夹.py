
"""硬约束〔24〕· 卸父缺口臂（fixtures/bf24-卸父缺口夹）。

拍板口径：缺口卸父臂——允许再点，但必须钉序闸缺口并熄灭序闸绿；
无账不得让父挂静默消失，错码「子序闸账缺失」。

覆盖：
- 正例：拒父后再点，核到账整拒，父挂仍在（与同票夹交叉验）；
- 负例：销账后再点——父挂在否与序闸灯分开验：父挂停原处 + 灯灭 + 错码；
- 孤儿+账空必须亮错码；邻父账贴本父，卸载停原处；
- 藏子挂（删边）假装可卸不算：拓扑双路取子仍能核到；
- 无子父挂对照不误伤。
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

from app.db import 预置目录
from app.modules import 卸载序闸 as 序闸
from app.modules import 子序闸账

本父, 本子 = "mnt-gap-父", "mnt-gap-子"
邻父, 邻子 = "mnt-gap-邻父", "mnt-gap-邻子"
独父 = "mnt-gap-独父"


@pytest.fixture()
def 缺口夹(客户端):
    数据 = json.loads(
        (Path(预置目录) / "bf24-卸父缺口夹" / "夹具.json").read_text(encoding="utf-8")
    )
    from app.db import 连接
    with 连接() as c:
        序闸.载入夹具到(c, 数据)
    return 客户端


def _裸连() -> sqlite3.Connection:
    # 惰性导入：环境变量由 conftest 在夹具期设置，模块级常量不可早绑定
    from app import db as dbmod
    c = sqlite3.connect(dbmod.库路径)
    c.row_factory = sqlite3.Row
    return c


def _销账(父号: str) -> None:
    with _裸连() as c:
        c.execute("DELETE FROM 子序闸账表 WHERE 父挂载号=?", (父号,))
        c.commit()


def _删边藏子(父号: str) -> None:
    with _裸连() as c:
        c.execute("DELETE FROM 挂载边 WHERE parent_mount_id=?", (父号,))
        c.commit()


def test_正例_拒父后再点_核账整拒父挂仍在(缺口夹):
    r1 = 缺口夹.post(f"/mnt/{本父}/umount", json={"次序": 序闸.子先})
    assert r1.status_code == 409
    r2 = 缺口夹.post(f"/mnt/{本父}/umount", json={"次序": 序闸.子先})
    assert r2.status_code == 409
    挂载 = {m["挂载号"]: m for m in 缺口夹.get("/挂载账").json()}
    assert 挂载[本父]["状态"] == "已挂"
    assert 挂载[本子]["状态"] == "已挂"


def test_负例_销账后再点_错码拒绝_父挂停原处(缺口夹):
    缺口夹.post(f"/mnt/{本父}/umount", json={"次序": 序闸.子先})
    _销账(本父)
    r = 缺口夹.post(f"/mnt/{本父}/umount", json={"次序": 序闸.子先})
    # 臂二分开验①：请求被错码整拒
    assert r.status_code == 409
    体 = r.json()
    assert 体["错码"] == 子序闸账.错码
    assert 子序闸账.错码 in 体["detail"]
    挂载 = {m["挂载号"]: m for m in 缺口夹.get("/挂载账").json()}
    # 臂二分开验②：父挂仍在、子挂不孤
    assert 挂载[本父]["状态"] == "已挂"
    assert 挂载[本子]["状态"] == "已挂"
    # 销账缺口不补写（禁同票双写）
    from app.db import 连接
    with 连接() as c:
        assert 子序闸账.取账行(c, 本父) is None


def test_负例_序闸灯灭_缺口被钉出(缺口夹):
    缺口夹.post(f"/mnt/{本父}/umount", json={"次序": 序闸.子先})
    _销账(本父)
    缺口夹.post(f"/mnt/{本父}/umount", json={"次序": 序闸.子先})  # 再点被拒
    调度 = 缺口夹.get("/调度口").json()
    assert 调度["valid"] is False
    assert 调度["序闸灯"] is False  # 序闸绿必须熄灭
    assert 调度["账灯"] is False
    父缺口 = [g for g in 调度["账缺口"] if g["父挂载号"] == 本父]
    assert 父缺口 and 父缺口[0]["错码"] == 子序闸账.错码
    核 = 缺口夹.get("/核证/子序闸账").json()
    assert 核["valid"] is False and 核["缺口"]


def test_孤儿账空_亮错码_不静默消失(缺口夹):
    # 直接造悬空孤儿 + 无账：消卸必须亮错码
    缺口夹.post(f"/mnt/{本父}/umount", json={"次序": 序闸.父先, "说明": "先父先造悬空"})
    _销账(本父)
    with _裸连() as c:  # 清掉悬空账内名单痕迹，模拟账空孤儿
        c.execute("DELETE FROM 子序闸账表")
        c.commit()
    r = 缺口夹.post(f"/mnt/{本子}/umount", json={})
    assert r.status_code == 409
    assert r.json()["错码"] == 子序闸账.错码
    挂载 = {m["挂载号"]: m for m in 缺口夹.get("/挂载账").json()}
    assert 挂载[本子]["状态"] == 序闸.悬空态  # 没被静默消掉


def test_邻父账贴本父_卸载停原处(缺口夹):
    # 邻父正常拒父落账；本父销账。邻父的账不能当本父的账
    缺口夹.post(f"/mnt/{邻父}/umount", json={"次序": 序闸.子先})
    缺口夹.post(f"/mnt/{本父}/umount", json={"次序": 序闸.子先})
    _销账(本父)
    r = 缺口夹.post(f"/mnt/{本父}/umount", json={"次序": 序闸.子先})
    assert r.status_code == 409
    assert r.json()["错码"] == 子序闸账.错码
    # 邻父自己账齐，再点仍是普通拒上层（不被缺口误伤）
    r邻 = 缺口夹.post(f"/mnt/{邻父}/umount", json={"次序": 序闸.子先})
    assert r邻.status_code == 409
    assert "错码" not in r邻.json()
    挂载 = {m["挂载号"]: m for m in 缺口夹.get("/挂载账").json()}
    assert 挂载[本父]["状态"] == "已挂" and 挂载[邻父]["状态"] == "已挂"


def test_藏子挂假装可卸_删边仍核到子(缺口夹):
    缺口夹.post(f"/mnt/{本父}/umount", json={"次序": 序闸.子先})
    _销账(本父)
    _删边藏子(本父)
    r = 缺口夹.post(f"/mnt/{本父}/umount", json={"次序": 序闸.子先})
    assert r.status_code == 409
    assert r.json()["错码"] == 子序闸账.错码
    assert 本子 in r.json()["子号列表"]  # 路径拓扑仍推出子，藏不住
    挂载 = {m["挂载号"]: m for m in 缺口夹.get("/挂载账").json()}
    assert 挂载[本父]["状态"] == "已挂"


def test_无子父挂对照_缺口夹不误伤(缺口夹):
    r = 缺口夹.post(f"/mnt/{独父}/umount", json={})
    assert r.status_code == 200
    assert r.json()["状态"] == "已卸"
    调度 = 缺口夹.get("/调度口").json()
    assert all(g["父挂载号"] != 独父 for g in 调度["账缺口"])


def test_账内子号与拓扑不符_拒并钉缺口(缺口夹):
    缺口夹.post(f"/mnt/{本父}/umount", json={"次序": 序闸.子先})
    # 篡改账内名单（邻子顶替本子）
    with _裸连() as c:
        c.execute(
            "UPDATE 子序闸账表 SET 子号列表=? WHERE 父挂载号=?",
            (json.dumps([邻子], ensure_ascii=False), 本父),
        )
        c.commit()
    r = 缺口夹.post(f"/mnt/{本父}/umount", json={"次序": 序闸.子先})
    assert r.status_code == 409
    assert r.json()["错码"] == 子序闸账.错码
    assert r.json()["账内子号"] == [邻子]


def test_批量撞车销账后再点_逗号串拒单仍认得_错码拒(缺口夹):
    # 批量撞车的拒单账挂载号是逗号串；销账后不得误当首次裁决放行
    r = 缺口夹.post(
        "/mnt/umount/batch",
        json={"挂载号列表": [本父, 本子], "次序": 序闸.子先},
    )
    assert r.status_code == 409
    _销账(本父)
    r2 = 缺口夹.post(f"/mnt/{本父}/umount", json={"次序": 序闸.子先})
    assert r2.status_code == 409
    assert r2.json()["错码"] == 子序闸账.错码
    挂载 = {m["挂载号"]: m for m in 缺口夹.get("/挂载账").json()}
    assert 挂载[本父]["状态"] == "已挂"
