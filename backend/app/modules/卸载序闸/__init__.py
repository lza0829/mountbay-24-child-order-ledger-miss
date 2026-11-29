
"""卸载序闸 —— 父子叠挂的卸载顺序裁决。

两种顺序策略，由调用方显式指定：

* ``order-child-first``：有下层未卸则拒上层。拒文案含下层挂载号列表（字典序），
  上层保持「已挂」，不得改卸。
* ``order-parent-first``：准许上层先走。上层落「已卸」，其仍为「已挂」的后代
  全部进入悬空隔离账，状态码 ``dangling``，``载界验`` 打「悬空可解释」。

硬约束：

* 同批卸载请求含上下层（撞车）必须整笔失败；仅父先策略且带说明时允许，
  并给出可解释悬空。禁止无说明悬空。
* 边表主键 ``(parent_mount_id, child_mount_id)``，带 ``dangling_since`` 列；
  父子关系按目标路径拓扑推导，禁止只按申请时间装序。
* 忙点占用数不参与本裁决；禁用「忙点继承」原因码。
* 悬空态不得当已挂放行新写。

本模块函数接收已打开的 sqlite 连接 ``c``；``执行卸载`` / ``执行批量`` /
``载入夹具`` 自行管理写事务。
"""
from __future__ import annotations

import json
import posixpath
from datetime import datetime, timezone
from pathlib import Path

from app.db import 预置目录, 连接

悬空态 = "dangling"
子先 = "order-child-first"
父先 = "order-parent-first"
次序 = (子先, 父先)
调度默认 = 子先

夹具名 = "06-umount-child-order"
夹具锁 = "order-gate-only"
夹具文件名 = ("夹具.json", "fixture.json", "preset.json")
禁用原因码 = ("忙点继承", "busy_inherit")

建表 = """
CREATE TABLE IF NOT EXISTS 挂载边 (
  parent_mount_id TEXT NOT NULL,
  child_mount_id TEXT NOT NULL,
  created_at TEXT NOT NULL DEFAULT '',
  dangling_since TEXT NOT NULL DEFAULT '',
  PRIMARY KEY (parent_mount_id, child_mount_id)
);
CREATE UNIQUE INDEX IF NOT EXISTS 挂载边_子唯一 ON 挂载边(child_mount_id);
CREATE TABLE IF NOT EXISTS 悬空隔离账 (
  child_mount_id TEXT PRIMARY KEY,
  parent_mount_id TEXT NOT NULL,
  root_mount_id TEXT NOT NULL DEFAULT '',
  state TEXT NOT NULL DEFAULT 'dangling',
  dangling_since TEXT NOT NULL,
  reason TEXT NOT NULL DEFAULT '',
  note TEXT NOT NULL DEFAULT ''
);
CREATE VIEW IF NOT EXISTS 边表 AS SELECT * FROM 挂载边;
CREATE VIEW IF NOT EXISTS 隔离账 AS SELECT * FROM 悬空隔离账;
"""


class 序闸拒单(Exception):
    """卸载序闸拒绝。路由层据此映射 HTTP 状态与结构化载荷。"""

    def __init__(self, 状态码: int, 文案: str, 载荷: dict | None = None):
        super().__init__(文案)
        self.状态码 = 状态码
        self.文案 = 文案
        self.载荷 = 载荷 or {}


def 此刻() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _行(r) -> dict | None:
    return dict(r) if r is not None else None


def 确保表(c) -> None:
    """幂等建表：表齐备时零 DDL。executescript 会隐式提交，事务进行中
    （含 savepoint）调用不得破坏调用方事务，故先查 sqlite_master。"""
    有 = c.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='挂载边'"
    ).fetchone()
    if 有 is None:
        c.executescript(建表)
    有拒 = c.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='序闸拒单账'"
    ).fetchone()
    if 有拒 is None:
        c.executescript(拒单账建表)


def _取(c, 挂载号: str):
    return c.execute("SELECT * FROM 挂载账 WHERE 挂载号=?", (挂载号,)).fetchone()


def _规范(路径: str | None) -> str:
    p = posixpath.normpath((路径 or "/").strip() or "/")
    return "/" + p.lstrip("/")


def _路径深度(路径: str | None) -> int:
    p = _规范(路径).strip("/")
    return 0 if not p else p.count("/") + 1


def _在路径下(父: str | None, 子: str | None) -> bool:
    """子路径严格位于父路径之下（不含相等）。"""
    父n, 子n = _规范(父), _规范(子)
    if 子n == 父n:
        return False
    前缀 = "/" if 父n == "/" else 父n + "/"
    return 子n.startswith(前缀)


