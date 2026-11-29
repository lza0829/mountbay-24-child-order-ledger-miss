
"""卸载序闸 · order-parent-first：准许上层先走，下层进悬空隔离。

- 上层落「已卸」，下层状态码 dangling，进悬空隔离账（dangling_since 有值）；
- 载界验打「悬空可解释」；调度口回传边/悬空，valid；
- 悬空计数与调度口列表长度对齐；账页能筛 dangling；
- 悬空态不得当已挂放行新写；
- 撞车：整笔失败，或父先 + 说明给出可解释悬空；禁止无说明悬空。
"""
import json


def test_父先卸_上层已卸下层进悬空(夹具):
    r = 夹具.post("/mnt/mnt-06-parent/umount", json={"次序": "order-parent-first"})
    assert r.status_code == 200, r.text
    体 = r.json()
    assert 体["状态"] == "已卸"
    assert 体["悬空"] == ["mnt-06-child"]
    账 = {m["挂载号"]: m for m in 夹具.get("/挂载账").json()}
    assert 账["mnt-06-parent"]["状态"] == "已卸"
    assert 账["mnt-06-child"]["状态"] == "dangling"
    隔离 = 夹具.get("/隔离账").json()["悬空"]
    assert [x["child_mount_id"] for x in 隔离] == ["mnt-06-child"]
    assert 隔离[0]["state"] == "dangling"
    assert 隔离[0]["dangling_since"]
    assert 隔离[0]["reason"]


def test_账页可筛悬空且计数对齐(夹具):
    夹具.post("/mnt/mnt-06-parent/umount", json={"次序": "order-parent-first"})
    悬空 = 夹具.get("/挂载账", params={"状态": "dangling"}).json()
    assert [m["挂载号"] for m in 悬空] == ["mnt-06-child"]
    调度 = 夹具.get("/调度口").json()
    assert 调度["valid"] is True
    assert 调度["悬空数"] == len(调度["悬空"]) == len(调度["悬空号"]) == len(悬空)
    验 = 夹具.get("/载界验").json()
    assert 验["valid"] is True
    assert 验["悬空数"] == 调度["悬空数"]
    assert 验["悬空可解释"] is True
    assert 验["悬空计数对齐"] is True


def test_悬空态不得当已挂放行新写(夹具):
    夹具.post("/mnt/mnt-06-parent/umount", json={"次序": "order-parent-first"})
    k = "ns-06"
    for 目标 in ("/srv/tree/leaf", "/srv/tree/leaf/deep"):
        r = 夹具.post("/演示/申请挂载", json={"名空间键": k, "源路径": "/s", "目标路径": 目标})
        assert r.status_code == 409, (目标, r.text)
        assert "悬空" in r.text


def test_悬空可消_再卸下层转已卸(夹具):
    夹具.post("/mnt/mnt-06-parent/umount", json={"次序": "order-parent-first"})
    r = 夹具.post("/mnt/mnt-06-child/umount", json={})
    assert r.status_code == 200
    assert r.json()["状态"] == "已卸"
    assert 夹具.get("/隔离账").json()["悬空"] == []
    调度 = 夹具.get("/调度口").json()
    assert 调度["悬空数"] == 0 and 调度["valid"] is True
    
    r = 夹具.post("/演示/申请挂载", json={"名空间键": "ns-06", "目标路径": "/srv/tree/leaf"})
    assert r.status_code == 200


def test_撞车子先_整笔失败(夹具):
    r = 夹具.post(
        "/mnt/umount/batch",
        json={"挂载号列表": ["mnt-06-parent", "mnt-06-child"], "次序": "order-child-first"},
    )
    assert r.status_code == 409
    assert r.json()["裁决"] == "拒整批"
    assert set(r.json()["撞车号"]) == {"mnt-06-parent", "mnt-06-child"}
    账 = {m["挂载号"]: m for m in 夹具.get("/挂载账").json()}
    assert 账["mnt-06-parent"]["状态"] == "已挂"
    assert 账["mnt-06-child"]["状态"] == "已挂"
    assert 夹具.get("/调度口").json()["悬空数"] == 0


def test_撞车父先无说明_禁无说明悬空(夹具):
    r = 夹具.post(
        "/mnt/umount/batch",
        json={"挂载号列表": ["mnt-06-parent", "mnt-06-child"], "次序": "order-parent-first"},
    )
    assert r.status_code == 409
    assert 夹具.get("/调度口").json()["悬空数"] == 0


def test_撞车父先带说明_可解释悬空(夹具):
    r = 夹具.post(
        "/mnt/umount/batch",
        json={
            "挂载号列表": ["mnt-06-parent", "mnt-06-child"],
            "次序": "order-parent-first",
            "说明": "批次先卸上层，下层转入悬空隔离",
        },
    )
    assert r.status_code == 200, r.text
    assert r.json()["悬空"] == ["mnt-06-child"]
    调度 = 夹具.get("/调度口").json()
    assert 调度["valid"] is True
    assert 调度["悬空号"] == ["mnt-06-child"]
    验 = 夹具.get("/载界验").json()
    assert 验["valid"] is True and 验["悬空可解释"] is True
    隔离 = 夹具.get("/隔离账").json()["悬空"]
    assert 隔离 and 隔离[0]["reason"]


def test_边表带dangling_since(夹具):
    夹具.post("/mnt/mnt-06-parent/umount", json={"次序": "order-parent-first"})
    边 = 夹具.get("/边表").json()["边"]
    assert len(边) == 1
    assert 边[0]["dangling_since"]
    悬空 = 夹具.get("/隔离账").json()["悬空"][0]
    assert 边[0]["dangling_since"] == 悬空["dangling_since"]
    assert 夹具.get("/边表").json()["valid"] is True


def test_夹具锁与忙点禁入(客户端):
    
    r = 客户端.post("/演示/载入夹具").json()
    assert r["夹具"] == "06-umount-child-order"
    assert r["夹具锁"] == "order-gate-only"
    assert r["valid"] is True
    
    assert isinstance(客户端.get("/调度口").json()["valid"], bool)


def test_名空间入口与载界验同票(夹具):
    入口 = 夹具.get("/名空间/ns-06/入口").json()
    assert 入口["valid"] is True
    assert 入口["调度口"]["valid"] is True
    夹具.post("/mnt/mnt-06-parent/umount", json={"次序": "order-parent-first"})
    for 端口 in ("/名空间/ns-06/入口", "/载界验", "/调度口"):
        assert 夹具.get(端口).json()["valid"] is True
    assert 夹具.get("/名空间/ns-06/入口").json()["悬空数"] == 1
