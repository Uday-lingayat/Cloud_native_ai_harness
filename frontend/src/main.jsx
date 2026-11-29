import React, { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { createTask, listTasks } from "./api.js";
import { TaskDetail } from "./TaskDetail.jsx";
import "./style.css";

const inventoryRepo = "demo_repos/inventory_stream";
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

  return <section className="panel compose">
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

function TaskList() {
  const [tasks, setTasks] = useState(null);
  const [error, setError] = useState("");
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

  return <>
    <main><h1>Tasks</h1>
      <div className="layout">
        <section className="panel history">
          <div className="section-head"><h2>Task history</h2>{tasks && <span className="count">{tasks.length}</span>}</div>
          {error && <p role="alert">{error}</p>}
          {tasks?.length ? <ul>{tasks.map(task =>
            <li key={task.id}>
              <div className="row"><code>{task.repo_url}</code><span className={`status ${task.status}`}>{task.status}</span></div>
              <p className="task-prompt"><a href={`#/tasks/${task.id}`}>{task.prompt}</a></p>
              <small title={task.id}>#{task.id.slice(0, 8)} · {createdTime(task.created_at)}</small>
            </li>)}</ul> : !error && <div className="empty"><strong>{tasks ? "No tasks yet" : "Loading tasks…"}</strong>
              {tasks && <p>Submit a task to follow its progress here.</p>}</div>}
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
  return <>
    <header><div className="bar"><strong className="brand"><span className="mark" aria-hidden="true">›_</span> CodeHarness</strong><span className="location">Workspace</span></div></header>
    {id ? <TaskDetail key={id} id={id} /> : <TaskList />}
  </>;
}

createRoot(document.getElementById("root")).render(<App />);