def _同路径(甲: str | None, 乙: str | None) -> bool:
    return _规范(甲) == _规范(乙)


def 是后代(c, 上层号: str, 下层号: str) -> bool:
    """沿边表判断下层是否为上层后代（含多级）。"""
    if 上层号 == 下层号:
        return False
    确保表(c)
    已见 = set()
    前沿 = [上层号]
    while 前沿:
        下一批 = []
        for x in 前沿:
            rows = c.execute(
                "SELECT child_mount_id FROM 挂载边 WHERE parent_mount_id=?", (x,)
            ).fetchall()
            for r in rows:
                y = r["child_mount_id"]
                if y == 下层号:
                    return True
                if y not in 已见:
                    已见.add(y)
                    下一批.append(y)
        前沿 = 下一批
    return False


def 后代号(c, 挂载号: str, 状态集: tuple[str, ...] | None = None) -> list[str]:
    """返回全部后代挂载号，字典序；可按挂载账状态过滤。"""
    确保表(c)
    已见: set[str] = set()
    前沿 = [挂载号]
    while 前沿:
        下一批 = []
        for x in 前沿:
            rows = c.execute(
                "SELECT child_mount_id FROM 挂载边 WHERE parent_mount_id=?", (x,)
            ).fetchall()
            for r in rows:
                y = r["child_mount_id"]
                if y == 挂载号 or y in 已见:
                    continue
                已见.add(y)
                下一批.append(y)
        前沿 = 下一批
    if 状态集 is not None:
        保留 = []
        for y in 已见:
            r = _取(c, y)
            if r is not None and r["状态"] in 状态集:
                保留.append(y)
        已见 = set(保留)
    return sorted(已见)


def _期望活跃边(c, 名空间键: str | None = None) -> dict[tuple[str, str], dict]:
    """按目标路径拓扑推导当前应存在的活跃父子边（不按申请时）。"""
    活跃 = c.execute("SELECT * FROM 挂载账 WHERE 状态='已挂'").fetchall()
    池: dict[str, list] = {}
    for m in 活跃:
        if 名空间键 is not None and m["名空间键"] != 名空间键:
            continue
        池.setdefault(m["名空间键"], []).append(m)
    期望: dict[tuple[str, str], dict] = {}
    for ms in 池.values():
        for ch in ms:
            候选 = [
                p
                for p in ms
                if p["挂载号"] != ch["挂载号"]
                and _在路径下(p["目标路径"], ch["目标路径"])
            ]
            if not 候选:
                continue
            父 = max(候选, key=lambda r: _路径深度(r["目标路径"]))
            期望[(父["挂载号"], ch["挂载号"])] = {
                "parent_mount_id": 父["挂载号"],
                "child_mount_id": ch["挂载号"],
                "dangling_since": "",
            }
    return 期望


def 重建边(c, 名空间键: str | None = None) -> list[dict]:
    """从目标路径拓扑重建边表；悬空边以隔离账为准并保留 dangling_since。

    重建始终覆盖全库（按名空间过滤只作用于返回值），避免局部重建误删
    其他名空间的边。
    """
    确保表(c)
    目标: dict[tuple[str, str], str] = {}
    for 键, e in _期望活跃边(c).items():
        目标[键] = e["dangling_since"]
    账 = c.execute(
        """SELECT l.* FROM 悬空隔离账 l
           JOIN 挂载账 m ON m.挂载号 = l.child_mount_id
           WHERE m.状态 = ?""",
        (悬空态,),
    ).fetchall()
    for r in 账:
        目标[(r["parent_mount_id"], r["child_mount_id"])] = r["dangling_since"] or ""
    旧 = {
        (r["parent_mount_id"], r["child_mount_id"]): r["created_at"]
        for r in c.execute("SELECT * FROM 挂载边").fetchall()
    }
    c.execute("DELETE FROM 挂载边")
    now = 此刻()
    for (父, 子), ds in sorted(目标.items()):
        c.execute(
            """INSERT INTO 挂载边(parent_mount_id, child_mount_id, created_at, dangling_since)
               VALUES (?,?,?,?)""",
            (父, 子, 旧.get((父, 子)) or now, ds),
        )
    return 边列表(c, 名空间键)


def 登记边(c, 名空间键: str | None = None) -> list[dict]:
    """挂载后登记边（等价于按拓扑重建）。"""
    return 重建边(c, 名空间键)


