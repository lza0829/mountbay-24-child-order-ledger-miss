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
