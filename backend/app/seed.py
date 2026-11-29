from app.db import 连接

STUBS = [
    "绑定递归",
    "传播切换撕裂",
    "忙点半截卸载",
    "跨名空间窥视",
    "只读叠写",
    "循环挂载检出",
    "延迟卸载",
    "挂载命名冲突",
    "根转移可见性",
    "叠挂覆盖裁决",
    "传播涟漪拒卸",
    "名空间冻结写闸",
    "挂载快照钉",
    "忙点继承",
    "卸载回声账",
    "只读升格窗",
    "窥视审计链",
]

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

CREATE TABLE IF NOT EXISTS 名空间册 (
  名空间键 TEXT PRIMARY KEY,
  别名 TEXT NOT NULL,
  类型 TEXT NOT NULL DEFAULT '主机',
  说明 TEXT NOT NULL DEFAULT '',
  入册时 TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS 挂载账 (
  挂载号 TEXT PRIMARY KEY,
  名空间键 TEXT NOT NULL,
  源路径 TEXT NOT NULL,
  目标路径 TEXT NOT NULL,
  模式 TEXT NOT NULL DEFAULT 'bind',
  传播 TEXT NOT NULL DEFAULT 'private',
  状态 TEXT NOT NULL DEFAULT '已挂',
  只读 INTEGER NOT NULL DEFAULT 0,
  申请时 TEXT NOT NULL,
  卸载时 TEXT NOT NULL DEFAULT '',
  说明 TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS 忙点闸 (
  忙点号 TEXT PRIMARY KEY,
  挂载号 TEXT NOT NULL,
  占用说明 TEXT NOT NULL DEFAULT '',
  状态 TEXT NOT NULL DEFAULT '占用',
  占用时 TEXT NOT NULL,
  释放时 TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS 空桩 (
  名 TEXT PRIMARY KEY,
  状态 TEXT NOT NULL DEFAULT '空桩'
);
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


def 初始化库() -> None:
    with 连接() as c:
        c.executescript(建表)
        for n in STUBS:
            c.execute("INSERT OR IGNORE INTO 空桩(名) VALUES (?)", (n,))
        
        c.execute("DELETE FROM 空桩 WHERE 名='卸载序闸'")
        c.commit()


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