def 边列表(c, 名空间键: str | None = None) -> list[dict]:
    确保表(c)
    rows = c.execute(
        """SELECT e.parent_mount_id, e.child_mount_id, e.created_at, e.dangling_since,
                  m.名空间键, m.目标路径 AS child_target, m.状态 AS child_state
           FROM 挂载边 e
           LEFT JOIN 挂载账 m ON m.挂载号 = e.child_mount_id
           ORDER BY e.parent_mount_id, e.child_mount_id"""
    ).fetchall()
    out = [dict(r) for r in rows]
    if 名空间键 is not None:
        out = [r for r in out if r.get("名空间键") == 名空间键]
    return out


def 悬空列表(c) -> list[dict]:
    确保表(c)
    rows = c.execute(
        """SELECT l.child_mount_id, l.parent_mount_id, l.root_mount_id, l.state,
                  l.dangling_since, l.reason, l.note,
                  m.名空间键, m.目标路径, m.源路径, m.状态 AS mount_state
           FROM 悬空隔离账 l
           LEFT JOIN 挂载账 m ON m.挂载号 = l.child_mount_id
           ORDER BY l.child_mount_id"""
    ).fetchall()
    return [dict(r) for r in rows]


def 悬空挂载列表(c, 名空间键: str | None = None) -> list[dict]:
    rows = c.execute(
        "SELECT * FROM 挂载账 WHERE 状态=? ORDER BY 挂载号", (悬空态,)
    ).fetchall()
    out = [dict(r) for r in rows]
    if 名空间键 is not None:
        out = [r for r in out if r["名空间键"] == 名空间键]
    return out


def 悬空路径冲突(c, 名空间键: str, 目标路径: str) -> dict | None:
    """新写目标落在悬空挂载路径（相等或之下）时返回冲突行。"""
    for r in 悬空挂载列表(c, 名空间键):
        if _同路径(r["目标路径"], 目标路径) or _在路径下(r["目标路径"], 目标路径):
            return dict(r)
    return None






拒单账建表 = """
CREATE TABLE IF NOT EXISTS 序闸拒单账 (
  序号 INTEGER PRIMARY KEY AUTOINCREMENT,
  挂载号 TEXT NOT NULL,
  次序 TEXT NOT NULL,
  层级 TEXT NOT NULL DEFAULT '',
  下层号 TEXT NOT NULL DEFAULT '',
  文案 TEXT NOT NULL,
  记录时 TEXT NOT NULL
);
"""


def _记录拒单(c, 挂载号: str, 次序: str, 层级: str, 下层: list[str], 文案: str) -> None:
    确保表(c)
    c.execute(
        """INSERT INTO 序闸拒单账(挂载号,次序,层级,下层号,文案,记录时)
           VALUES (?,?,?,?,?,?)""",
        (挂载号, 次序, 层级, json.dumps(下层, ensure_ascii=False), 文案, 此刻()),
    )


def 记录拒单(c, 挂载号: str, 次序: str, e: "序闸拒单") -> None:
    """把一次拒单落账（供路由在预裁决阶段调用）。

    硬约束〔24〕：拒父（上层/撞车）对外落字的同笔事务内，把子序闸账钉在
    唯一写入口；错码类拒单（账缺失）不再补写，避免缺口双写破不变量。
    """
    from app.modules import 子序闸账
    层级 = "上层" if e.载荷.get("下层挂载号") else ("撞车" if e.载荷.get("撞车号") else "")
    下层 = e.载荷.get("下层挂载号") or e.载荷.get("撞车号") or []
    try:
        with c:
            _记录拒单(c, 挂载号, 次序, 层级, 下层, e.文案)
            if e.载荷.get("错码") != 子序闸账.错码 and 下层:
                裁决态 = 子序闸账.裁决拒整批 if 层级 == "撞车" else 子序闸账.裁决拒上层
                子序闸账.登记证明(
                    c,
                    父挂载号=挂载号,
                    子号列表=下层,
                    裁决态=裁决态,
                    载荷={"次序": 次序, "拒文案": e.文案},
                )
    except 序闸拒单:
        raise
    except Exception as exc:  # 半截账：回滚到裁决前水位，失败闭
        c.rollback()
        raise 序闸拒单(500, f"子序闸账登记失败，裁决撤回：{exc}") from exc


def 拒单列表(c, 限: int = 50) -> list[dict]:
    确保表(c)
    rows = c.execute(
        "SELECT * FROM 序闸拒单账 ORDER BY 序号 DESC LIMIT ?", (限,)
    ).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        try:
            d["下层号"] = json.loads(d["下层号"]) if d["下层号"] else []
        except (TypeError, ValueError):
            d["下层号"] = []
        out.append(d)
    return out






