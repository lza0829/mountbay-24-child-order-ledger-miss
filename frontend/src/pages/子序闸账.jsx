import React, { useEffect, useState } from "react";
import { get } from "../api.js";

export default function 页子序闸账() {
  const [rows, setRows] = useState(null);
  const [err, setErr] = useState("");
  const reload = () => {
    get("/核证/子序闸账").then(setRows).catch((e) => setErr(String(e.message || e)));
  };
  useEffect(() => { reload(); }, []);

  if (!rows) {
    return (
      <div>
        <h1 className="题">子序闸账核证〔24〕</h1>
        {err && <pre className="码 bad">{err}</pre>}
        <p className="静">载入中…</p>
      </div>
    );
  }

  return (
    <div>
      <div className="牌">
        <h2>子序闸账核证〔24〕</h2>
        <p>
          序闸裁决一旦对外落字即同票钉账：父挂载号、子号列表摘要、裁决态原文、账时。
          再卸父先核账，账不在亮错码「{rows.错码}」，父挂不准无证消失。
        </p>
        <div className="行">
          <button className="主钮" onClick={reload}>刷新核证</button>
          <span className={rows.序闸灯 ? "ok" : "bad"}>
            序闸灯：{rows.序闸灯 ? "绿" : "灭"}
          </span>
          <span className={rows.账灯 ? "ok" : "bad"}>
            账灯：{rows.账灯 ? "齐" : "缺口"}
          </span>
          <span className="静">证明 {rows.证明?.length || 0} 笔 · 缺口 {rows.缺口?.length || 0} 笔</span>
        </div>
        {err && <pre className="码 bad">{err}</pre>}
      </div>

      <div className="牌">
        <h3>账缺口（孤儿+账空必须灭灯）</h3>
        {(rows.缺口 || []).length === 0 ? <p className="静">无缺口</p> : (
          <table className="表">
            <thead><tr><th>父挂载号</th><th>当前子号</th><th>账内子号</th><th>缺口</th><th>错码</th></tr></thead>
            <tbody>
              {rows.缺口.map((g, i) => (
                <tr key={i}>
                  <td className="path">{g.父挂载号}</td>
                  <td className="path">{(g.子号列表 || []).join(",")}</td>
                  <td className="path">{(g.账内子号 || []).join(",") || "—"}</td>
                  <td className="bad">{g.缺口}</td>
                  <td className="bad">{g.错码}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      <div className="牌">
        <h3>子序闸账（裁决态原文进账，禁旁路改字）</h3>
        {(rows.证明 || []).length === 0 ? <p className="静">账空</p> : (
          <table className="表">
            <thead>
              <tr><th>父挂载号</th><th>子号列表摘要</th><th>裁决态</th><th>账态</th><th>账时</th><th>账号</th></tr>
            </thead>
            <tbody>
              {rows.证明.map((r) => (
                <tr key={r.编号}>
                  <td className="path">{r.父挂载号}</td>
                  <td className="path">{(r.子号列表 || []).join(",")}</td>
                  <td>{r.裁决态}</td>
                  <td className={r.状态 === "在册" ? "ok" : "bad"}>{r.状态}</td>
                  <td className="静">{r.账时}</td>
                  <td className="path">{r.账号}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      <div className="牌">
        <h3>核对位（父挂载号/子号/裁决态/账有无/序闸灯/核对位）</h3>
        {(rows.核对 || []).length === 0 ? <p className="静">无核对行</p> : (
          <table className="表">
            <thead><tr><th>父挂载号</th><th>子号列表</th><th>裁决态</th><th>账有无</th><th>序闸灯</th><th>核对位</th></tr></thead>
            <tbody>
              {rows.核对.map((r, i) => (
                <tr key={i}>
                  <td className="path">{r.父挂载号}</td>
                  <td className="path">{(r.子号列表 || []).join(",")}</td>
                  <td>{r.裁决态}</td>
                  <td>{r.账有无 ? "有" : "无"}</td>
                  <td className={r.序闸灯 ? "ok" : "bad"}>{r.序闸灯 ? "绿" : "灭"}</td>
                  <td className={r.核对位 ? "ok" : "bad"}>{r.核对位 ? "真" : "伪"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
