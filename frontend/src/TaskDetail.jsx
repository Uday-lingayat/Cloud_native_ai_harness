import React, { useEffect, useLayoutEffect, useRef, useState } from "react";
import { getEvents, getTask } from "./api.js";
import { ansiRuns } from "./ansi.js";

function useTaskStream(id) {
  const [task, setTask] = useState(null);
  const [events, setEvents] = useState([]);
  const [error, setError] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    let source, timer, cursor = 0, pending = [];
    function flush() {
      const batch = pending;
      pending = [];
      timer = undefined;
      if (batch.length) setEvents(previous => previous.concat(batch));
    }
    async function connect() {
      const detail = await getTask(id, controller.signal);
      const history = await getEvents(id, controller.signal);
      if (controller.signal.aborted) return;
      setTask(detail);
      setEvents(history);
      cursor = history.at(-1)?.seq ?? 0;
      if (detail.finished_at || history.some(e => e.type === "done" || e.data.status === "cancelled")) return;
      source = new EventSource(`/api/tasks/${id}/stream?after_seq=${cursor}`);
      source.onopen = () => setError("");
      source.onerror = () => setError("Connection interrupted. Reconnecting…");
      source.onmessage = ({ data }) => {
        const event = JSON.parse(data);
        if (event.task_id !== id || event.seq <= cursor) return;
        cursor = event.seq;
        pending.push(event);
        if (timer === undefined) timer = setTimeout(flush, 100);
        if (event.type === "done" || event.data.status === "cancelled") source.close();
      };
    }
    connect().catch(err => {
      if (!controller.signal.aborted) setError(`Could not load task. ${err.message}`);
    });
    return () => {
      controller.abort();
      source?.close();
      clearTimeout(timer);
    };
  }, [id]);
  return { task, events, error };
}

function Pane({ title, count, children, className = "" }) {
  const scroll = useRef(null);
  const following = useRef(true);
  useLayoutEffect(() => {
    if (following.current) scroll.current.scrollTop = scroll.current.scrollHeight;
  }, [count]);
  return <section className={`panel detail-pane ${className}`}>
    <div className="section-head"><h2>{title}</h2></div>
    <div className="pane-scroll" ref={scroll} tabIndex={0} aria-label={title}
      onScroll={({ currentTarget: el }) => {
        following.current = el.scrollHeight - el.clientHeight - el.scrollTop <= 4;
      }}>{children}</div>
  </section>;
}

function traceText({ type, data }) {
  switch (type) {
    case "status_change": case "done": return data.status;
    case "started": return `${data.provider} · ${data.model}`;
    case "model_response": return `${data.model} · ${data.input_tokens ?? "?"} input / ${data.output_tokens ?? "?"} output tokens`;
    case "reasoning": return data.text;
    case "tool_call": return data.name;
    case "tool_result": return data.output;
    case "test_summary": return `${data.stage} · ${data.passed} passed, ${data.failed} failed`;
    case "agent_stopped": return data.reason;
    case "error": return data.message;
    default: return JSON.stringify(data);
  }
}

export function TaskDetail({ id }) {
  const { task, events, error } = useTaskStream(id);
  const status = events.findLast(e => ["status_change", "done"].includes(e.type))?.data.status ?? task?.status;
  const trace = events.filter(e => !["terminal_output", "file_changed"].includes(e.type));
  const output = events.filter(e => e.type === "terminal_output");
  const patch = events.findLast(e => e.type === "file_changed")?.data.patch ?? task?.patch;
  return <main>
    <a className="back" href="#/">← All tasks</a>
    <div className="detail-heading"><h1>Task detail</h1>{status && <span className={`status ${status}`}>{status}</span>}</div>
    {error && <p role="alert">{error}</p>}
    {!task ? !error && <p>Loading task…</p> : <>
      <p className="detail-meta"><code>{task.repo_url}</code> · <small title={id}>#{id.slice(0, 8)}</small></p>
      <p className="detail-prompt">{task.prompt}</p>
      <div className="detail-grid">
        <Pane title="Trace" count={trace.length} className="trace">
          {trace.map(event => <article key={event.seq} data-seq={event.seq}>
            <small>#{event.seq} · {event.type.replaceAll("_", " ")}</small>
            <pre>{traceText(event)}</pre>
          </article>)}
        </Pane>
        <Pane title="Terminal" count={output.length} className="terminal">
          {!output.length && <p>Waiting for command output…</p>}
          {output.map(({ seq, data }) => <article key={seq} data-seq={seq}>
            <small>{data.stage ?? data.id} · exit {data.exit_code}{data.truncated && " · truncated"}</small>
            <pre>{ansiRuns(data.output ?? "").map((run, i) => <span key={i} style={run.style}>{run.text}</span>)}</pre>
          </article>)}
        </Pane>
        <Pane title="Diff" count={patch} className="diff">
          {patch ? <pre>{patch.trimEnd().split("\n").map((line, i) =>
            <span key={i} className={line.startsWith("+") ? "add" : line.startsWith("-") ? "remove" : ""}>{line}{"\n"}</span>)}</pre>
            : <p>No patch recorded.</p>}
        </Pane>
      </div>
    </>}
  </main>;
}