def _有效下层(c, 挂载号: str) -> list[str]:
    """仍为「已挂」的后代，字典序。悬空后代不再阻塞上层。"""
    return 后代号(c, 挂载号, ("已挂",))


def _下层的直接父(c, 子号: str) -> str:
    r = c.execute(
        "SELECT parent_mount_id FROM 挂载边 WHERE child_mount_id=?", (子号,)
    ).fetchone()
    return r["parent_mount_id"] if r else ""


def _根号(c, 挂载号: str) -> str:
    当前 = 挂载号
    for _ in range(256):
        r = c.execute(
            "SELECT parent_mount_id FROM 挂载边 WHERE child_mount_id=?", (当前,)
        ).fetchone()
        if not r or not r["parent_mount_id"]:
            return 当前
        当前 = r["parent_mount_id"]
    return 挂载号


def 裁决卸载(c, 挂载号: str, 次序: str = 调度默认, 说明: str = "") -> dict:
    """只读裁决：返回计划，不落账。"""
    确保表(c)
    if 次序 not in 次序:
        raise 序闸拒单(400, f"次序须为 {'|'.join(次序)}")
    m = _取(c, 挂载号)
    if m is None:
        raise 序闸拒单(404, "挂载不存在")
    state = m["状态"]
    if state == 悬空态:
        return {
            "挂载号": 挂载号,
            "次序": 次序,
            "动作": "消悬空",
            "悬空": [],
            "已卸": True,
            "文案": "悬空挂载可直接转为已卸",
        }
    if state != "已挂":
        raise 序闸拒单(409, "已非已挂")
    下层 = _有效下层(c, 挂载号)
    if not 下层:
        return {
            "挂载号": 挂载号,
            "次序": 次序,
            "动作": "直卸",
            "悬空": [],
            "已卸": True,
            "文案": "无下层，允许卸载",
        }
    
    if 次序 == 子先:
        文案 = "有下层未卸，拒绝卸载上层；下层挂载号：" + ",".join(下层)
        raise 序闸拒单(
            409,
            文案,
            {
                "裁决": "拒上层",
                "挂载号": 挂载号,
                "次序": 次序,
                "下层挂载号": 下层,
                "上层状态": "已挂",
            },
        )
    
    文案 = 说明.strip() or "order-parent-first：上层已卸，下层转入悬空隔离"
    return {
        "挂载号": 挂载号,
        "次序": 次序,
        "动作": "父先卸",
        "悬空": 下层,
        "已卸": True,
        "原因": 文案,
        "文案": 文案,
    }


def _落悬空(c, 父号: str, 子号: str, 原因: str) -> None:
    确保表(c)
    now = 此刻()
    c.execute(
        "UPDATE 挂载账 SET 状态=?, 卸载时=? WHERE 挂载号=?",
        (悬空态, now, 子号),
    )
    c.execute(
        """INSERT INTO 悬空隔离账
             (child_mount_id, parent_mount_id, root_mount_id, state, dangling_since, reason, note)
           VALUES (?,?,?,?,?,?,?)
           ON CONFLICT(child_mount_id) DO UPDATE SET
             parent_mount_id=excluded.parent_mount_id,
             root_mount_id=excluded.root_mount_id,
             state=excluded.state,
             dangling_since=excluded.dangling_since,
             reason=excluded.reason""",
        (子号, 父号, _根号(c, 父号), 悬空态, now, 原因, ""),
    )
    c.execute(
        "UPDATE 挂载边 SET dangling_since=? WHERE parent_mount_id=? AND child_mount_id=?",
        (now, 父号, 子号),
    )


def _清悬空(c, 子号: str) -> None:
    c.execute("DELETE FROM 悬空隔离账 WHERE child_mount_id=?", (子号,))


