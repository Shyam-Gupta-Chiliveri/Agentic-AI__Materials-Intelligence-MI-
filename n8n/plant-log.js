/* Right-hand execution log for the plant workflow. Does not change the canvas. */
(() => {
  "use strict";
  const ID = "R7fSNgQ3B5dU5mWd";
  const ORDER = [
    "Build", "Build order", "Axle tests", "EDA", "HV10 model", "SEM images", "U-Net", "Microscope",
    "Textbooks", "Passages", "Standards library", "Knowledge graph", "Case team", "Critic",
    "SAP plan", "Release gate", "Quality build", "Heat routes", "WI-HT gate", "Cortex build",
    "SAST", "Security build", "Prometheus", "Plant board"
  ];
  const EXPLAIN = {
    "Build": "Start of the build. This is not a question.",
    "Build order": "Axle tests, the microscope, and the textbooks become the three live sites. Prometheus watches those three. The plant board is last.",
    "Axle tests": "385,000 HV10 and bending tests on 4Cr13 axle steel. The hardness reading starts from this table.",
    "EDA": "First study of that table: chemistry, heat treatment, mean HV10, and the ductile and brittle shares.",
    "HV10 model": "The public desk uses mean HV10 only. Ductile percent is a straight line of hardness. Brittle percent is 100 minus ductile. The notebook model also needs bending force.",
    "SEM images": "Fracture photos. A ductile surface shows dimples. A brittle surface shows cleavage.",
    "U-Net": "The network labels a fracture photo as dimple or cleavage.",
    "Microscope": "The live microscope site. The plant board watches this site.",
    "Textbooks": "48 PDF textbooks: ISO and DIN methods, metallography, and lab procedures.",
    "Passages": "Those books are cut into 3,713 passages. A question keeps a 22,000-character excerpt.",
    "Standards library": "The live standards desk searches those passages. ISO 6507 is Vickers HV10. ISO 6506 is Brinell. ISO 6508 is Rockwell.",
    "Knowledge graph": "The graph ties the motor shaft, the 4Cr13 axle, HV10, ISO 6507, ductile fracture, brittle fracture, and temper.",
    "Case team": "The live case desk: standards, the graph, the hardness reading, the microscope, and the motor twin, then a critic. A synthesizer writes the answer.",
    "Critic": "The critic runs last. It looks for a conflict between the hardness reading and the microscope, and it flags ISO 6508 used for a Vickers reading.",
    "SAP plan": "The quality copilot starts with a rule router over suppliers, lots, HV10, and intent.",
    "Release gate": "The release decision is code: usage decision A, no open Q-notification, and Cpk at least 1.33 over 30 days. The story is supplier V200, an HV10 drift, and a Q1 brittle fracture.",
    "Quality build": "Inspection lots, the trend, the supplier scorecard, and the procedure texts. A grounding critic rejects a number that was not in those facts.",
    "Heat routes": "The same 4Cr13 campaign as heat-treatment routes. V14, vacuum hardening at 230 C, is the series candidate in the warehouse notes. V6 as-quenched is hard and brittle.",
    "WI-HT gate": "WI-HT-4CR13 section 5 is a demo gate in code: 30 percent ductility, 600 HV10, under 5 percent low-ductility share. Those limits are for this demo, not an ISO clause.",
    "Cortex build": "The Cortex desk explains the gate from the warehouse notes. It does not override the gate. A suspended Snowflake account is a billing state.",
    "SAST": "The security desk uses the same shape on the open SAE J1939 CAN stack: Semgrep, builtin C checkers, CodeQL, AFL++, and a reviewer.",
    "Security build": "A critic keeps the findings and maps them to CWE. This desk is a separate plant from the steel.",
    "Prometheus": "Prometheus probes three public sites every 15 seconds: the case desk, the microscope, and the standards desk. The numbers are up or down and answer time, not model scores.",
    "Plant board": "Grafana is the last node. It is the wall display for those three sites. It does not read a question, and it is not the AI."
  };

  let timer = 0;
  let lastKey = "";

  const css = `
    #plant-exec-log {
      position: fixed; top: 56px; right: 0; bottom: 0; width: 340px; z-index: 25;
      background: #141414; border-left: 1px solid #2c2c2c; color: #e7eef6;
      font-family: "IBM Plex Sans", "Helvetica Neue", Helvetica, Arial, sans-serif;
      display: flex; flex-direction: column; padding: 14px 14px 18px;
      box-shadow: -8px 0 24px rgba(0,0,0,.25);
    }
    #plant-exec-log .kicker { margin: 0 0 8px; font-size: 11px; letter-spacing: .14em; text-transform: uppercase; color: #93a2b3; }
    #plant-exec-status { margin: 0 0 12px; font-size: 13px; color: #c5d0dc; }
    #plant-exec-list { list-style: none; margin: 0; padding: 0; overflow: auto; }
    #plant-exec-list li { margin: 0 0 10px; font-family: "IBM Plex Mono", ui-monospace, monospace; font-size: 12px; line-height: 1.45; color: #d7e6d4; }
    #plant-exec-list .t { color: #7f8c99; margin-right: 6px; }
    #plant-exec-list .tag { color: #8fd0ff; }
    #plant-exec-list li[data-kind="open"] .tag { color: #3dd68c; }
    #plant-exec-list li[data-kind="wait"] { color: #8b97a6; }
    #plant-exec-list li[data-kind="wait"] .tag { color: #c4a27a; }
    #plant-exec-list li[data-kind="closed"] { color: #e7b4b4; }
    #plant-exec-list li[data-kind="run"] .tag { color: #ffb06a; }
    .vue-flow__edge path:not(.plant-current):not(.plant-glow) {
      animation: none !important;
    }
    .plant-glow, .plant-current {
      fill: none;
      pointer-events: none;
      stroke-linecap: round;
    }
  `;

  const ON_WIRE = {
    "Build": "Start of the build",
    "Build order": "Seven build paths",
    "Axle tests": "385,000 HV10 tests",
    "EDA": "Chemistry and HV10",
    "HV10 model": "Ductile from hardness",
    "SEM images": "Fracture photos",
    "U-Net": "Dimple or cleavage",
    "Microscope": "Live microscope",
    "Textbooks": "48 textbooks",
    "Passages": "Standards passages",
    "Standards library": "ISO and DIN",
    "Knowledge graph": "4Cr13 facts",
    "Case team": "Case desk",
    "Critic": "Checks the case",
    "SAP plan": "Quality plan",
    "Release gate": "Release check",
    "Quality build": "SAP quality site",
    "Heat routes": "V14 and V6 routes",
    "WI-HT gate": "Heat-treatment gate",
    "Cortex build": "Cortex site",
    "SAST": "J1939 checks",
    "Security build": "Security site",
    "Prometheus": "Watches three sites",
    "Plant board": "Grafana board",
    "Question": "One question",
    "Router": "Which desks open",
    "Materials platform": "Plant board",
    "Standards call": "Search the textbooks",
    "Standards desk": "Standards answer",
    "Case desk": "Case answer",
    "Axle desk": "Hardness reading",
    "Quality call": "Ask SAP quality",
    "SAP quality": "Quality answer",
    "Cortex call": "Ask heat routes",
    "Snowflake Cortex": "Route answer",
    "Security toolchain": "Security answer",
    "Team note": "Joined answer",
    "Reply": "Shown on the form"
  };

  function onPlant() { return location.pathname.indexOf("/workflow/" + ID) !== -1; }

  function nodeNames() {
    const map = new Map();
    document.querySelectorAll(".vue-flow__node").forEach((node) => {
      const id = node.getAttribute("data-id");
      if (!id) return;
      const texts = [];
      node.querySelectorAll("div, span").forEach((el) => {
        if (el.childNodes.length === 1 && el.childNodes[0].nodeType === 3) texts.push(el.textContent.trim());
      });
      const name = texts.find((text) => ON_WIRE[text]);
      if (name) map.set(id, name);
    });
    return map;
  }

  function sourceOf(edge, names) {
    const id = edge.getAttribute("data-id") || "";
    let found = "";
    let length = 0;
    names.forEach((name, nodeId) => {
      if (id.indexOf(nodeId) === 0 && nodeId.length > length) {
        found = name;
        length = nodeId.length;
      }
    });
    return found;
  }

  function writeWires() {
    const canvas = document.querySelector(".vue-flow");
    if (!canvas) return;
    const names = nodeNames();
    const edges = [...canvas.querySelectorAll(".vue-flow__edge")];
    const phraseFor = (edge) => ON_WIRE[sourceOf(edge, names)] || "";
    const apply = (root, phrase) => {
      if (!phrase) return;
      const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
      let text;
      while ((text = walker.nextNode())) {
        if (/^\s*\d+\s+items?\s*$/i.test(text.nodeValue || "")) text.nodeValue = " " + phrase + " ";
      }
    };
    edges.forEach((edge) => apply(edge, phraseFor(edge)));
    canvas.querySelectorAll(".vue-flow__edge-label, .vue-flow__edge-labels").forEach((label) => {
      if (!/^\s*\d+\s+items?\s*$/i.test(label.textContent || "")) return;
      const spot = label.getBoundingClientRect();
      const point = { x: spot.left + spot.width / 2, y: spot.top + spot.height / 2 };
      let best = null;
      let bestDistance = Infinity;
      edges.forEach((edge) => {
        const path = edge.querySelector("path");
        if (!path) return;
        const box = path.getBoundingClientRect();
        const distance = Math.hypot(point.x - (box.left + box.width / 2), point.y - (box.top + box.height / 2));
        if (distance < bestDistance) {
          bestDistance = distance;
          best = edge;
        }
      });
      if (best) apply(label, phraseFor(best));
    });
  }
  function esc(value) {
    return String(value ?? "").replace(/[&<>"]/g, (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", "\"": "&quot;" }[ch]));
  }

  function panel() {
    let el = document.getElementById("plant-exec-log");
    if (el) return el;
    const style = document.createElement("style");
    style.textContent = css;
    document.head.appendChild(style);
    el = document.createElement("aside");
    el.id = "plant-exec-log";
    el.setAttribute("aria-label", "Execution log");
    el.innerHTML = '<p class="kicker">Execution log</p><p id="plant-exec-status">Click Execute workflow. Every step is explained here.</p><ol id="plant-exec-list"></ol>';
    document.body.appendChild(el);
    return el;
  }
  function clearPanel() {
    const el = document.getElementById("plant-exec-log");
    if (el) el.remove();
  }

  function unflatten(input) {
    if (!Array.isArray(input) || !input.length || !input[0] || typeof input[0] !== "object") return input;
    const box = input.map((item) => Array.isArray(item) ? item.slice() : (item && typeof item === "object" ? Object.assign({}, item) : item));
    const pointer = (value) => (typeof value === "string" && /^\d+$/.test(value) && Number(value) < box.length) ? box[Number(value)] : value;
    box.forEach((item) => {
      if (!item || typeof item !== "object") return;
      if (Array.isArray(item)) {
        for (let i = 0; i < item.length; i += 1) item[i] = pointer(item[i]);
      } else {
        Object.keys(item).forEach((key) => { item[key] = pointer(item[key]); });
      }
    });
    return box[0];
  }

  function unwrap(body) {
    if (body && body.status && body.id !== undefined) return body;
    if (body && body.data && body.data.status && body.data.id !== undefined) return body.data;
    return body;
  }

  async function rest(path) {
    const response = await fetch("/rest" + path, {
      credentials: "include",
      headers: { "browser-id": localStorage.getItem("n8n-browserId") || "", accept: "application/json" }
    });
    if (!response.ok) throw new Error(String(response.status));
    return unwrap(await response.json());
  }

  function executionIdFromPath() {
    const match = location.pathname.match(/\/executions\/(\d+)/);
    return match ? match[1] : "";
  }

  function rowsOf(body) {
    if (!body) return [];
    if (Array.isArray(body)) return body;
    if (Array.isArray(body.results)) return body.results;
    const inner = body.data;
    if (Array.isArray(inner)) return inner;
    if (inner && Array.isArray(inner.results)) return inner.results;
    return [];
  }

  async function latestId() {
    const filter = encodeURIComponent(JSON.stringify({ workflowId: ID }));
    let rows = rowsOf(await rest("/executions?limit=8&filter=" + filter));
    if (!rows.length) rows = rowsOf(await rest("/executions?limit=20")).filter((row) => String(row.workflowId) === ID);
    const live = rows.find((row) => row.status === "running" || row.status === "new");
    const row = live || rows[0];
    return row ? String(row.id) : "";
  }

  function tasksOf(execution) {
    const runData = execution && execution.data && execution.data.resultData && execution.data.resultData.runData;
    const map = {};
    if (!runData) return map;
    Object.keys(runData).forEach((name) => {
      const tasks = runData[name] || [];
      if (tasks.length) map[name] = tasks[tasks.length - 1];
    });
    return map;
  }

  const seenAt = {};
  let runMark = "";

  function nodeTitle(node) {
    const lines = (node.innerText || "").split("\n").map((line) => line.trim()).filter(Boolean);
    return lines.find((line) => EXPLAIN[line] || ON_WIRE[line]) || "";
  }

  function nodeState(node) {
    if (node.querySelector('[data-test-id="canvas-node-status-success"]')) return "success";
    if (node.querySelector('[data-test-id*="error"], [data-test-id*="status-error"]')) return "error";
    const classes = [node.className].concat([...node.querySelectorAll("[class]")].slice(0, 40).map((el) => String(el.className))).join(" ");
    if (/running|spinner/i.test(classes) && !/status-success/i.test(node.innerHTML)) return "running";
    return "";
  }

  function canvasSteps() {
    const steps = {};
    document.querySelectorAll(".vue-flow__node").forEach((node) => {
      const name = nodeTitle(node);
      const state = name && nodeState(node);
      if (!name || !state) return;
      if (!seenAt[name]) seenAt[name] = Date.now();
      steps[name] = state;
    });
    return steps;
  }

  function render(execution, canvas) {
    const statusEl = document.getElementById("plant-exec-status");
    const list = document.getElementById("plant-exec-list");
    if (!statusEl || !list) return;
    const tasks = tasksOf(execution);
    const started = Date.parse((execution && execution.startedAt) || "") || 0;
    const apiState = (execution && execution.status) || "";
    const canvasRunning = Object.keys(canvas).some((name) => canvas[name] === "running");
    const canvasDone = Object.keys(canvas).some((name) => canvas[name] === "success" || canvas[name] === "error");
    const state = canvasRunning ? "running" : (apiState || (canvasDone ? "success" : ""));
    if (!state) {
      statusEl.textContent = "Click Execute workflow. Every step is explained here.";
      if (lastKey !== "idle") {
        lastKey = "idle";
        list.replaceChildren();
      }
      return;
    }
    const mark = (execution && execution.id) || "canvas";
    if (mark !== runMark && (state === "running" || state === "new")) {
      runMark = String(mark);
      Object.keys(seenAt).forEach((name) => delete seenAt[name]);
    }
    const names = [];
    ORDER.forEach((name) => {
      if (tasks[name] || canvas[name] || state === "running" || state === "new") names.push(name);
    });
    Object.keys(tasks).concat(Object.keys(canvas)).forEach((name) => {
      if (names.indexOf(name) === -1) names.push(name);
    });
    const doneCount = names.filter((name) => {
      const task = tasks[name];
      return canvas[name] === "success" || (task && task.executionStatus && task.executionStatus !== "running" && task.executionStatus !== "error");
    }).length;
    const words = { running: "Running", success: "Succeeded", error: "Failed", waiting: "Waiting", canceled: "Stopped", crashed: "Failed", new: "Starting" };
    statusEl.textContent = (words[state] || state) + " · " + doneCount + " of " + ORDER.length + " steps";
    const key = state + ":" + names.map((name) => name + ":" + (canvas[name] || (tasks[name] && tasks[name].executionStatus) || "wait")).join("|");
    if (key === lastKey) return;
    lastKey = key;
    const firstSeen = Math.min.apply(null, Object.values(seenAt).concat([Date.now()]));
    list.replaceChildren();
    names.forEach((name) => {
      const task = tasks[name];
      const canvasState = canvas[name] || "";
      const failed = canvasState === "error" || (task && task.executionStatus === "error");
      const running = !failed && (canvasState === "running" || (task && (!task.executionStatus || task.executionStatus === "running")));
      const done = !failed && !running && (canvasState === "success" || (task && task.executionStatus && task.executionStatus !== "running"));
      if (!done && !failed && !running && state !== "running" && state !== "new") return;
      const item = document.createElement("li");
      const fromTask = task && started && task.startTime ? (task.startTime - started) / 1000 : null;
      const fromCanvas = seenAt[name] ? (seenAt[name] - firstSeen) / 1000 : null;
      const seconds = fromTask !== null ? fromTask.toFixed(1) : (fromCanvas !== null ? fromCanvas.toFixed(1) : "—");
      item.dataset.kind = failed ? "closed" : running ? "run" : done ? "open" : "wait";
      const word = failed ? "not available" : running ? "running" : done ? "available" : "waiting";
      const text = EXPLAIN[name] || ON_WIRE[name] || "";
      item.innerHTML = '<span class="t">' + seconds + 's</span><span class="tag">[' + esc(name) + ']</span> ' + esc(word) + (text ? " · " + esc(text) : "");
      list.appendChild(item);
    });
    const current = list.querySelector('[data-kind="run"]') || list.lastElementChild;
    if (current && current.scrollIntoView) current.scrollIntoView({ block: "nearest" });
  }

  async function tick() {
    window.clearTimeout(timer);
    if (!onPlant()) {
      clearPanel();
      lastKey = "";
      timer = window.setTimeout(tick, 1000);
      return;
    }
    panel();
    writeWires();
    let live = false;
    try {
      const canvas = canvasSteps();
      const canvasLive = Object.keys(canvas).some((name) => canvas[name] === "running");
      let execution = null;
      const id = executionIdFromPath() || await latestId();
      if (id) {
        execution = await rest("/executions/" + encodeURIComponent(id) + "?includeData=true");
        if (execution && Array.isArray(execution.data)) execution.data = unflatten(execution.data);
        else if (execution && typeof execution.data === "string") {
          try { execution.data = unflatten(JSON.parse(execution.data)); } catch (error) { /* keep the original */ }
        }
      }
      render(execution, canvas);
      live = canvasLive || (execution && (execution.status === "running" || execution.status === "new" || execution.status === "waiting"));
      if (live && execution) {
        const mark = String(execution.id) + ":run";
        if (mark !== armedRun) {
          armedRun = mark;
          resetCurrents();
        }
      }
    } catch (error) {
      try { render(null, canvasSteps()); } catch (ignore) { /* keep the last lines */ }
    }
    timer = window.setTimeout(tick, live ? 400 : 800);
  }

  function fasterRings() {
    if (!onPlant()) return;
    document.querySelectorAll(".vue-flow__node").forEach((node) => {
      node.querySelectorAll("svg, span, div").forEach((el) => {
        const name = getComputedStyle(el).animationName || "";
        if (name !== "none" && /spin|rotat/i.test(name)) el.style.animationDuration = "0.75s";
      });
    });
  }

  const currents = new Map();
  let armedRun = "";

  function resetCurrents() {
    document.querySelectorAll(".plant-current, .plant-glow").forEach((el) => el.remove());
    currents.clear();
  }

  function arrowPath(edge) {
    const paths = [...edge.querySelectorAll("path")].filter((path) => {
      const d = path.getAttribute("d") || "";
      return d.indexOf("M") === 0 && !path.classList.contains("plant-current") && !path.classList.contains("plant-glow");
    });
    paths.sort((a, b) => (b.getTotalLength() || 0) - (a.getTotalLength() || 0));
    return paths[0] || null;
  }

  function paint(edge, path, state, now) {
    const d = path.getAttribute("d") || "";
    let halo = edge.querySelector(".plant-glow");
    let core = edge.querySelector(".plant-current");
    if (!halo || !core) {
      const parent = path.parentNode;
      halo = document.createElementNS("http://www.w3.org/2000/svg", "path");
      core = document.createElementNS("http://www.w3.org/2000/svg", "path");
      halo.setAttribute("class", "plant-glow");
      core.setAttribute("class", "plant-current");
      parent.appendChild(halo);
      parent.appendChild(core);
    }
    if (core.getAttribute("d") !== d) {
      halo.setAttribute("d", d);
      core.setAttribute("d", d);
      state.length = core.getTotalLength() || 1;
    }
    const length = state.length || 1;
    const moved = Math.max(0, (now - state.born) / 1000) * 16;
    const offset = String(length - Math.min(moved, length));
    halo.style.setProperty("stroke", "#ffb15a", "important");
    halo.style.setProperty("stroke-width", "14px", "important");
    halo.style.setProperty("opacity", "0.55", "important");
    halo.style.setProperty("filter", "drop-shadow(0 0 8px #ff8a1e)", "important");
    core.style.setProperty("stroke", "#ff6a00", "important");
    core.style.setProperty("stroke-width", "5px", "important");
    core.style.setProperty("filter", "drop-shadow(0 0 4px #ffe0b0)", "important");
    [halo, core].forEach((el, index) => {
      el.style.setProperty("fill", "none", "important");
      el.style.setProperty("stroke-linecap", "round", "important");
      el.style.setProperty("stroke-dasharray", (index === 0 ? "52 " : "20 ") + length, "important");
      el.style.setProperty("stroke-dashoffset", offset, "important");
    });
    if (moved >= length + 10) {
      halo.remove();
      core.remove();
      state.done = true;
    }
  }

  function flowCurrent(now) {
    if (!onPlant()) {
      resetCurrents();
      requestAnimationFrame(flowCurrent);
      return;
    }
    document.querySelectorAll('[data-test-id="edge"]').forEach((edge) => {
      const color = edge.style.getPropertyValue("--canvas-edge--color") || "";
      if (color.indexOf("success") === -1) return;
      const key = (edge.getAttribute("data-source-node-name") || "") + ">" + (edge.getAttribute("data-target-node-name") || "");
      if (!key || key === ">") return;
      let state = currents.get(key);
      if (!state) {
        state = { born: now, length: 0, done: false };
        currents.set(key, state);
      }
      if (state.done) return;
      const path = arrowPath(edge);
      if (!path) return;
      paint(edge, path, state, now);
    });
    requestAnimationFrame(flowCurrent);
  }

  tick();
  requestAnimationFrame(flowCurrent);
  window.setInterval(fasterRings, 700);
})();
