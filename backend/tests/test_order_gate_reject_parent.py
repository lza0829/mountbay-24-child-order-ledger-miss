
"""卸载序闸 · order-child-first：有下层未卸则拒上层。

探针：仅一对上下层，先卸上层。
- 上层失败（409）且拒文案含下层挂载号（字典序）；
- 上层保持「已挂」，不得改卸；下层不进悬空；
- 拒上层与悬空可区分：悬空数 0，隔离账空；
- 调度口回传边、拒、相关号，valid；
- 忙点占用数不参与本裁决。
"""
import json


def _号(响应) -> list[str]:
    return 响应.json()["下层挂载号"]


def test_拒上层_文案含字典序下层号且上层仍挂(夹具):
    r = 夹具.post("/mnt/mnt-06-parent/umount", json={"次序": "order-child-first"})
    assert r.status_code == 409, r.text
    载荷 = r.json()
    assert 载荷["裁决"] == "拒上层"
    assert 载荷["下层挂载号"] == ["mnt-06-child"]
    
    assert "mnt-06-child" in 载荷["detail"]
    assert 载荷["detail"] == 载荷["文案"]
    
    assert 载荷["下层挂载号"] == sorted(载荷["下层挂载号"])
    
    账 = {m["挂载号"]: m for m in 夹具.get("/挂载账").json()}
    assert 账["mnt-06-parent"]["状态"] == "已挂"
    assert 账["mnt-06-child"]["状态"] == "已挂"
    assert 夹具.get("/挂载账", params={"状态": "dangling"}).json() == []
    assert 夹具.get("/隔离账").json()["悬空"] == []


def test_拒上层与悬空可区分(夹具):
    拒 = 夹具.post("/mnt/mnt-06-parent/umount", json={"次序": "order-child-first"})
    assert 拒.status_code == 409
    assert "悬空" not in 拒.json().get("裁决", "")
    调度 = 夹具.get("/调度口").json()
    assert 调度["valid"] is True
    assert 调度["悬空数"] == 0
    assert 调度["悬空号"] == []
    assert 调度["边数"] == 1
    
    assert 调度["拒"] and 调度["拒"][0]["挂载号"] == "mnt-06-parent"
    assert 调度["拒"][0]["下层号"] == ["mnt-06-child"]


def test_拒后先卸下层再卸上层成功(夹具):
    assert 夹具.post("/mnt/mnt-06-child/umount", json={}).json()["状态"] == "已卸"
    r = 夹具.post("/mnt/mnt-06-parent/umount", json={})
    assert r.status_code == 200
    assert r.json()["状态"] == "已卸"


def test_多下层列表为字典序(夹具):
    名空间 = 夹具.get("/挂载账").json()[0]["名空间键"]
    for 尾 in ("zed", "alpha", "mike"):
        夹具.post(
            "/演示/申请挂载",
            json={"名空间键": 名空间, "源路径": "/s", "目标路径": f"/srv/tree/{尾}"},
        )
    r = 夹具.post("/mnt/mnt-06-parent/umount", json={"次序": "order-child-first"})
    assert r.status_code == 409
    下层 = _号(r)
    assert 下层 == sorted(下层)
    assert set(下层) >= {"mnt-06-child"}
    assert len(下层) == 4


def test_边表不按申请时装序(客户端):
    """先申请下层、后申请上层，边仍按目标路径拓扑落。"""
    k = 客户端.post("/演示/入册", json={"别名": "拓扑"}).json()["名空间键"]
    子 = 客户端.post("/演示/申请挂载", json={"名空间键": k, "目标路径": "/topo/leaf"}).json()
    父 = 客户端.post("/演示/申请挂载", json={"名空间键": k, "目标路径": "/topo"}).json()
    边 = 客户端.get("/边表").json()["边"]
    assert [(e["parent_mount_id"], e["child_mount_id"]) for e in 边] == [
        (父["挂载号"], 子["挂载号"])
    ]
    r = 客户端.post(f"/mnt/{父['挂载号']}/umount", json={})
    assert r.status_code == 409
    assert 子["挂载号"] in r.json()["下层挂载号"]


def test_忙点占用数不参与顺序裁决(夹具):
    """给上层自身加忙点，拒因仍是「有下层」，不是忙点继承。"""
    忙 = 夹具.post("/演示/占忙点", json={"挂载号": "mnt-06-parent"}).json()
    
    assert 夹具.post("/mnt/mnt-06-child/umount", json={}).status_code == 200
    
    r = 夹具.post("/mnt/mnt-06-parent/umount", json={"次序": "order-child-first"})
    assert r.status_code == 409
    assert "忙点继承" not in json.dumps(r.json(), ensure_ascii=False)
    夹具.post(f"/busy/{忙['忙点号']}/release")
    assert 夹具.post("/mnt/mnt-06-parent/umount", json={}).status_code == 200


def test_载界验与调度口同票(夹具):
    夹具.post("/mnt/mnt-06-parent/umount", json={"次序": "order-child-first"})
    验 = 夹具.get("/载界验").json()
    调度 = 夹具.get("/调度口").json()
    assert 验["valid"] is True
    assert 验["valid"] == 调度["valid"]
    assert 验["边数"] == 调度["边数"]
    assert 验["悬空数"] == 调度["悬空数"]