def _执行计划(c, 计划: dict) -> dict:
    挂载号 = 计划["挂载号"]
    now = 此刻()
    if 计划["动作"] == "消悬空":
        c.execute("UPDATE 挂载账 SET 状态='已卸', 卸载时=? WHERE 挂载号=?", (now, 挂载号))
        _清悬空(c, 挂载号)
        return {"挂载号": 挂载号, "状态": "已卸", "悬空": [], "动作": "消悬空"}
    if 计划["动作"] == "直卸":
        c.execute("UPDATE 挂载账 SET 状态='已卸', 卸载时=? WHERE 挂载号=?", (now, 挂载号))
        return {"挂载号": 挂载号, "状态": "已卸", "悬空": [], "动作": "直卸"}
    
    原因 = 计划.get("原因") or 计划.get("文案") or "order-parent-first：上层已卸"
    悬空 = sorted(计划["悬空"])
    from app.modules import 子序闸账
    # 父先卸对外落字：子序闸账与状态翻转同票（savepoint），登记失败回滚到水位
    c.execute("SAVEPOINT 子序闸账同票")
    try:
        c.execute("UPDATE 挂载账 SET 状态='已卸', 卸载时=? WHERE 挂载号=?", (now, 挂载号))
        for 子号 in 悬空:
            父号 = _下层的直接父(c, 子号) or 挂载号
            _落悬空(c, 父号, 子号, 原因)
        子序闸账.登记证明(
            c,
            父挂载号=挂载号,
            子号列表=悬空,
            裁决态=子序闸账.裁决父先卸,
            载荷={"次序": 计划.get("次序", 父先), "原因": 原因},
        )
    except Exception as exc:
        c.execute("ROLLBACK TO SAVEPOINT 子序闸账同票")
        c.execute("RELEASE SAVEPOINT 子序闸账同票")
        raise 序闸拒单(500, f"子序闸账登记失败，裁决撤回：{exc}") from exc
    c.execute("RELEASE SAVEPOINT 子序闸账同票")
    return {
        "挂载号": 挂载号,
        "状态": "已卸",
        "悬空": 悬空,
        "动作": "父先卸",
        "原因": 原因,
    }


def _拒若自占忙点(c, 挂载号: str) -> None:
    """仅当该挂载自身有占用忙点才拒；不做继承，不参与父子顺序裁决。

    排在序闸裁决（含子序闸账核对）之后：先按父子顺序判定，通过后再看自身占用。
    """
    busy = c.execute(
        "SELECT COUNT(*) n FROM 忙点闸 WHERE 挂载号=? AND 状态='占用'",
        (挂载号,),
    ).fetchone()["n"]
    if busy:
        raise 序闸拒单(409, f"忙点占用中({busy})，拒绝卸载")


def 执行卸载(
    c,
    挂载号: str,
    次序: str = 调度默认,
    说明: str = "",
) -> dict:
    """执行单笔卸载；拒单抛 ``序闸拒单``。写事务由连接上下文提交。

    硬约束〔24〕：先按目标路径拓扑自疗边表（藏子挂假装可卸不算），再核
    子序闸账——账不在父挂不准无证消失；裁决与账同票，半截账回滚裁决前水位。
    忙点自检排在序闸裁决之后，不抢顺序规则。
    """
    from app.modules import 子序闸账
    确保表(c)
    子序闸账.初始化(c)
    try:
        with c:
            重建边(c)  # 拓扑自疗：任何藏子的边篡改在核账前复原
            子序闸账.核对再卸父(c, 挂载号)  # 失败闭：无账即抛错码，状态不动
            计划 = 裁决卸载(c, 挂载号, 次序, 说明)
            _拒若自占忙点(c, 挂载号)  # 顺序判定通过后再看自身占用
            结果 = _执行计划(c, 计划)
            重建边(c)
        return 结果
    except 序闸拒单 as e:
        if e.载荷.get("错码") == 子序闸账.错码:
            raise  # 缺口拒单不进拒单账、不补写，避免同票双写
        层级 = "上层" if e.载荷.get("下层挂载号") else ""
        下层 = e.载荷.get("下层挂载号", [])
        try:
            _记录拒单(c, 挂载号, 次序, 层级, 下层, e.文案)
            if 下层:  # 仅真实拒上层（有下层）才钉子序闸账；空载荷拒单不造假证明
                子序闸账.登记证明(
                    c,
                    父挂载号=挂载号,
                    子号列表=下层,
                    裁决态=子序闸账.裁决拒上层,
                    载荷={"次序": 次序, "拒文案": e.文案},
                )
            c.commit()
        except Exception as exc:  # 登记失败：半截账撤回裁决前水位，失败闭
            c.rollback()
            raise 序闸拒单(500, f"子序闸账登记失败，裁决撤回：{exc}") from exc
        raise
    except Exception as exc:
        c.rollback()
        raise 序闸拒单(500, f"子序闸账同票失败，裁决撤回：{exc}") from exc






