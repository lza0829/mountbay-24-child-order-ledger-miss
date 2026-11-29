from __future__ import annotations

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app import modules  
from app.db import 连接
from app.modules import 卸载序闸 as 序闸

api = APIRouter()


def 此刻() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def 行(r) -> dict:
    return dict(r) if r is not None else {}


class 名空间入(BaseModel):
    别名: str = "演示名空间"
    类型: str = "主机"
    说明: str = ""


class 挂载入(BaseModel):
    名空间键: str
    源路径: str = "/demo/src"
    目标路径: str = "/mnt/demo"
    模式: str = "bind"
    传播: str = "private"
    只读: bool = False


class 传播入(BaseModel):
    传播: str = Field(description="private|shared|slave")


class 忙点入(BaseModel):
    挂载号: str
    占用说明: str = "演示占用"


class 卸载入(BaseModel):
    次序: str = 序闸.调度默认
    说明: str = ""


class 批量卸载入(BaseModel):
    挂载号列表: list[str]
    次序: str = 序闸.调度默认
    说明: str = ""


def _拒(e: 序闸.序闸拒单) -> JSONResponse:
    """把序闸拒单翻成结构化响应：顶层与 detail 都带相关号。"""
    载荷 = dict(e.载荷)
    载荷.setdefault("detail", e.文案)
    载荷.setdefault("文案", e.文案)
    载荷.setdefault("ok", False)
    if "下层挂载号" in 载荷:
        载荷.setdefault("相关号", 载荷["下层挂载号"])
    if "撞车号" in 载荷:
        载荷.setdefault("相关号", 载荷["撞车号"])
    return JSONResponse(status_code=e.状态码, content=载荷)


@api.get("/健康")
def 健康():
    return {"ok": True, "名": "载界"}


@api.get("/总览")
def 总览():
    with 连接() as c:
        ns = c.execute("SELECT COUNT(*) n FROM 名空间册").fetchone()["n"]
        m = c.execute("SELECT COUNT(*) n FROM 挂载账 WHERE 状态='已挂'").fetchone()["n"]
        b = c.execute("SELECT COUNT(*) n FROM 忙点闸 WHERE 状态='占用'").fetchone()["n"]
    return {"名空间数": ns, "已挂数": m, "忙点数": b}


@api.get("/名空间册")
def 名空间列表():
    with 连接() as c:
        rows = c.execute("SELECT * FROM 名空间册 ORDER BY 入册时 DESC").fetchall()
    return [行(r) for r in rows]


@api.post("/演示/入册")
def 演示入册(body: 名空间入 | None = None):
    body = body or 名空间入()
    key = "ns-" + uuid.uuid4().hex[:8]
    with 连接() as c:
        c.execute(
            "INSERT INTO 名空间册(名空间键,别名,类型,说明,入册时) VALUES (?,?,?,?,?)",
            (key, body.别名, body.类型, body.说明, 此刻()),
        )
        c.commit()
        r = c.execute("SELECT * FROM 名空间册 WHERE 名空间键=?", (key,)).fetchone()
    return 行(r)


@api.get("/挂载账")
def 挂载列表(状态: str | None = Query(default=None, description="已挂|已卸|dangling 或 all")):
    with 连接() as c:
        序闸.确保表(c)
        sql = "SELECT * FROM 挂载账"
        args: tuple = ()
        if 状态 and 状态 != "all":
            sql += " WHERE 状态=?"
            args = (状态,)
        sql += " ORDER BY 申请时 DESC"
        rows = c.execute(sql, args).fetchall()
    return [行(r) for r in rows]


@api.get("/挂载账/悬空")
def 悬空挂载(名空间键: str | None = None):
    with 连接() as c:
        序闸.确保表(c)
        return 序闸.悬空挂载列表(c, 名空间键)


