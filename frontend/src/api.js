import { getToken } from "./auth.js";

const call = async (url, opts = {}) => {
  const token = await getToken();
  const headers = token ? { Authorization: `Bearer ${token}` } : {};
  return fetch(url, { ...opts, headers });
};

const json = async (res) => {
  if (!res.ok) {
    let msg = res.statusText;
    try {
      msg = (await res.json()).detail || msg;
    } catch {}
    throw new Error(msg);
  }
  return res.json();
};

export const listWorkshops = () => call("api/workshops").then(json);
export const getWorkshop = (id) => call(`api/workshops/${id}`).then(json);
export const getAnalysis = (id) => call(`api/workshops/${id}/analysis`).then(json);
export const createWorkshop = (form) => call("api/workshops", { method: "POST", body: form }).then(json);

// Plain <a href> can't send the bearer token, so fetch the file and save it from a blob.
export async function downloadOutput(wid, oid, filename) {
  const res = await call(`api/workshops/${wid}/outputs/${oid}`);
  if (!res.ok) throw new Error("Download failed");
  const url = URL.createObjectURL(await res.blob());
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

export const deleteWorkshop = (id) =>
  call(`api/workshops/${id}`, { method: "DELETE" }).then((res) => {
    if (!res.ok) throw new Error(res.status === 409 ? "Still running" : "Delete failed");
  });

export const claudeStatus = () => call("api/claude/status").then(json);
export const claudeLogin = () => call("api/claude/login", { method: "POST" }).then(json);
// SCOPE (disabled): export const listScopeItems = () => call("api/scope-items").then(json);

export const getLogs = ({ limit = 200, level = "", runId = "" } = {}) =>
  call(`api/logs?limit=${limit}&level=${encodeURIComponent(level)}&run_id=${encodeURIComponent(runId)}`).then(json);
export const getLlmCalls = (limit = 100) => call(`api/logs/llm-calls?limit=${limit}`).then(json);