def 撞车对(c, 号列表: list[str]) -> tuple[list[str], list[tuple[str, str]]]:
    重复 = sorted({x for x in 号列表 if 号列表.count(x) > 1})
    对: list[tuple[str, str]] = []
    for i, a in enumerate(号列表):
        for b in 号列表[i + 1:]:
            if a == b:
                continue
            if 是后代(c, a, b) or 是后代(c, b, a):
                对.append((a, b) if a < b else (b, a))
    return 重复, sorted(set(对))


def 执行批量(
    c,
    号列表: list[str],
    次序: str = 调度默认,
    说明: str = "",
) -> dict:
    """整批卸载。撞车时：子先或无说明 → 整笔失败；父先且有说明 → 可解释悬空。"""
    确保表(c)
    from app.modules import 子序闸账
    子序闸账.初始化(c)
    if 次序 not in 次序:
        raise 序闸拒单(400, f"次序须为 {'|'.join(次序)}")
    try:
        return _执行批量主体(c, 号列表, 次序, 说明)
    except 序闸拒单 as e:
        if e.载荷.get("错码") == 子序闸账.错码:
            raise  # 缺口拒单停原处，不写任何账
        try:
            撞车号 = e.载荷.get("撞车号") or []
            下层号 = e.载荷.get("下层挂载号") or []
            层级 = "撞车" if 撞车号 else "上层"
            _记录拒单(
                c, ",".join(str(x) for x in 号列表), 次序, 层级,
                撞车号 or 下层号, e.文案,
            )
            # 同票钉子序闸账：撞车按每个相关父挂分别钉，子号取其真实后代
            for 父号 in 撞车号 or ([号列表[0]] if 下层号 else []):
                真子 = 后代号(c, str(父号), ("已挂", 悬空态))
                if not 真子 and not 下层号:
                    continue  # 纯重复号或无后代者不立父账
                子序闸账.登记证明(
                    c,
                    父挂载号=str(父号),
                    子号列表=真子 or 下层号,
                    裁决态=子序闸账.裁决拒整批 if 撞车号 else 子序闸账.裁决拒上层,
                    载荷={"次序": 次序, "拒文案": e.文案},
                )
            c.commit()
        except Exception as exc:
            c.rollback()
            raise 序闸拒单(500, f"子序闸账登记失败，裁决撤回：{exc}") from exc
        raise


def _执行批量主体(c, 号列表: list[str], 次序: str, 说明: str) -> dict:
    from app.modules import 子序闸账
    号列表 = [str(x) for x in 号列表 if str(x)]
    if not 号列表:
        raise 序闸拒单(400, "挂载号列表为空")
    缺失 = [x for x in dict.fromkeys(号列表) if _取(c, x) is None]
    if 缺失:
        raise 序闸拒单(404, "挂载不存在：" + ",".join(sorted(缺失)), {"缺失": sorted(缺失)})
    重建边(c)  # 拓扑自疗后再核账，藏子挂假装可卸不算
    for 号 in dict.fromkeys(号列表):
        子序闸账.核对再卸父(c, 号)  # 失败闭：无账整笔停原处
    重复, 对 = 撞车对(c, 号列表)
    if 重复 or 对:
        撞车号 = sorted({x for p in 对 for x in p} | set(重复))
        if not (次序 == 父先 and 说明.strip()):
            文案 = "卸序撞车，整笔失败；相关挂载号：" + ",".join(撞车号)
            raise 序闸拒单(
                409,
                文案,
                {
                    "裁决": "拒整批",
                    "次序": 次序,
                    "撞车号": 撞车号,
                    "撞车对": [list(x) for x in 对],
                    "重复号": 重复,
                    "说明": "上下层卸载请求撞车，禁止无说明悬空",
                },
            )

        根 = [x for x in dict.fromkeys(号列表) if not any(是后代(c, y, x) for y in 号列表 if y != x)]
        with c:
            结果 = []
            悬空: list[str] = []
            for 挂载号 in 根:
                计划 = 裁决卸载(c, 挂载号, 次序, 说明)
                结果.append(_执行计划(c, 计划))
                悬空.extend(计划.get("悬空", []))
            重建边(c)
        return {
            "valid": True,
            "裁决": "撞车父先放行",
            "次序": 次序,
            "结果": 结果,
            "悬空": sorted(set(悬空)),
            "说明": 说明.strip(),
            "撞车号": 撞车号,
        }
    with c:
        结果 = []
        悬空: list[str] = []

        序 = dict.fromkeys(号列表)
        for 挂载号 in 序:
            计划 = 裁决卸载(c, 挂载号, 次序, 说明)
            结果.append(_执行计划(c, 计划))
            悬空.extend(计划.get("悬空", []))
        重建边(c)
    return {
        "valid": True,
        "裁决": "逐笔通过",
        "次序": 次序,
        "结果": 结果,
        "悬空": sorted(set(悬空)),
    }






