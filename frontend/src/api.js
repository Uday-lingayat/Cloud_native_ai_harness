async function request(path, options) {
  const response = await fetch(`/api${path}`, options);
  if (!response.ok) {
    throw new Error(`The API returned HTTP ${response.status}.`);
  }
  return response.json();
}

export function listTasks(signal) {
  return request("/tasks", { signal });
}

export function getTask(id, signal) {
  return request(`/tasks/${encodeURIComponent(id)}`, { signal });
}

export function getEvents(id, signal) {
  return request(`/tasks/${encodeURIComponent(id)}/events`, { signal });
}

export function createTask(repo, prompt) {
  return request("/tasks", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ repo_url: repo, prompt: prompt.trim() }),
  });
}
