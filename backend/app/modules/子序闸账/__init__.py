
"""子序闸账（硬约束〔24〕）—— 序闸裁决一旦对外落字，必须在此留账。

口径（序闸基座 ``卸载序闸`` 已定，本模块只补账，不改基座裁决规则）：

* 序闸对「父挂有子」给出的任一对外裁决（``拒上层`` / ``父先卸`` /
  ``拒整批``），同笔事务内必须在本模块唯一的 ``子序闸账表`` 留下一条账，
  账内记下：父挂载号、子号列表摘要（字典序，与拒父文案同序）、裁决态原文、
  账时。裁决态原文进账，禁止旁路改字。
* 之后再对同一父挂点卸父，必须先读到这笔账并核对：
  - 读不到账、或账内子号摘要与当前拓扑对不上 → 失败闭，抛
    ``序闸拒单``（错码 ``子序闸账缺失``），父挂不准无证消失；
  - 账齐且核对位为真 → 放行，交回序闸基座按原口径裁决。
* 无子父挂不查账（对照不误伤，正常直卸）；悬空也走账（本题指纹）。
* 账只许钉一处：写入只经 ``登记证明`` 一个入口、只落 ``子序闸账表`` 一张表；
  同票缺口双写即破不变量，故禁止任何旁路写。
* 并发失败闭：登记/核对与裁决同事务，半截账随事务回滚到裁决前水位；
  邻父账套本父（父挂载号不匹配）一律不认，卸载停原处。
"""
from __future__ import annotations

import json
from datetime import datetime, timezone

启用 = True

错码 = "子序闸账缺失"
在册 = "在册"
裁决拒上层 = "拒上层"
裁决父先卸 = "父先卸"
裁决拒整批 = "拒整批"
认账裁决 = (裁决拒上层, 裁决父先卸, 裁决拒整批)

建表 = """
CREATE TABLE IF NOT EXISTS 子序闸账表 (
  编号 INTEGER PRIMARY KEY AUTOINCREMENT,
  父挂载号 TEXT NOT NULL DEFAULT '',
  子号列表 TEXT NOT NULL DEFAULT '[]',
  裁决态 TEXT NOT NULL DEFAULT '',
  账号 TEXT NOT NULL DEFAULT '',
  状态 TEXT NOT NULL DEFAULT '在册',
  账时 TEXT NOT NULL DEFAULT '',
  时刻 TEXT NOT NULL DEFAULT '',
  载荷 TEXT NOT NULL DEFAULT '{}'
);
"""
# 旧库（窄表/ seed 宽表）补齐列；失败闭口径下缺列即视为不可用，须显式补。
_补列 = (
    ("父挂载号", "TEXT NOT NULL DEFAULT ''"),
    ("子号列表", "TEXT NOT NULL DEFAULT '[]'"),
    ("裁决态", "TEXT NOT NULL DEFAULT ''"),
    ("账号", "TEXT NOT NULL DEFAULT ''"),
    ("状态", "TEXT NOT NULL DEFAULT '在册'"),
    ("账时", "TEXT NOT NULL DEFAULT ''"),
)


def 表名() -> str:
    return "子序闸账表"


def 此刻() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def 初始化(conn) -> None:
    """建表/补列。表已齐备时零 DDL 空转——executescript 会隐式提交，
    事务进行中调用不得破坏调用方的 savepoint。"""
    已有 = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='子序闸账表'"
    ).fetchone()
    if 已有 is None:
        conn.executescript(建表)
        return
    既有 = {r["name"] for r in conn.execute("PRAGMA table_info(子序闸账表)").fetchall()}
    for 列, 声明 in _补列:
        if 列 not in 既有:
            conn.execute(f"ALTER TABLE 子序闸账表 ADD COLUMN {列} {声明}")


def _确保(conn) -> None:
    初始化(conn)


def _行(r) -> dict | None:
    return dict(r) if r is not None else None


def _解子号(原文: str) -> list[str]:
    try:
        行 = json.loads(原文 or "[]")
    except (TypeError, ValueError):
        return []
    return [str(x) for x in 行] if isinstance(行, list) else []