def 核边(c, 名空间键: str | None = None) -> dict:
    """核对边表与目标路径拓扑是否一致。"""
    确保表(c)
    实际 = {
        (r["parent_mount_id"], r["child_mount_id"])
        for r in 边列表(c)
        if 名空间键 is None or r.get("名空间键") == 名空间键
    }
    应有 = set(_期望活跃边(c, 名空间键))
    
    for r in 悬空列表(c):
        if 名空间键 is None or r.get("名空间键") == 名空间键:
            应有.add((r["parent_mount_id"], r["child_mount_id"]))
    缺 = sorted(应有 - 实际)
    多 = sorted(实际 - 应有)
    return {"valid": not 缺 and not 多, "缺失边": [list(x) for x in 缺], "多余边": [list(x) for x in 多]}


def 核悬空(c, 名空间键: str | None = None) -> dict:
    """悬空账必须可解释：每条都有原因与悬空时，且挂载账状态为 dangling。"""
    确保表(c)
    行 = 悬空列表(c)
    if 名空间键 is not None:
        行 = [r for r in 行 if r.get("名空间键") == 名空间键]
    issues: list[str] = []
    for r in 行:
        if not (r.get("reason") or "").strip():
            issues.append(f"{r['child_mount_id']} 悬空无说明")
        if not (r.get("dangling_since") or "").strip():
            issues.append(f"{r['child_mount_id']} 缺 dangling_since")
        if r.get("mount_state") != 悬空态:
            issues.append(f"{r['child_mount_id']} 悬空态码不正")
    
    账内 = {r["child_mount_id"] for r in 行}
    for m in 悬空挂载列表(c, 名空间键):
        if m["挂载号"] not in 账内:
            issues.append(f"{m['挂载号']} 悬空未入隔离账")
    return {
        "valid": not issues,
        "悬空数": len(行),
        "可解释": not issues,
        "issues": issues,
    }


def 裁界依据(c, 名空间键: str | None = None) -> dict:
    """卸载序闸对载界验的票：边可核、悬空可解释、计数对齐。"""
    确保表(c)
    边 = 边列表(c, 名空间键)
    悬空 = 悬空列表(c)
    if 名空间键 is not None:
        悬空 = [r for r in 悬空 if r.get("名空间键") == 名空间键]
    边核 = 核边(c, 名空间键)
    悬空核 = 核悬空(c, 名空间键)
    issues = list(悬空核["issues"])
    if not 边核["valid"]:
        issues.append("边表与目标路径拓扑不一致")
    
    计数对齐 = len(悬空) == 悬空核["悬空数"]
    if not 计数对齐:
        issues.append("悬空计数与隔离账不一致")
    return {
        "valid": not issues,
        "边数": len(边),
        "悬空数": len(悬空),
        "悬空可解释": 悬空核["valid"],
        "计数对齐": 计数对齐,
        "issues": issues,
    }


def 调度快照(c, 名空间键: str | None = None) -> dict:
    """调度口回传：边、拒、悬空与相关号；valid 汇总。

    硬约束〔24〕联动：序闸灯同时取决于子序闸账账灯——孤儿+账空必须灭灯，
    不允许序闸单边飘绿。
    """
    from app.modules import 子序闸账
    确保表(c)
    子序闸账.初始化(c)
    边 = 边列表(c, 名空间键)
    悬空 = 悬空列表(c)
    if 名空间键 is not None:
        悬空 = [r for r in 悬空 if r.get("名空间键") == 名空间键]
    拒 = 拒单列表(c)
    依据 = 裁界依据(c, 名空间键)
    悬空号 = sorted({r["child_mount_id"] for r in 悬空})
    缺口 = 子序闸账.账缺口(c)
    if 名空间键 is not None:
        缺口 = [g for g in 缺口 if _子号属名空间(c, g["父挂载号"], 名空间键)]
    账灯 = not 缺口
    灯 = 依据["valid"] and len(悬空) == len(悬空号) and 账灯
    return {
        "valid": 灯,
        "序闸灯": 灯,
        "账灯": 账灯,
        "账缺口": 缺口,
        "子序闸账": 子序闸账.现场摘要(c),
        "次序": list(次序),
        "默认次序": 调度默认,
        "边": 边,
        "边数": len(边),
        "拒": 拒,
        "悬空": 悬空,
        "悬空数": len(悬空),
        "悬空号": 悬空号,
        "边可核": 核边(c, 名空间键)["valid"],
        "悬空可解释": 依据["悬空可解释"],
        "issues": 依据["issues"] + ([f"子序闸账缺口 {len(缺口)} 笔"] if 缺口 else []),
    }