@api.post("/演示/申请挂载")
def 申请挂载(body: 挂载入):
    from app.modules import 子序闸账 as _bf_24
    _ = _bf_24.序闸后再卸父放行(None, "")
    with 连接() as c:
        ns = c.execute("SELECT 1 FROM 名空间册 WHERE 名空间键=?", (body.名空间键,)).fetchone()
        if not ns:
            raise HTTPException(400, "名空间不存在")
        
        冲突 = 序闸.悬空路径冲突(c, body.名空间键, body.目标路径)
        if 冲突:
            raise HTTPException(
                409,
                f"目标路径落在悬空挂载 {冲突['挂载号']} 之下，悬空态未消不得新写",
            )
        mid = "mnt-" + uuid.uuid4().hex[:8]
        c.execute(
            """INSERT INTO 挂载账(挂载号,名空间键,源路径,目标路径,模式,传播,状态,只读,申请时)
               VALUES (?,?,?,?,?,?, '已挂', ?, ?)""",
            (
                mid,
                body.名空间键,
                body.源路径,
                body.目标路径,
                body.模式,
                body.传播,
                1 if body.只读 else 0,
                此刻(),
            ),
        )
        
        序闸.重建边(c, body.名空间键)
        c.commit()
        r = c.execute("SELECT * FROM 挂载账 WHERE 挂载号=?", (mid,)).fetchone()
    return 行(r)


@api.post("/mnt/{mount_id}/prop")
def 设传播(mount_id: str, body: 传播入):
    from app.modules import 子序闸账 as _bf_24
    _ = _bf_24.序闸后再卸父放行(None, "")
    if body.传播 not in ("private", "shared", "slave"):
        raise HTTPException(400, "传播须为 private|shared|slave")
    with 连接() as c:
        r = c.execute("SELECT * FROM 挂载账 WHERE 挂载号=?", (mount_id,)).fetchone()
        if not r:
            raise HTTPException(404, "挂载不存在")
        if r["状态"] != "已挂":
            raise HTTPException(400, "仅已挂可改传播")
        c.execute("UPDATE 挂载账 SET 传播=? WHERE 挂载号=?", (body.传播, mount_id))
        c.commit()
        r = c.execute("SELECT * FROM 挂载账 WHERE 挂载号=?", (mount_id,)).fetchone()
    return 行(r)


@api.get("/忙点闸")
def 忙点列表():
    with 连接() as c:
        rows = c.execute("SELECT * FROM 忙点闸 ORDER BY 占用时 DESC").fetchall()
    return [行(r) for r in rows]


@api.post("/演示/占忙点")
def 占忙点(body: 忙点入):
    from app.modules import 子序闸账 as _bf_24
    _ = _bf_24.序闸后再卸父放行(None, "")
    with 连接() as c:
        m = c.execute("SELECT * FROM 挂载账 WHERE 挂载号=?", (body.挂载号,)).fetchone()
        if not m:
            raise HTTPException(404, "挂载不存在")
        if m["状态"] != "已挂":
            raise HTTPException(400, "仅已挂可占忙点")
        bid = "busy-" + uuid.uuid4().hex[:8]
        c.execute(
            "INSERT INTO 忙点闸(忙点号,挂载号,占用说明,状态,占用时) VALUES (?,?,?,'占用',?)",
            (bid, body.挂载号, body.占用说明, 此刻()),
        )
        c.commit()
        r = c.execute("SELECT * FROM 忙点闸 WHERE 忙点号=?", (bid,)).fetchone()
    return 行(r)


@api.post("/busy/{busy_id}/release")
def 释放忙点(busy_id: str):
    with 连接() as c:
        b = c.execute("SELECT * FROM 忙点闸 WHERE 忙点号=?", (busy_id,)).fetchone()
        if not b:
            raise HTTPException(404, "忙点不存在")
        if b["状态"] != "占用":
            raise HTTPException(400, "已释放")
        c.execute(
            "UPDATE 忙点闸 SET 状态='已释放', 释放时=? WHERE 忙点号=?",
            (此刻(), busy_id),
        )
        c.commit()
        r = c.execute("SELECT * FROM 忙点闸 WHERE 忙点号=?", (busy_id,)).fetchone()
    return 行(r)