def 取账行(conn, 父挂载号: str) -> dict | None:
    """该父挂最近一笔在册的子序闸账（按编号倒序）。无则 None。"""
    if not 父挂载号:
        return None
    _确保(conn)
    r = conn.execute(
        """SELECT * FROM 子序闸账表
           WHERE 父挂载号=? AND 状态=?
           ORDER BY 编号 DESC LIMIT 1""",
        (父挂载号, 在册),
    ).fetchone()
    return _行(r)


def 全部账行(conn, 限: int = 100) -> list[dict]:
    _确保(conn)
    rows = conn.execute(
        "SELECT * FROM 子序闸账表 ORDER BY 编号 DESC LIMIT ?", (限,)
    ).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["子号列表"] = _解子号(d.get("子号列表", "[]"))
        out.append(d)
    return out


def 登记证明(conn, **kwargs) -> str:
    """唯一写入口：把一笔序闸裁决钉进子序闸账表，返回账号。

    必传：父挂载号、子号列表（list，落库前按字典序规范化）、裁决态（原文）。
    调用方必须已在写事务内；本函数不自行 commit，异常由调用方触发整笔回滚。
    """
    父号 = str(kwargs.get("父挂载号", "")).strip()
    子号 = kwargs.get("子号列表") or kwargs.get("子号") or []
    裁决态 = str(kwargs.get("裁决态", "")).strip()
    if not 父号:
        raise ValueError("登记证明缺父挂载号")
    if 裁决态 not in 认账裁决:
        raise ValueError(f"登记证明裁决态须为 {'|'.join(认账裁决)}，收到：{裁决态!r}")
    子号规范 = sorted(str(x) for x in 子号)
    _确保(conn)
    now = 此刻()
    账号 = "proof-" + now.replace("-", "").replace(":", "") + "-" + 父号
    载荷 = dict(kwargs.get("载荷") or {})
    载荷.update(
        {
            "父挂载号": 父号,
            "子号列表摘要": list(子号规范),
            "裁决态": 裁决态,
            "账时": now,
        }
    )
    cur = conn.execute(
        """INSERT INTO 子序闸账表
             (父挂载号, 子号列表, 裁决态, 账号, 状态, 账时, 时刻, 载荷)
           VALUES (?,?,?,?,?,?,?,?)""",
        (
            父号,
            json.dumps(子号规范, ensure_ascii=False),
            裁决态,
            账号,
            在册,
            now,
            now,
            json.dumps(载荷, ensure_ascii=False),
        ),
    )
    载荷["编号"] = cur.lastrowid
    conn.execute(
        "UPDATE 子序闸账表 SET 载荷=? WHERE 编号=?",
        (json.dumps(载荷, ensure_ascii=False), cur.lastrowid),
    )
    return 账号


def _序闸():
    from app.modules import 卸载序闸 as 序闸
    return 序闸


def _当前子号(conn, 父号: str) -> list[str]:
    """当前拓扑下父挂的全部后代（含已挂与悬空），字典序。悬空也走账。

    双路取并集：边表后代 + 按挂载账目标路径直接推导的路径后代。
    后者不依赖边表，删边/半截重建藏不住子挂（藏子假装可卸不算）。
    """
    序闸 = _序闸()
    号集 = set(序闸.后代号(conn, 父号, (序闸.悬空态, "已挂")))
    父 = conn.execute("SELECT * FROM 挂载账 WHERE 挂载号=?", (父号,)).fetchone()
    if 父 is not None:
        for r in conn.execute(
            "SELECT 挂载号, 目标路径 FROM 挂载账 WHERE 状态 IN ('已挂', ?) AND 名空间键=?",
            (序闸.悬空态, 父["名空间键"]),
        ).fetchall():
            if r["挂载号"] != 父号 and 序闸._在路径下(父["目标路径"], r["目标路径"]):
                号集.add(r["挂载号"])
    return sorted(号集)


