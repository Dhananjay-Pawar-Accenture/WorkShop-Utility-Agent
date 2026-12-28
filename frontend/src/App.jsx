import { useCallback, useEffect, useState } from "react";
import { claudeLogin, claudeStatus, createWorkshop, deleteWorkshop, downloadOutput, getAnalysis, getLlmCalls, getLogs, getWorkshop, /* SCOPE: listScopeItems, */ listWorkshops } from "./api.js";
import { authEnabled, msal, signIn, signOut } from "./auth.js";

const RUNNING = ["created", "transcribing", "analysing", "generating"];

const MODES = {
  workshop: {
    label: "Workshop analysis",
    blurb: "Workshop material / recording / transcript → KDD catalogue, action items, risks & dependencies",
  },
  meeting: {
    label: "General",
    blurb: "Recording / transcript → minutes of meeting (MoM) and action items",
  },
};

function ClaudeGate({ onReady }) {
  const [st, setSt] = useState(null);
  const [msg, setMsg] = useState("");

  const check = useCallback(
    () =>
      claudeStatus()
        .then((s) => { setSt(s); if (s.loggedIn) onReady(s); })
        .catch(() => setSt({ loggedIn: false, detail: "Server unreachable" })),
    [onReady]
  );
  useEffect(() => {
    check();
    const t = setInterval(check, 3000); // pick up the sign-in as soon as it completes in the browser
    return () => clearInterval(t);
  }, [check]);

  const signIn = async () => {
    try { setMsg((await claudeLogin()).message); } catch (e) { setMsg(e.message); }
  };

  return (
    <div className="gate card">
      <h1>Workshop Analysis Agent</h1>
      <p>{st ? st.detail : "Checking your Claude sign-in..."}</p>
      {st && !st.loggedIn && <button onClick={signIn}>Sign in to Claude</button>}
      {msg && <p className="muted">{msg}</p>}
    </div>
  );
}

function ModePicker({ onPick }) {
  return (
    <div className="card">
      <h2>What would you like to do?</h2>
      <div className="modes">
        {Object.entries(MODES).map(([key, m]) => (
          <button key={key} className="mode" onClick={() => onPick(key)}>
            <strong>{m.label}</strong>
            <span>{m.blurb}</span>
          </button>
        ))}
      </div>
    </div>
  );
}

// ---- Scope items picker: disabled for now (commented out). To re-enable, uncomment this block,
// the places tagged SCOPE below, and listScopeItems in api.js.
// const SCOPE_PREVIEW = 2; // chips shown before "See more"
// const statusClass = (s = "") =>
//   s.startsWith("In scope") ? "in" : s.startsWith("Open") ? "open" : s.startsWith("Out") ? "out" : "tbd";
//
// function ScopePicker({ scope, setScope, locked }) {
//   const [items, setItems] = useState([]);
//   const [expanded, setExpanded] = useState(false);
//
//   useEffect(() => {
//     listScopeItems().then(setItems).catch(() => setItems([]));
//   }, []);
//
//   if (!items.length) return null;
//   const selected = new Set(scope.split(/[,;\s]+/).map((s) => s.trim().toUpperCase()).filter(Boolean));
//   const toggle = (id) => {
//     const next = new Set(selected);
//     next.has(id) ? next.delete(id) : next.add(id);
//     setScope([...next].join(", "));
//   };
//   const shown = expanded ? items : items.slice(0, SCOPE_PREVIEW);
//
//   return (
//     <div className="scope-picker">
//       <div className="scope-title">Available scope items ({items.length})</div>
//       <div className="chips">
//         {shown.map((it) => (
//           <button
//             type="button"
//             key={it.id}
//             disabled={locked}
//             className={`chip ${statusClass(it.status)} ${selected.has(it.id) ? "on" : ""}`}
//             title={`${it.name}${it.status ? " - " + it.status : ""}`}
//             onClick={() => toggle(it.id)}
//           >
//             {it.id}
//           </button>
//         ))}
//         {items.length > SCOPE_PREVIEW && (
//           <button type="button" className="see-more" onClick={() => setExpanded(!expanded)}>
//             {expanded ? "See less" : `See more (${items.length - SCOPE_PREVIEW})`}
//           </button>
//         )}
//       </div>
//       {expanded && (
//       <div className="scope-legend">
//         <span className="chip in">In scope</span>
//         <span className="chip open">Open</span>
//         <span className="chip tbd">TBD</span>
//         <span className="chip out">Out of scope</span>
//         <span className="muted">Hover a code to see its name</span>
//       </div>
//       )}
//     </div>
//   );
// }

