# 载界（mountbay）

系统与底层 · 操作系统/内核 · 挂载子系统模拟  
前端 http://127.0.0.1:7200 · 接口 http://127.0.0.1:12200

```bash
docker compose up -d --build
```

## 卸载序闸（06-umount-child-order）

父子叠挂的卸载顺序裁决，边按目标路径拓扑推导（不按申请时间）。

- `order-child-first`：有下层未卸则拒上层，文案含下层挂载号（字典序），上层保持已挂。
- `order-parent-first`：上层先走，下层进悬空隔离账，状态码 `dangling`。
- 撞车：整笔失败；父先策略且带说明时可解释悬空，禁止无说明悬空。
- 边表主键 `(parent_mount_id, child_mount_id)`，带 `dangling_since`；悬空态不得当已挂放行新写。

接口：`GET /调度口`、`GET /边表`、`GET /隔离账`、`GET /载界验`、`GET /名空间/{ns_key}/入口`、
`POST /mnt/{id}/umount`、`POST /mnt/umount/batch`、`POST /演示/载入夹具`；
`GET /挂载账?状态=dangling` 可筛悬空。夹具：`fixtures/06-umount-child-order/`（锁 `order-gate-only`）。

```bash
pip install -r backend/requirements-dev.txt
pytest backend/tests
```

## 子序闸账（硬约束〔24〕child-order-ledger-miss）

序闸基座裁决口径不动，本刀口只补「子序闸账」：序闸一旦对外落字（`拒上层` /
`父先卸` / `拒整批`，裁决态原文进账禁旁路改字），同笔事务必须在唯一写入口
`子序闸账表` 钉账——父挂载号、子号列表摘要（字典序，与拒父文案同序）、裁决态、
账时。账只许钉一处，同票缺口双写即破不变量。

- **同票序闸臂**：再卸父与序闸账同笔。销账后再点整拒，父挂仍在；账齐时序闸灯仍绿。
- **缺口卸父臂（已拍板）**：允许再点，但必须钉序闸缺口并熄灭序闸绿；无账不得让
  父挂静默消失，错码 `子序闸账缺失`（HTTP 409）。父挂在否与序闸灯两臂分开验。
- 无子父挂不查账（对照直卸不误伤、不冒孤儿）；悬空也走账，悬空消卸须在账内名单核到。
- 邻父账贴本父不认；藏子挂（删边）假装可卸不算——子号按边表 + 目标路径拓扑双路推导。
- 并发失败闭：登记/补登与裁决同事务（savepoint），半截账撤回裁决前水位。
- 核证口 `GET /核证/子序闸账`：证明、核对（父挂载号/子号列表/裁决态/账有无/序闸灯/
  核对位）、缺口；`GET /核证/子序闸账/核对/{mount_id}` 单挂核账。

夹具分目录：`fixtures/bf24-序闸同票夹/`（正例拒父后再点）、
`fixtures/bf24-卸父缺口夹/`（负例销账再点按缺口臂收口、邻父/无子对照）；
`fixtures/bf24_并发夹具.json`、`fixtures/bf24_删证明夹具.json` 对应并发失败闭与
删证明重写场景（测试见 `backend/tests/test_bf24_*.py`）。