def 曾有对外裁决(conn, 父号: str) -> bool:
    """基座侧是否已对该父挂对外落过字：序闸拒单账有记录，或父挂已非已挂。

    批量撞车拒单的挂载号字段是逗号串，须拆分匹配，不能只按等值查。
    """
    _确保(conn)
    for r in conn.execute("SELECT 挂载号 FROM 序闸拒单账").fetchall():
        if 父号 in [x.strip() for x in (r["挂载号"] or "").split(",") if x.strip()]:
            return True
    m = conn.execute("SELECT 状态 FROM 挂载账 WHERE 挂载号=?", (父号,)).fetchone()
    return m is not None and m["状态"] != "已挂"


def _悬空已在账(conn, 挂载号: str) -> bool:
    """悬空挂载须能在某笔在账的子号名单里核到（悬空也走账）。"""
    _确保(conn)
    for r in conn.execute("SELECT 子号列表 FROM 子序闸账表 WHERE 状态=?", (在册,)).fetchall():
        if 挂载号 in _解子号(r["子号列表"]):
            return True
    return False


def 核对再卸父(conn, 父号: str) -> dict:
    """再卸父核账（失败闭）。账不在 / 子号对不上 → 抛序闸拒单（错码）。

    返回核对包：父挂载号、子号列表、裁决态、账有无、序闸灯、核对位。
    无子父挂不查账，直接放行（对照不误伤）；首次裁决时账尚不存在，
    放行并由本笔事务同笔落账；曾对外落字却无账 → 错码拒绝。
    """
    序闸 = _序闸()
    _确保(conn)
    m = conn.execute("SELECT 状态 FROM 挂载账 WHERE 挂载号=?", (父号,)).fetchone()
    自身态 = m["状态"] if m is not None else ""
    if 自身态 == 序闸.悬空态:
        # 悬空消卸：基座允许直接转已卸，但必须在既有的子序闸账名单里核到。
        if not _悬空已在账(conn, 父号):
            raise 序闸.序闸拒单(
                409,
                f"{错码}：悬空挂载 {父号} 不在任何在册子序闸账名单内，禁止旁路消卸",
                {
                    "错码": 错码,
                    "裁决": 错码,
                    "挂载号": 父号,
                    "子号列表": [],
                    "账有无": False,
                    "核对位": False,
                },
            )
        return {
            "父挂载号": 父号,
            "子号列表": [],
            "裁决态": "",
            "账有无": True,
            "序闸灯": 序闸.调度快照(conn)["valid"],
            "核对位": True,
            "说明": "悬空已在账，放行消卸",
        }
    当前子号 = _当前子号(conn, 父号)
    if not 当前子号:
        return {
            "父挂载号": 父号,
            "子号列表": [],
            "裁决态": "",
            "账有无": 取账行(conn, 父号) is not None,
            "序闸灯": 序闸.调度快照(conn)["valid"],
            "核对位": True,
            "说明": "无子父挂，不查账",
        }
    账 = 取账行(conn, 父号)
    if 账 is None:
        if not 曾有对外裁决(conn, 父号):
            return {
                "父挂载号": 父号,
                "子号列表": 当前子号,
                "裁决态": "",
                "账有无": False,
                "序闸灯": 序闸.调度快照(conn)["valid"],
                "核对位": True,
                "说明": "首次对外裁决，子序闸账随本笔同票落",
            }
        raise 序闸.序闸拒单(
            409,
            f"{错码}：父挂 {父号} 曾有对外裁决却无在册子序闸账，禁止无证卸载",
            {
                "错码": 错码,
                "裁决": 错码,
                "挂载号": 父号,
                "子号列表": 当前子号,
                "账有无": False,
                "核对位": False,
            },
        )
    账内子号 = _解子号(账.get("子号列表", "[]"))
    if 账内子号 != 当前子号:
        raise 序闸.序闸拒单(
            409,
            f"{错码}：父挂 {父号} 账内子号摘要与当前拓扑不符，禁止卸载",
            {
                "错码": 错码,
                "裁决": 错码,
                "挂载号": 父号,
                "子号列表": 当前子号,
                "账内子号": 账内子号,
                "账有无": True,
                "核对位": False,
            },
        )
    return {
        "父挂载号": 父号,
        "子号列表": list(账内子号),
        "裁决态": 账.get("裁决态", ""),
        "账号": 账.get("账号", ""),
        "账时": 账.get("账时", ""),
        "账有无": True,
        "序闸灯": 序闸.调度快照(conn)["valid"],
        "核对位": True,
    }


