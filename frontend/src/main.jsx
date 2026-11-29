import React, { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { createTask, listTasks } from "./api.js";
import { TaskDetail } from "./TaskDetail.jsx";
import "./style.css";

const inventoryRepo = "demo_repos/inventory_stream";
const repositories = {
  inventory_stream: "Inventory stream",
  buggy_calc: "Calculator",
  date_ranges: "Date ranges",
};

function RepoIcon({ name }) {
  const glyph = { inventory_stream: "≋", buggy_calc: "±", date_ranges: "▦" };
  return <span aria-hidden="true" className={`repo-icon ${name}`}>{glyph[name] ?? "›"}</span>;
}
const inventoryPrompt = "Repair the SQLite inventory consumer so warehouse retries never double-count stock, gaps are detected, and interrupted batches roll back. Preserve the public API and tests.";

function NewTask({ onCreated }) {
  const [repo, setRepo] = useState(inventoryRepo);
  const [prompt, setPrompt] = useState(inventoryPrompt);
  const [sending, setSending] = useState(false);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");

  async function submit(event) {
    event.preventDefault();
    if (!prompt.trim() || sending) return;
    setSending(true);
    setNotice("");
    setError("");
    try {
      const task = await createTask(repo, prompt);
      setNotice(`Task ${task.id.slice(0, 8)} queued.`);
      setPrompt("");
      onCreated(task.id);
    } catch (err) {
      setError(`Could not confirm submission. Check the task list before retrying. ${err.message}`);
    } finally {
      setSending(false);
    }
  }

  return <section className="panel compose" id="new-task">
    <h2>New task</h2>
    <form onSubmit={submit}>
      <label htmlFor="repo">Repository</label>
      <select id="repo" value={repo} disabled={sending} onChange={e => {
        const next = e.target.value;
        setRepo(next);
        if (!prompt || prompt === inventoryPrompt) setPrompt(next === inventoryRepo ? inventoryPrompt : "");
      }}>
        <option value={inventoryRepo}>demo_repos/inventory_stream</option>
        <option>demo_repos/buggy_calc</option>
        <option>demo_repos/date_ranges</option>
      </select>
      <label htmlFor="prompt">Task prompt</label>
      <textarea id="prompt" required rows="5" value={prompt} disabled={sending}
        onChange={e => setPrompt(e.target.value)} placeholder="Describe the change you want the agent to make…" />
      <button disabled={sending || !prompt.trim()}>{sending ? "Submitting…" : "Submit task"} <span aria-hidden="true">↗</span></button>
      {notice && <p role="status">{notice}</p>}
      {error && <p role="alert">{error}</p>}
    </form>
  </section>;
}

function createdTime(value) {
  // SQLite CURRENT_TIMESTAMP is UTC and its serialized value can omit the offset.
  const date = new Date(/(Z|[+-]\d\d:\d\d)$/i.test(value) ? value : value + "Z");
  return date.toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
}

function TaskList({ repository, newTask }) {
  const [tasks, setTasks] = useState(null);
  const [error, setError] = useState("");
  const [filter, setFilter] = useState("All");
  const [search, setSearch] = useState("");
  useEffect(() => {
    if (newTask) document.getElementById("repo")?.focus();
  }, [newTask]);
  useEffect(() => {
    const controller = new AbortController();
    let timer;
    async function refresh() {
      try {
        const list = await listTasks(controller.signal);
        if (!controller.signal.aborted) {
          setTasks(list);
          setError("");
        }
      } catch (err) {
        if (!controller.signal.aborted) setError(`Task list unavailable. Retrying… ${err.message}`);
      } finally {
        if (!controller.signal.aborted) timer = setTimeout(refresh, 2000);
      }
    }
    refresh();
    return () => { controller.abort(); clearTimeout(timer); };
  }, []);

  const scoped = (tasks ?? []).filter(t => !repository || t.repo_url === `demo_repos/${repository}`);
  const groups = {
    All: scoped,
    Active: scoped.filter(t => ["queued", "starting", "running"].includes(t.status)),
    Succeeded: scoped.filter(t => t.status === "succeeded"),
    Failed: scoped.filter(t => t.status === "failed"),
  };
  const visible = groups[filter].filter(t =>
    [t.id, t.repo_url, t.prompt, t.status].join(" ").toLowerCase().includes(search.trim().toLowerCase()));
  return <>
    <main><div className="page-heading"><h1>{repositories[repository] ?? "Task runs"}</h1>
      <input className="search" type="search" aria-label="Search tasks" placeholder="Search tasks…" value={search} onChange={e => setSearch(e.target.value)} /></div>
      <div className="filters" aria-label="Filter by status">{Object.entries(groups).map(([label, rows]) =>
        <button key={label} aria-pressed={filter === label} onClick={() => setFilter(label)}>{label} <span>{rows.length}</span></button>)}</div>
      <div className="layout">
        <section className="panel history">
          <div className="section-head"><h2>Task history</h2>{tasks && <span className="count">{visible.length}</span>}</div>
          {error && <p role="alert">{error}</p>}
          {visible.length ? <ul>{visible.map(task =>
            <li key={task.id}>
              <div className="row"><RepoIcon name={task.repo_url.split("/").pop()} /><strong>{repositories[task.repo_url.split("/").pop()] ?? task.repo_url}</strong><span className={`status ${task.status}`}>{task.status}</span></div>
              <p className="task-prompt"><a href={`#/tasks/${task.id}`}>{task.prompt}</a></p>
              <small title={task.id}>#{task.id.slice(0, 8)} · {createdTime(task.created_at)}</small>
            </li>)}</ul> : !error && <div className="empty"><strong>{!tasks ? "Loading tasks…" : tasks.length ? "No matching tasks" : "No tasks yet"}</strong>
              {tasks?.length === 0 && <p>Submit a task to follow its progress here.</p>}</div>}
        </section>
        <NewTask onCreated={id => { window.location.hash = `/tasks/${id}`; }} />
      </div>
    </main>
  </>;
}

function App() {
  const [hash, setHash] = useState(window.location.hash);
  useEffect(() => {
    const change = () => setHash(window.location.hash);
    window.addEventListener("hashchange", change);
    return () => window.removeEventListener("hashchange", change);
  }, []);
  const id = hash.match(/^#\/tasks\/([a-f0-9]+)$/)?.[1];
  const repository = Object.keys(repositories).find(name => hash === `#/repos/${name}`);
  const newTask = hash === "#/new";
  return <div className="shell">
    <aside className="sidebar">
      <a href="#/" className="brand"><span className="mark" aria-hidden="true">✳</span>CodeHarness</a>
      <nav aria-label="Workspace"><p className="nav-label">Workspace</p>
        <a href="#/" aria-current={!repository && !newTask ? "page" : undefined}><span aria-hidden="true">▤</span>Task runs</a>
        <a href="#/new" aria-current={newTask ? "page" : undefined} onClick={() => document.getElementById("repo")?.focus()}><span aria-hidden="true">＋</span>New task</a>
        <div className="repo-nav"><p className="nav-label">Repositories</p>{Object.entries(repositories).map(([name, label]) =>
          <a key={name} href={`#/repos/${name}`} aria-current={repository === name ? "page" : undefined}><RepoIcon name={name} />{label}</a>)}</div>
      </nav>
    </aside>
    <div className="content"><header className="crumb"><a href="#/">Workspace</a><span>/</span>{id ? "Task detail" : newTask ? "New task" : repositories[repository] ?? "Task runs"}</header>
      {id ? <TaskDetail key={id} id={id} /> : <TaskList key={repository} repository={repository} newTask={newTask} />}</div>
  </div>;
}

createRoot(document.getElementById("root")).render(<App />);