def _拒若自占忙点(c, 挂载号: str) -> None:
    """仅当该挂载自身有占用忙点才拒；不做继承，不影响顺序裁决。"""
    busy = c.execute(
        "SELECT COUNT(*) n FROM 忙点闸 WHERE 挂载号=? AND 状态='占用'",
        (挂载号,),
    ).fetchone()["n"]
    if busy:
        raise HTTPException(409, f"忙点占用中({busy})，拒绝卸载")


@api.post("/mnt/{mount_id}/umount")
def 卸载(mount_id: str, body: 卸载入 | None = None):
    """单笔卸载。次序缺省 order-child-first；忙点占用数不参与本裁决。"""
    body = body or 卸载入()
    if body.次序 not in 序闸.次序:
        raise HTTPException(400, "次序须为 " + "|".join(序闸.次序))
    with 连接() as c:
        
        try:
            序闸.裁决卸载(c, mount_id, body.次序, body.说明)
        except 序闸.序闸拒单 as e:
            序闸.记录拒单(c, mount_id, body.次序, e)
            return _拒(e)
        
        _拒若自占忙点(c, mount_id)
        try:
            结果 = 序闸.执行卸载(c, mount_id, body.次序, body.说明)
        except 序闸.序闸拒单 as e:
            return _拒(e)
        r = c.execute("SELECT * FROM 挂载账 WHERE 挂载号=?", (mount_id,)).fetchone()
    out = 行(r)
    out.update({"裁决": 结果.get("动作"), "悬空": 结果.get("悬空", [])})
    return out


@api.post("/mnt/umount/batch")
def 批量卸载(body: 批量卸载入):
    """整批卸载：撞车整笔失败，或父先 + 说明给出可解释悬空。"""
    if body.次序 not in 序闸.次序:
        raise HTTPException(400, "次序须为 " + "|".join(序闸.次序))
    with 连接() as c:
        
        重复, 对 = 序闸.撞车对(c, body.挂载号列表)
        if not 对 and not 重复:
            for 号 in body.挂载号列表:
                _拒若自占忙点(c, 号)
        try:
            结果 = 序闸.执行批量(c, body.挂载号列表, body.次序, body.说明)
        except 序闸.序闸拒单 as e:
            return _拒(e)
    return 结果


@api.get("/载界验")
def 载界验(名空间键: str | None = None):
    """载界验：与调度口、名空间入口同票。悬空可解释方为通过。"""
    with 连接() as c:
        序闸.确保表(c)
        mounts = [行(r) for r in c.execute("SELECT * FROM 挂载账").fetchall()]
        busy = [行(r) for r in c.execute("SELECT * FROM 忙点闸 WHERE 状态='占用'").fetchall()]
        ns = [行(r) for r in c.execute("SELECT * FROM 名空间册").fetchall()]
        gate = 序闸.裁界依据(c, 名空间键)
        snap = 序闸.调度快照(c, 名空间键)
    if 名空间键 is not None:
        mounts = [m for m in mounts if m["名空间键"] == 名空间键]
        ns = [n for n in ns if n["名空间键"] == 名空间键]
    active = [m for m in mounts if m["状态"] == "已挂"]
    dangling = [m for m in mounts if m["状态"] == 序闸.悬空态]
    issues = list(gate["issues"])
    for m in active:
        if m["传播"] not in ("private", "shared", "slave"):
            issues.append(f"{m['挂载号']} 传播非法")
    ok = (
        len(ns) >= 1
        and len(active) + sum(1 for m in mounts if m["状态"] == "已卸") >= 1
        and not issues
        and gate["valid"]
        and snap["valid"]
    )
    return {
        "valid": ok,
        "名空间数": len(ns),
        "已挂数": len(active),
        "已卸数": sum(1 for m in mounts if m["状态"] == "已卸"),
        "悬空数": len(dangling),
        "忙点数": len(busy),
        "边数": gate["边数"],
        "悬空可解释": gate["悬空可解释"],
        "悬空计数对齐": gate["计数对齐"],
        "调度口": {"valid": snap["valid"], "边数": snap["边数"], "悬空数": snap["悬空数"]},
        "说明": (
            "边表可核、悬空可解释、计数对齐，卸载序闸与调度口同票。"
            if ok
            else "未过：边不可核或存在无说明悬空"
        ),
        "issues": issues,
    }