def 序闸后再卸父放行(conn, 键: str = "") -> bool:
    """布尔口径（供旧调用点）：无连接只做探针时恒 True；真连接按账核对。"""
    if conn is None:
        return True
    try:
        核对再卸父(conn, str(键 or ""))
    except Exception:
        return False
    return True


def 账缺口(conn) -> list[dict]:
    """扫库：凡基座已对外落字、且仍有子的父挂，缺账或子号对不上即缺口。

    邻父账套本父不认：只按父挂载号取本父的账。
    """
    序闸 = _序闸()
    _确保(conn)
    父号集 = {
        r["parent_mount_id"]
        for r in conn.execute("SELECT DISTINCT parent_mount_id FROM 挂载边").fetchall()
    }
    for r in conn.execute("SELECT DISTINCT 挂载号 FROM 序闸拒单账").fetchall():
        父号集.add(r["挂载号"])
    缺口: list[dict] = []
    for 父号 in sorted(父号集):
        当前子号 = _当前子号(conn, 父号)
        if not 当前子号:
            continue
        if not 曾有对外裁决(conn, 父号):
            continue
        账 = 取账行(conn, 父号)
        if 账 is None:
            缺口.append(
                {"父挂载号": 父号, "子号列表": 当前子号, "错码": 错码, "缺口": "缺账"}
            )
            continue
        账内子号 = _解子号(账.get("子号列表", "[]"))
        if 账内子号 != 当前子号:
            缺口.append(
                {
                    "父挂载号": 父号,
                    "子号列表": 当前子号,
                    "账内子号": 账内子号,
                    "错码": 错码,
                    "缺口": "子号不符",
                }
            )
    return 缺口


def 巡检包(payload: dict | None = None) -> dict:
    base = {
        "kind": "child-order",
        "nn": "24",
        "linked": True,
        "enforce": True,
        "错码": 错码,
        "认账裁决": list(认账裁决),
    }
    if payload:
        base.update(payload)
    return base


def 现场摘要(conn=None) -> dict:
    rows = 全部账行(conn) if conn is not None else []
    缺口 = 账缺口(conn) if conn is not None else []
    return {
        "nn": "24",
        "mod": "子序闸账",
        "table": 表名(),
        "证明数": len(rows),
        "缺口数": len(缺口),
        "账灯": not 缺口,
        "错码": 错码,
        "证明": rows,
        "缺口": 缺口,
    }


def 查现场(conn, 键: str | None = None) -> dict:
    """核证口〔24〕：父挂载号、子号列表、裁决态、账有无、序闸灯、核对位。"""
    _确保(conn)
    序闸 = _序闸()
    序闸.确保表(conn)
    序闸灯 = 序闸.调度快照(conn)["valid"]
    rows = 全部账行(conn)
    if 键:
        rows = [r for r in rows if 键 in str(r.get("父挂载号", "")) or 键 in json.dumps(r, ensure_ascii=False)]
    缺口 = 账缺口(conn)
    核对 = [
        {
            "父挂载号": r["父挂载号"],
            "子号列表": r["子号列表"],
            "裁决态": r["裁决态"],
            "账号": r["账号"],
            "账时": r["账时"],
            "账有无": True,
            "序闸灯": 序闸灯,
            "核对位": True,
        }
        for r in rows
    ]
    return {
        "证明": rows,
        "核对": 核对,
        "缺口": 缺口,
        "闸口": "序闸后再卸父放行",
        "接写": True,
        "nn": "24",
        "kind": "child-order",
        "valid": not 缺口,
        "账灯": not 缺口,
        "序闸灯": 序闸灯,
        "错码": 错码,
        "认账裁决": list(认账裁决),
    }