def _子号属名空间(c, 父号: str, 名空间键: str) -> bool:
    r = c.execute("SELECT 名空间键 FROM 挂载账 WHERE 挂载号=?", (父号,)).fetchone()
    return r is not None and r["名空间键"] == 名空间键






def 夹具目录() -> Path:
    return Path(预置目录) / 夹具名


def 读夹具备选() -> tuple[Path | None, dict | None]:
    d = 夹具目录()
    for 名 in 夹具文件名:
        p = d / 名
        if p.exists():
            try:
                return p, json.loads(p.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                return p, None
    return None, None


def _校验夹具(数据: dict) -> None:
    if not isinstance(数据, dict):
        raise 序闸拒单(422, "夹具须为 JSON 对象")
    锁 = 数据.get("夹具锁") or 数据.get("lock") or ""
    if 锁 != 夹具锁:
        raise 序闸拒单(422, f"夹具锁须为 {夹具锁}")
    忙点 = 数据.get("忙点") or 数据.get("busy") or []
    if 忙点:
        raise 序闸拒单(422, "06 夹具禁止带忙点占用记录")
    for 键 in ("名空间", "挂载", "边"):
        if 键 not in 数据:
            raise 序闸拒单(422, f"夹具缺字段：{键}")
    
    blob = json.dumps(数据, ensure_ascii=False)
    for 码 in 禁用原因码:
        if 码 in blob:
            raise 序闸拒单(422, f"order-gate 禁用原因码：{码}")


def 载入夹具到(c, 数据: dict) -> dict:
    _校验夹具(数据)
    确保表(c)
    ns = 数据["名空间"]
    名空间键 = ns["名空间键"] if isinstance(ns, dict) else str(ns)
    with c:
        c.execute(
            """INSERT INTO 名空间册(名空间键,别名,类型,说明,入册时)
               VALUES (?,?,?,?,?)
               ON CONFLICT(名空间键) DO UPDATE SET 别名=excluded.别名""",
            (
                名空间键,
                ns.get("别名", "06 卸载序闸") if isinstance(ns, dict) else "06 卸载序闸",
                ns.get("类型", "主机") if isinstance(ns, dict) else "主机",
                ns.get("说明", "order-gate-only") if isinstance(ns, dict) else "order-gate-only",
                此刻(),
            ),
        )
        for m in 数据["挂载"]:
            状态 = m.get("状态", "已挂")
            if 状态 == 悬空态:
                raise 序闸拒单(422, "夹具落盘前不应预置悬空态")
            c.execute(
                """INSERT INTO 挂载账
                     (挂载号,名空间键,源路径,目标路径,模式,传播,状态,只读,申请时,卸载时,说明)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?)
                   ON CONFLICT(挂载号) DO UPDATE SET
                     目标路径=excluded.目标路径, 状态=excluded.状态""",
                (
                    m["挂载号"],
                    名空间键,
                    m.get("源路径", "/demo/src"),
                    m["目标路径"],
                    m.get("模式", "bind"),
                    m.get("传播", "private"),
                    状态,
                    1 if m.get("只读") else 0,
                    m.get("申请时", 此刻()),
                    m.get("卸载时", ""),
                    m.get("说明", ""),
                ),
            )
        
        c.execute("DELETE FROM 挂载边")
        for e in 数据["边"]:
            父, 子 = e["parent_mount_id"], e["child_mount_id"]
            c.execute(
                """INSERT OR IGNORE INTO 挂载边(parent_mount_id,child_mount_id,created_at,dangling_since)
                   VALUES (?,?,?,?)""",
                (父, 子, 此刻(), ""),
            )
        重建边(c)
    快照 = 调度快照(c, 名空间键)
    return {
        "valid": 快照["valid"],
        "夹具": 夹具名,
        "夹具锁": 夹具锁,
        "名空间键": 名空间键,
        "边数": 快照["边数"],
        "悬空数": 快照["悬空数"],
        "边": 快照["边"],
    }


def 载入夹具(c) -> dict:
    路径, 数据 = 读夹具备选()
    if 路径 is None or 数据 is None:
        raise 序闸拒单(404, f"夹具不存在或不可读：{夹具目录()}")
    return 载入夹具到(c, 数据)


def 连接并载入夹具() -> dict:
    with 连接() as c:
        return 载入夹具(c)