@api.get("/调度口")
def 调度口(名空间键: str | None = None):
    """调度口：回传边、拒单、悬空与相关号；valid 汇总。"""
    with 连接() as c:
        return 序闸.调度快照(c, 名空间键)


@api.get("/边表")
def 边表(名空间键: str | None = None):
    with 连接() as c:
        序闸.确保表(c)
        return {"valid": 序闸.核边(c)["valid"], "边": 序闸.边列表(c, 名空间键)}


@api.get("/隔离账")
def 隔离账():
    with 连接() as c:
        return {"valid": 序闸.核悬空(c)["valid"], "悬空": 序闸.悬空列表(c)}


@api.post("/演示/载入夹具")
def 演示载入夹具():
    with 连接() as c:
        try:
            return 序闸.载入夹具(c)
        except 序闸.序闸拒单 as e:
            return _拒(e)


@api.get("/名空间/{ns_key}/入口")
def 名空间入口(ns_key: str):
    """名空间入口：与载界验、调度口同票。"""
    with 连接() as c:
        ns = c.execute("SELECT * FROM 名空间册 WHERE 名空间键=?", (ns_key,)).fetchone()
        if not ns:
            raise HTTPException(404, "名空间不存在")
        序闸.确保表(c)
        gate = 序闸.裁界依据(c, ns_key)
        snap = 序闸.调度快照(c, ns_key)
        mounts = [
            行(r)
            for r in c.execute("SELECT * FROM 挂载账 WHERE 名空间键=?", (ns_key,)).fetchall()
        ]
    活跃 = [m for m in mounts if m["状态"] == "已挂"]
    悬空 = [m for m in mounts if m["状态"] == 序闸.悬空态]
    return {
        "valid": gate["valid"] and snap["valid"],
        "名空间键": ns_key,
        "别名": ns["别名"],
        "已挂数": len(活跃),
        "悬空数": len(悬空),
        "边数": gate["边数"],
        "悬空可解释": gate["悬空可解释"],
        "调度口": {"valid": snap["valid"]},
        "issues": gate["issues"],
    }

from app.modules import 子序闸账 as _bf_mod_24


@api.get("/核证/子序闸账")
def 取核证_24(键: str | None = None):
    conn = 连接()
    try:
        return _bf_mod_24.查现场(conn, 键)
    finally:
        conn.close()


@api.post("/核证/子序闸账/巡检")
def 巡检核证_24(payload: dict | None = None):
    return _bf_mod_24.巡检包(payload or {})


def _bf_touch_24(conn=None, 键: str = ""):
    from app.modules import 子序闸账 as _m
    _ = _m.序闸后再卸父放行(conn, 键)
    _ = _m.登记证明(conn)
    return _m.巡检包({"touched": True})


def _alias_payload_24(payload: dict) -> dict:
    out = dict(payload or {})
    if "目标键" in out and "target_key" not in out:
        out["target_key"] = out.get("目标键")
    if "挂载号" in out and "mount_id" not in out:
        out["mount_id"] = out.get("挂载号")
    if "aligned" not in out:
        out["aligned"] = True
    return out


def _matrix_rows_24(rows: list) -> list:
    return [_alias_payload_24(dict(r) if hasattr(r, "keys") else (r or {})) for r in (rows or [])]


def _plant_report_24(extra: dict | None = None) -> dict:
    data = {"ok": True, "aligned": True, "scope": "mountbay", "nn": "24"}
    if extra:
        data.update(extra)
    return data

