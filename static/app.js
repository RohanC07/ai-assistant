const $ = (id) => document.getElementById(id);
const log = $("log"), form = $("form"), input = $("input"), send = $("send");
let conversationId = crypto.randomUUID();
let controller = null;

function element(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function link(url, text) {
  const node = element("a", "", text);
  node.href = url;
  node.target = "_blank";
  node.rel = "noopener noreferrer";
  return node;
}

// Markdown is built from DOM nodes, never innerHTML, so replies can't inject HTML.
function inline(parent, text) {
  const pattern = /`([^`\n]+)`|\*\*([^\n]+?)\*\*|\[([^\]\n]+)\]\((https?:\/\/[^\s)]+)\)/g;
  let last = 0;
  for (const match of text.matchAll(pattern)) {
    parent.append(text.slice(last, match.index));
    if (match[1]) parent.append(element("code", "", match[1]));
    else if (match[2]) parent.append(element("strong", "", match[2]));
    else parent.append(link(match[4], match[3]));
    last = match.index + match[0].length;
  }
  parent.append(text.slice(last));
}

function render(target, source) {
  target.replaceChildren();
  let paragraph = [], list = null, code = null;
  const flush = () => {
    if (paragraph.length) {
      const node = element("p");
      inline(node, paragraph.join("\n"));
      target.append(node);
    }
    paragraph = [];
  };
  for (const line of source.split("\n")) {
    if (/^\s*```/.test(line)) {
      flush();
      list = null;
      if (code) code = null;
      else {
        code = element("code");
        const pre = element("pre");
        pre.append(code);
        target.append(pre);
      }
      continue;
    }
    if (code) { code.append(line + "\n"); continue; }
    const heading = line.match(/^#{1,6}\s+(.*)/);
    const item = line.match(/^\s*(?:[-*]|(\d+)\.)\s+(.*)/);
    if (heading) {
      flush();
      list = null;
      const node = element("h3");
      inline(node, heading[1]);
      target.append(node);
    } else if (item) {
      flush();
      const tag = item[1] ? "OL" : "UL";
      if (list?.tagName !== tag) {
        list = element(tag);
        if (item[1]) list.start = Number(item[1]);
        target.append(list);
      }
      const node = element("li");
      inline(node, item[2]);
      list.append(node);
    } else if (!line.trim()) flush();
    else { list = null; paragraph.push(line); }
  }
  flush();
}

function keepAtBottom(change) {
  const atBottom = log.scrollHeight - log.scrollTop - log.clientHeight < 60;
  change();
  if (atBottom) log.scrollTop = log.scrollHeight;
}

async function readEvents(response, handle) {
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) return;
    buffer += value;
    const lines = buffer.split("\n");
    buffer = lines.pop();
    lines.filter(Boolean).forEach((line) => handle(JSON.parse(line)));
  }
}

async function ask(text) {
  $("empty")?.remove();
  log.append(element("div", "message user", text));
  const reply = element("div", "message");
  const body = element("div");
  const status = element("p", "status", "Thinking…");
  reply.append(body, status);
  log.append(reply);
  log.scrollTop = log.scrollHeight;

  const current = controller = new AbortController();
  send.textContent = "Stop";
  let answer = "", finished = false;
  const fail = (message) => {
    finished = true;
    status.className = "error";
    status.textContent = `${message} This exchange won't be remembered.`;
  };

  try {
    const response = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message: text, conversation_id: conversationId }),
      signal: current.signal,
    });
    if (!response.ok) throw new Error();
    await readEvents(response, (event) => keepAtBottom(() => {
      if (event.type === "text") {
        answer += event.text;
        render(body, answer);
        status.textContent = "";
      } else if (event.type === "status") {
        status.textContent = event.text;
        if (answer) answer += "\n\n";
      } else if (event.type === "sources") {
        const sources = element("div", "sources", "Sources");
        event.items.filter((s) => /^https?:\/\//.test(s.url)).forEach((s) => sources.append(link(s.url, s.title)));
        reply.append(sources);
      } else if (event.type === "error") fail(event.text);
      else if (event.type === "done") {
        finished = true;
        if (event.truncated) status.textContent = "Reply reached the length limit.";
        else status.remove();
      }
    }));
    if (!finished) fail("The connection closed early.");
  } catch {
    fail(current.signal.aborted ? "Stopped." : "Couldn't reach the assistant's server.");
  } finally {
    if (controller === current) {
      controller = null;
      send.textContent = "Send";
      input.focus();
    }
  }
}

function resize() {
  input.style.height = "auto";
  input.style.height = `${input.scrollHeight + 2}px`;
}

form.addEventListener("submit", (event) => {
  event.preventDefault();
  if (controller) return controller.abort();
  const text = input.value.trim();
  if (!text) return;
  input.value = "";
  resize();
  ask(text);
});

input.addEventListener("input", resize);
input.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    if (!controller) form.requestSubmit();
  }
});

$("new").addEventListener("click", () => {
  controller?.abort();
  controller = null;
  send.textContent = "Send";
  conversationId = crypto.randomUUID();
  log.replaceChildren(Object.assign(element("p", "", "What can I help you with?"), { id: "empty" }));
  input.focus();
});