function NewWorkshop({ mode, running, onStarted, onChangeMode }) {
  const isWorkshop = mode === "workshop";
  const [name, setName] = useState("");
  // SCOPE: const [scope, setScope] = useState("");
  // MEETING DATE INPUT (disabled): const [meetingDate, setMeetingDate] = useState("");
  const [recording, setRecording] = useState(null);
  const [transcript, setTranscript] = useState(null);
  const [notes, setNotes] = useState([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const locked = busy || running; // block all inputs while uploading or while a run is in progress

  const submit = async (e) => {
    e.preventDefault();
    const formEl = e.target;
    setError("");
    const form = new FormData();
    form.append("name", name);
    form.append("mode", mode);
    // SCOPE: if (isWorkshop) form.append("scope", scope);
    // MEETING DATE INPUT (disabled): if (isWorkshop && meetingDate) form.append("meeting_date", meetingDate);
    if (recording) form.append("recording", recording);
    if (transcript) form.append("transcript", transcript);
    if (isWorkshop) notes.forEach((n) => form.append("notes", n));
    setBusy(true);
    try {
      await createWorkshop(form);
      setName("");
      // SCOPE: setScope("");
      // MEETING DATE INPUT (disabled): setMeetingDate("");
      setRecording(null);
      setTranscript(null);
      setNotes([]);
      formEl.reset();
      await onStarted(); // stay busy until the list shows the new run, so the form never unlocks in between
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <form className="card" onSubmit={submit}>
      <h2 className="mode-head">
        <select
          className="mode-select"
          value={mode}
          disabled={locked}
          onChange={(e) => onChangeMode(e.target.value)}
          aria-label="Type"
        >
          {Object.entries(MODES).map(([key, m]) => (
            <option key={key} value={key}>{m.label}</option>
          ))}
        </select>
      </h2>
      <label>
        Name
        <input disabled={locked} required value={name} onChange={(e) => setName(e.target.value)} />
      </label>
      {/* SCOPE (disabled):
      {isWorkshop && (
        <label>
          Scope items (e.g. BD6, J45)
          <input disabled={locked} value={scope} onChange={(e) => setScope(e.target.value)} />
        </label>
      )}
      {isWorkshop && <ScopePicker scope={scope} setScope={setScope} locked={locked} />}
      */}
      {/* MEETING DATE INPUT (disabled): the date is read from the material, file name or file properties.
      {isWorkshop && (
        <label>
          Meeting date
          <input disabled={locked} type="date" value={meetingDate} onChange={(e) => setMeetingDate(e.target.value)} />
        </label>
      )}
      */}
      <label>
        Recording (audio/video)
        <input disabled={locked} type="file" accept="audio/*,video/*" onChange={(e) => setRecording(e.target.files[0] || null)} />
      </label>
      <label>
        ...or transcript (.txt, .docx, .pdf, .vtt, .srt, .md)
        <input disabled={locked} type="file" accept=".txt,.docx,.pdf,.vtt,.srt,.md" onChange={(e) => setTranscript(e.target.files[0] || null)} />
      </label>
      {isWorkshop && (
        <label>
          Workshop material (decks, notes, optional)
          <input disabled={locked} type="file" multiple onChange={(e) => setNotes([...e.target.files])} />
        </label>
      )}
      {error && <p className="error">{error}</p>}
      <button disabled={locked || !name || (!recording && !transcript)}>
        {(busy || running) && <span className="spinner" />}
        {busy ? "Uploading..." : running ? "Processing..." : isWorkshop ? "Analyse" : "Create MoM"}
      </button>
      {running && !busy && <p className="muted">A run is in progress. Select it in the list to follow its status.</p>}
    </form>
  );
}

function Section({ title, items }) {
  if (!Array.isArray(items) || !items.length || typeof items[0] !== "object") return null;
  const cols = Object.keys(items[0]);
  return (
    <section>
      <h3>
        {title} ({items.length})
      </h3>
      <div className="scroll">
        <table>
          <thead>
            <tr>
              {cols.map((c) => (
                <th key={c}>{c.replace(/_/g, " ")}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {items.map((row, i) => (
              <tr key={i}>
                {cols.map((c) => (
                  <td key={c}>{String(row[c] ?? "")}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

function Detail({ id, onClose }) {
  const [w, setW] = useState(null);
  const [analysis, setAnalysis] = useState(null);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0); // bump to retry

  useEffect(() => {
    let alive = true;
    let timer;
    const load = async () => {
      const wk = await getWorkshop(id);
      if (!alive) return;
      setW(wk);
      if (wk.status === "done") {
        const a = await getAnalysis(id).catch(() => null);
        if (alive) {
          setAnalysis(a);
          if (!a) setError("The analysis for this run could not be loaded.");
        }
      } else if (RUNNING.includes(wk.status)) {
        timer = setTimeout(() => load().catch((e) => alive && setError(e.message)), 2000);
      }
    };
    setW(null);
    setAnalysis(null);
    setError("");
    load().catch((e) => alive && setError(e.message || "Could not load this run"));
    return () => {
      alive = false;
      clearTimeout(timer);
    };
  }, [id, attempt]);

  useEffect(() => {
    const onKey = (e) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    <div className="overlay" onClick={onClose}>
      <div className="panel" onClick={(e) => e.stopPropagation()}>
        <div className="panel-head">
          <h2>
            {w ? w.name : "Loading..."} {w && <span className={`badge ${w.status}`}>{w.status}</span>}
          </h2>
          <button className="close" title="Close" onClick={onClose}>
            ×
          </button>
        </div>

        {!w && !error && <p><span className="spinner dark" /> Loading run details...</p>}
        {error && (
          <p className="error">
            {error}{" "}
            <button className="secondary" onClick={() => setAttempt((n) => n + 1)}>Retry</button>
          </p>
        )}
        {w && RUNNING.includes(w.status) && <p><span className="spinner dark" /> Working... this panel updates automatically.</p>}
        {w && w.status === "failed" && (
          <p className="error">
            This run failed, so there are no results.{w.error ? <><br /><strong>Reason:</strong> {w.error}</> : null}
          </p>
        )}
        {w && w.outputs.length > 0 && (
          <p className="downloads">
            {w.outputs.map((o) => (
              <a
                key={o.id}
                href="#"
                onClick={(e) => {
                  e.preventDefault();
                  downloadOutput(w.id, o.id, o.name).catch((err) => alert(err.message));
                }}
              >
                Download {o.name}
              </a>
            ))}
          </p>
        )}
        {analysis?.meeting_date && (
          <p className="muted">
            Meeting date: <strong>{analysis.meeting_date}</strong>
            {analysis.meeting_date_source ? ` (${analysis.meeting_date_source})` : ""}
          </p>
        )}
        {analysis?.summary && (
          <section>
            <h3>{analysis.summary.title}</h3>
            {Object.entries(analysis.summary).map(([k, v]) =>
              Array.isArray(v) && v.length ? (
                <div key={k}>
                  <h4>{k.replace(/_/g, " ")}</h4>
                  <ul className="plain">{v.map((item, i) => <li key={i}>{String(item)}</li>)}</ul>
                </div>
              ) : null
            )}
          </section>
        )}
        {analysis &&
          Object.entries(analysis).map(([k, v]) => <Section key={k} title={k.replace(/_/g, " ")} items={v} />)}
      </div>
    </div>
  );
}

export default function App() {
  const [ready, setReady] = useState(!authEnabled);
  const [account, setAccount] = useState(null);

  useEffect(() => {
    if (!authEnabled) return;
    msal
      .initialize()
      .then(() => msal.handleRedirectPromise())
      .then((r) => {
        const acc = r?.account || msal.getAllAccounts()[0] || null;
        if (acc) msal.setActiveAccount(acc);
        setAccount(acc);
        setReady(true);
      })
      .catch(() => setReady(true));
  }, []);

  if (!ready) return <div className="card">Signing in...</div>;
  if (authEnabled && !account) {
    return (
      <div className="card login">
        <h1>Workshop Analysis Agent</h1>
        <button onClick={signIn}>Sign in with Microsoft</button>
      </div>
    );
  }
  return <Main account={account} />;
}

function Logs() {
  const [open, setOpen] = useState(false);
  const [tab, setTab] = useState("activity");
  const [level, setLevel] = useState("");
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const load = useCallback(() => {
    setLoading(true);
    (tab === "activity" ? getLogs({ level }) : getLlmCalls())
      .then((d) => { setData(d); setError(""); })
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  }, [tab, level]);

  useEffect(() => {
    if (!open) return;
    setData(null);
    load();
    const t = setInterval(load, 10000);
    return () => clearInterval(t);
  }, [open, load]);

  const t = data?.totals;
  return (
    <div className="card">
      <div className="list-head">
        <h2>Activity log</h2>
        <button onClick={() => setOpen(!open)}>{open ? "Hide" : "Show"}</button>
      </div>
      {open && (
        <>
          <div className="log-bar">
            <button className={tab === "activity" ? "tab on" : "tab"} onClick={() => setTab("activity")}>Activity</button>
            <button className={tab === "llm" ? "tab on" : "tab"} onClick={() => setTab("llm")}>AI calls</button>
            {tab === "activity" && (
              <select value={level} onChange={(e) => setLevel(e.target.value)}>
                <option value="">All levels</option>
                <option value="INFO">INFO</option>
                <option value="ERROR">ERROR</option>
              </select>
            )}
            <button onClick={load} disabled={loading}>{loading ? "Loading..." : "Refresh"}</button>
            {data?.table && <small className="muted">Table {data.table}</small>}
          </div>
          {error && <p className="error">{error}</p>}
          {data && !data.enabled && <p className="muted">{data.detail}</p>}
          {t && (
            <p className="muted">
              {t.calls} calls · {t.input_tokens.toLocaleString()} in / {t.output_tokens.toLocaleString()} out tokens · {t.errors} errors
            </p>
          )}
          {data?.enabled && tab === "activity" && (
            <div className="log-scroll">
              <table className="log-table">
                <thead><tr><th>Time (UTC)</th><th>User</th><th>Level</th><th>Step</th><th>Message</th></tr></thead>
                <tbody>
                  {data.rows.map((r) => (
                    <tr key={r.id} className={r.level === "ERROR" ? "err" : ""}>
                      <td>{r.timestamp}</td>
                      <td>{r.user}</td>
                      <td><span className={`badge ${r.level === "ERROR" ? "failed" : "done"}`}>{r.level}</span></td>
                      <td>{r.step}</td>
                      <td>
                        {r.message}
                        {r.details && (
                          <details><summary>Details</summary><pre>{r.details}</pre></details>
                        )}
                      </td>
                    </tr>
                  ))}
                  {!data.rows.length && <tr><td colSpan="5" className="muted">No log entries yet</td></tr>}
                </tbody>
              </table>
            </div>
          )}
          {data?.enabled && tab === "llm" && (
            <div className="log-scroll">
              <table className="log-table">
                <thead><tr><th>Time (UTC)</th><th>Status</th><th>Model</th><th>In</th><th>Out</th><th>Cache read</th><th>Weighted</th><th>Duration</th><th>Error</th></tr></thead>
                <tbody>
                  {data.rows.map((r) => (
                    <tr key={r.call_key} className={r.status >= 400 ? "err" : ""}>
                      <td>{r.called_at}</td>
                      <td>{r.status}</td>
                      <td>{r.model_family}</td>
                      <td>{r.input_tokens}</td>
                      <td>{r.output_tokens}</td>
                      <td>{r.cache_read_tokens}</td>
                      <td>{r.weighted_tokens}</td>
                      <td>{(r.duration_ms / 1000).toFixed(1)} s</td>
                      <td>{r.error_type}</td>
                    </tr>
                  ))}
                  {!data.rows.length && <tr><td colSpan="9" className="muted">No AI calls yet</td></tr>}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}
    </div>
  );
}

function Main({ account }) {
  const [claude, setClaude] = useState(null);
  const [workshops, setWorkshops] = useState([]);
  const [selected, setSelected] = useState(null);
  const [mode, setMode] = useState(null);
  const [clearing, setClearing] = useState(false);

  const refresh = useCallback(() => listWorkshops().then(setWorkshops).catch(() => {}), []);

  useEffect(() => {
    if (!claude) return;
    refresh();
    const t = setInterval(refresh, 3000);
    return () => clearInterval(t);
  }, [claude, refresh]);

  if (!claude) return <ClaudeGate onReady={setClaude} />;

  // Show only the runs of the selected type; with no type chosen yet, show everything.
  const visible = mode ? workshops.filter((w) => w.mode === mode) : workshops;
  const deletable = workshops.filter((w) => ["done", "failed"].includes(w.status)); // all types; never touch running ones

  const clearAll = async () => {
    const failed = deletable.filter((w) => w.status === "failed").length;
    const done = deletable.length - failed;
    if (!confirm(`Delete ${done} successful and ${failed} failed runs (all types)? This also removes their generated files and cannot be undone.`)) return;
    setClearing(true);
    const results = await Promise.allSettled(deletable.map((w) => deleteWorkshop(w.id)));
    setClearing(false);
    if (deletable.some((w) => w.id === selected)) setSelected(null);
    await refresh();
    const errors = results.filter((r) => r.status === "rejected").length;
    if (errors) alert(`${errors} run(s) could not be deleted.`);
  };

  return (
    <div className="page">
      <header>
        <h1>Workshop Analysis Agent</h1>
        <span className="user">
          {claude.detail}
          {account && (
            <>
              {" · "}
              {account.name || account.username} <button onClick={signOut}>Sign out</button>
            </>
          )}
        </span>
      </header>

      {mode ? (
        <NewWorkshop key={mode} mode={mode} running={workshops.some((w) => RUNNING.includes(w.status))} onStarted={refresh} onChangeMode={setMode} />
      ) : (
        <ModePicker onPick={setMode} />
      )}

      <div className="card">
        <div className="list-head">
          <h2>Previous runs{mode ? ` - ${MODES[mode].label}` : ""}</h2>
          <button className="danger" disabled={!deletable.length || clearing} onClick={clearAll}>
            {clearing ? "Deleting..." : `Clear all (${deletable.length})`}
          </button>
        </div>
        <ul>
          {visible.map((x) => (
            <li key={x.id} className={x.id === selected ? "active" : ""} onClick={() => setSelected(x.id)}>
              <span className="name">
                {x.name}
                <small className="muted">{MODES[x.mode]?.label} · {x.created_at.slice(0, 16).replace("T", " ")}</small>
              </span>
              <span className="row-end">
                <span className={`badge ${x.status}`}>{x.status}</span>
                {["done", "failed"].includes(x.status) && (
                  <button
                    className="del"
                    title="Delete"
                    onClick={(e) => {
                      e.stopPropagation();
                      if (!confirm(`Delete "${x.name}"?`)) return;
                      deleteWorkshop(x.id)
                        .then(() => { if (selected === x.id) setSelected(null); refresh(); })
                        .catch((err) => alert(err.message));
                    }}
                  >
                    x
                  </button>
                )}
              </span>
            </li>
          ))}
          {!visible.length && <li className="muted">None yet</li>}
        </ul>
      </div>

      <Logs />

      {selected && <Detail id={selected} onClose={() => setSelected(null)} />}
    </div>
  );
}
