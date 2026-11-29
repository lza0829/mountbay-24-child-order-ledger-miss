import React, { useEffect, useState } from "react";
import { get, post } from "../api.js";

const 序 = ["order-child-first", "order-parent-first"];

export default function 卸载序闸() {
  const [调度, set调度] = useState(null);
  const [账, set账] = useState([]);
  const [err, setErr] = useState("");
  const [msg, setMsg] = useState("");
  const [次序, set次序] = useState("order-child-first");
  const [说明, set说明] = useState("");
  const [选, set选] = useState([]);

  const load = async () => {
    set调度(await get("/调度口"));
    set账(await get("/挂载账"));
  };
  useEffect(() => { load().catch((e) => setErr(String(e))); }, []);

  const 已挂 = 账.filter((m) => m.状态 === "已挂");

  function 切(号) {
    set选((prev) => (prev.includes(号) ? prev.filter((x) => x !== 号) : [...prev, 号]));
  }

  async function 载夹具() {
    try {
      const r = await post("/演示/载入夹具");
      setMsg(`已载入 ${r.夹具}（${r.夹具锁}）· 边 ${r.边数}`);
      await load();
    } catch (e) {
      setMsg("载入失败：" + String(e));
    }
  }

  async function 卸(号) {
    try {
      const r = await post(`/mnt/${号}/umount`, { 次序, 说明 });
      setMsg(`已卸 ${号}${r.悬空?.length ? " · 悬空 " + r.悬空.join(",") : ""}`);
      await load();
    } catch (e) {
      setMsg("被拒：" + String(e));
      await load();
    }
  }

  async function 批卸() {
    try {
      const r = await post("/mnt/umount/batch", { 挂载号列表: 选, 次序, 说明 });
      setMsg(`整批${r.裁决}${r.悬空?.length ? " · 悬空 " + r.悬空.join(",") : ""}`);
      set选([]);
      await load();
    } catch (e) {
      setMsg("整批失败：" + String(e));
      await load();
    }
  }

  return (
    <div>
      <div className="牌">
        <h2>卸载序闸</h2>
        <p>
          上层/下层按目标路径定序。子先：有下层未卸则拒上层并列下层号；父先：上层先走，下层进悬空隔离。
        </p>
        <div className="行">
          <button className="主钮" onClick={载夹具}>载入 06 夹具</button>
          <select value={次序} onChange={(e) => set次序(e.target.value)}>
            {序.map((x) => <option key={x} value={x}>{x}</option>)}
          </select>
          <input
            value={说明}
            onChange={(e) => set说明(e.target.value)}
            placeholder="父先/撞车说明（悬空须可解释）"
          />
          <button onClick={批卸} disabled={!选.length}>整批卸载（{选.length}）</button>
        </div>
        {msg && <p className={msg.startsWith("被拒") || msg.includes("失败") ? "bad" : "静"}>{msg}</p>}
        {err && <p className="bad">{err}</p>}
      </div>

      <div className="牌">
        <h3>已挂（勾选可整批）</h3>
        <table className="表">
          <thead><tr><th></th><th>挂载号</th><th>目标</th><th>操作</th></tr></thead>
          <tbody>
            {已挂.map((m) => (
              <tr key={m.挂载号}>
                <td><input type="checkbox" checked={选.includes(m.挂载号)} onChange={() => 切(m.挂载号)} /></td>
                <td className="path">{m.挂载号}</td>
                <td className="path">{m.目标路径}</td>
                <td><button onClick={() => 卸(m.挂载号)}>按 {次序} 卸</button></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {调度 && (
        <div className="牌">
          <h3>
            调度口 · {调度.valid ? <span className="ok">valid</span> : <span className="bad">未过</span>}
            {"　"}
            序闸灯：
            {调度.序闸灯 ? <span className="ok">绿</span> : <span className="bad">灭</span>}
            {"　"}
            账灯：
            {调度.账灯 ? <span className="ok">齐</span> : <span className="bad">缺口</span>}
          </h3>
          {调度.账缺口?.length > 0 && (
            <>
              <h4 className="bad">子序闸账缺口（无账不得让父挂静默消失）</h4>
              <table className="表">
                <thead><tr><th>父挂载号</th><th>当前子号</th><th>缺口</th><th>错码</th></tr></thead>
                <tbody>
                  {调度.账缺口.map((g, i) => (
                    <tr key={i}>
                      <td className="path">{g.父挂载号}</td>
                      <td className="path">{(g.子号列表 || []).join(",")}</td>
                      <td className="bad">{g.缺口}</td>
                      <td className="bad">{g.错码}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </>
          )}
          <div className="格网">
            <div className="格"><span className="静">边</span><b>{调度.边数}</b></div>
            <div className="格"><span className="静">悬空</span><b>{调度.悬空数}</b></div>
            <div className="格"><span className="静">拒单</span><b>{调度.拒.length}</b></div>
            <div className="格"><span className="静">子序闸账</span><b>{调度.子序闸账?.证明数 ?? 0}</b></div>
          </div>
          <h4>边表（父 → 子）</h4>
          <table className="表">
            <thead><tr><th>parent_mount_id</th><th>child_mount_id</th><th>dangling_since</th></tr></thead>
            <tbody>
              {调度.边.map((e) => (
                <tr key={e.parent_mount_id + e.child_mount_id}>
                  <td className="path">{e.parent_mount_id}</td>
                  <td className="path">{e.child_mount_id}</td>
                  <td className="静">{e.dangling_since || "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <h4>悬空隔离账</h4>
          {调度.悬空.length === 0 ? <p className="静">无悬空</p> : (
            <table className="表">
              <thead><tr><th>子挂载号</th><th>父</th><th>原因</th></tr></thead>
              <tbody>
                {调度.悬空.map((d) => (
                  <tr key={d.child_mount_id}>
                    <td className="path">{d.child_mount_id}</td>
                    <td className="path">{d.parent_mount_id}</td>
                    <td className="静">{d.reason}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          <h4>拒单回传</h4>
          {调度.拒.length === 0 ? <p className="静">无拒单</p> : (
            <table className="表">
              <thead><tr><th>挂载号</th><th>次序</th><th>层级</th><th>相关号</th><th>文案</th></tr></thead>
              <tbody>
                {调度.拒.map((r) => (
                  <tr key={r.序号}>
                    <td className="path">{r.挂载号}</td>
                    <td>{r.次序}</td>
                    <td>{r.层级}</td>
                    <td className="path">{(r.下层号 || []).join(",")}</td>
                    <td className="静">{r.文案}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}
    </div>
  );
}
