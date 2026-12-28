/* MariaDB-KIT Local Practice Console Client */
(function () {
  "use strict";

  const state = {
    curriculum: [],
    currentLab: Number(localStorage.getItem("mariadb_kit_lab") || 1),
    labData: null,
    passed: new Set(),
    term: null,
    fitAddon: null,
    ws: null,
    fontSize: Number(localStorage.getItem("mariadb_kit_font") || 13),
    jobPollTimer: null,
    exIndex: 0,
    results: {},
  };

  const $ = (id) => document.getElementById(id);

  function esc(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  async function api(path, opts = {}) {
    const res = await fetch(path, opts);
    if (!res.ok) {
      let msg = `HTTP ${res.status}`;
      try {
        const j = await res.json();
        if (j.detail) msg = j.detail;
      } catch (_) {}
      throw new Error(msg);
    }
    return res.json();
  }

  // ---------- Terminal (xterm.js) ----------
  function initTerminal() {
    const term = new window.Terminal({
      cursorBlink: true,
      fontFamily: '"JetBrains Mono", "Cascadia Code", Consolas, monospace',
      fontSize: state.fontSize,
      lineHeight: 1.25,
      theme: {
        background: "#091627",
        foreground: "#E2EEF8",
        cursor: "#38BDF8",
        cursorAccent: "#091627",
        selectionBackground: "rgba(56, 189, 248, 0.28)",
        black: "#0F2537",
        red: "#F87171",
        green: "#34D399",
        yellow: "#FBBF24",
        blue: "#38BDF8",
        magenta: "#818CF8",
        cyan: "#2DD4BF",
        white: "#E2EEF8",
        brightBlack: "#476582",
        brightRed: "#FCA5A5",
        brightGreen: "#6EE7B7",
        brightYellow: "#FDE68A",
        brightBlue: "#7DD3FC",
        brightMagenta: "#A5B4FC",
        brightCyan: "#5EEAD4",
        brightWhite: "#FFFFFF",
      },
    });
    const fitAddon = new window.FitAddon.FitAddon();
    term.loadAddon(fitAddon);
    term.open($("terminal-container"));
    fitAddon.fit();

    term.onData((data) => {
      if (state.ws && state.ws.readyState === WebSocket.OPEN) {
        state.ws.send(data);
      }
    });

    const ro = new ResizeObserver(() => {
      fitTerminal();
    });
    ro.observe($("terminal-container"));

    state.term = term;
    state.fitAddon = fitAddon;
  }

  function fitTerminal() {
    if (!state.fitAddon || !state.term) return;
    try {
      state.fitAddon.fit();
      if (state.ws && state.ws.readyState === WebSocket.OPEN) {
        state.ws.send(JSON.stringify({ type: "resize", cols: state.term.cols, rows: state.term.rows }));
      }
    } catch (_) {}
  }

  function connectTerminal(labId) {
    if (state.ws) {
      try { state.ws.close(); } catch (_) {}
      state.ws = null;
    }
    if (!state.term) return;
    state.term.reset(); // do not mix the previous lab's output into this one

    const dot = $("term-dot");
    dot.className = "term-dot";
    $("term-path").textContent = `/workspace/answers/lab${String(labId).padStart(2, "0")}`;

    const proto = location.protocol === "https:" ? "wss:" : "ws:";
    const cols = state.term.cols || 110;
    const rows = state.term.rows || 28;
    const url = `${proto}//${location.host}/ws/terminal/${labId}?cols=${cols}&rows=${rows}`;

    const ws = new WebSocket(url);
    state.ws = ws;

    ws.onopen = () => {
      dot.className = "term-dot connected";
      fitTerminal();
      state.term.focus();
    };
    ws.onmessage = (ev) => {
      state.term.write(ev.data);
    };
    ws.onclose = () => {
      dot.className = "term-dot disconnected";
    };
    ws.onerror = () => {
      dot.className = "term-dot disconnected";
    };
  }

  function sendToTerminal(cmd) {
    if (!state.ws || state.ws.readyState !== WebSocket.OPEN) {
      connectTerminal(state.currentLab);
      setTimeout(() => {
        if (state.ws && state.ws.readyState === WebSocket.OPEN) {
          state.ws.send(cmd + "\n");
          state.term.focus();
        }
      }, 450);
      return;
    }
    state.ws.send(cmd + "\n");
    state.term.focus();
  }

  // ---------- Curriculum, Lab & Progress ----------
  async function loadCurriculumAndProgress() {
    const [curr, prog] = await Promise.all([api("/api/curriculum"), api("/api/progress")]);
    state.curriculum = Array.isArray(curr) ? curr : curr.labs || [];
    state.passed = new Set(prog.passed || []);
    if (state.currentLab < 1 || state.currentLab > state.curriculum.length) {
      state.currentLab = 1;
    }
    renderDrawer();
    updateProgressBadges();
  }

  function updateProgressBadges() {
    const total = state.curriculum.reduce((acc, l) => acc + (l.exerciseCount || 0), 0) || 47;
    $("overall-progress").textContent = `${state.passed.size} / ${total} PASS`;

    if (state.labData) {
      const exs = state.labData.exercises || [];
      const done = exs.filter((e) => state.passed.has(e.id)).length;
      $("lab-pass-count").textContent = `${done}/${exs.length} PASS`;
      renderNav();
    }
    renderDrawer();
  }

  function renderDrawer() {
    const list = $("drawer-list");
    list.innerHTML = state.curriculum
      .map((lab) => {
        const done = (lab.exerciseIds || []).filter((id) => state.passed.has(id)).length;
        const active = lab.id === state.currentLab ? "active" : "";
        const focus = lab.focus ? `<span class="lab-focus-tag">★ Trọng tâm</span>` : "";
        return `
          <button class="drawer-item ${active}" data-lab="${lab.id}">
            <div class="drawer-item-top">
              <span class="lab-code">${esc(lab.code)}</span>
              ${focus}
              <span class="lab-pass-count">${done}/${lab.exerciseCount}</span>
            </div>
            <div class="drawer-item-title">${esc(lab.title)}</div>
            <div class="drawer-item-sub">${esc(lab.subtitle)}</div>
          </button>
        `;
      })
      .join("");

    list.querySelectorAll(".drawer-item").forEach((btn) => {
      btn.addEventListener("click", () => {
        const id = Number(btn.dataset.lab);
        closeDrawer();
        selectLab(id);
      });
    });
  }

  async function selectLab(labId) {
    state.currentLab = labId;
    localStorage.setItem("mariadb_kit_lab", String(labId));
    const data = await api(`/api/lab/${labId}`);
    state.labData = data;
    const saved = Number(localStorage.getItem(`mariadb_kit_ex_${labId}`) || 0);
    state.exIndex = Math.max(0, Math.min(data.exercises.length - 1, saved));

    $("lab-code").textContent = data.code;
    $("current-lab-label").textContent = data.title;

    updateProgressBadges();
    showExercise(state.exIndex);
    showTab("knowledge");
    connectTerminal(labId);
  }

  // ---------- One exercise at a time ----------
  function showTab(name) {
    document.querySelectorAll(".tab").forEach((t) => {
      const on = t.dataset.tab === name;
      t.classList.toggle("active", on);
      t.setAttribute("aria-selected", String(on));
    });
    document.querySelectorAll(".tab-panel").forEach((p) => p.classList.toggle("active", p.id === `panel-${name}`));
    if (name === "cluster") refreshCluster();
  }

  function showExercise(index) {
    const list = state.labData.exercises;
    state.exIndex = Math.max(0, Math.min(list.length - 1, index));
    localStorage.setItem(`mariadb_kit_ex_${state.currentLab}`, String(state.exIndex));
    renderTask(state.labData, list[state.exIndex]);
    renderKnowledge(list[state.exIndex]);
    renderNav();
    document.querySelector(".pane-scroll").scrollTop = 0;
  }

  function renderNav() {
    const list = state.labData.exercises;
    $("qnav-list").innerHTML = list
      .map((ex, i) => {
        const result = state.passed.has(ex.id) ? "passed" : state.results[ex.id] === "FAIL" ? "failed" : "";
        const current = i === state.exIndex ? "current" : "";
        return `<button class="qnav-item ${result} ${current}" data-index="${i}" title="${esc(ex.id)} ${esc(ex.title)}">${i + 1}</button>`;
      })
      .join("");
    $("qnav-list").querySelectorAll(".qnav-item").forEach((btn) => {
      btn.addEventListener("click", () => showExercise(Number(btn.dataset.index)));
    });
    $("btn-prev").disabled = state.exIndex === 0;
    $("btn-next").disabled = state.exIndex === list.length - 1;
  }

  function renderDocLinks(docs) {
    const list = Array.isArray(docs) ? docs : docs ? [{ title: "Official Docs", url: docs }] : [];
    return list
      .map(
        (d) =>
          `<a class="doc-link" href="${esc(d.url)}" target="_blank" rel="noopener noreferrer">${esc(
            d.title || "Official Docs"
          )} ↗</a>`
      )
      .join(" ");
  }

  function renderTask(lab, ex) {
    const panel = $("panel-tasks");
    const badge = state.passed.has(ex.id)
      ? `<span class="badge-pass">✓ PASS</span>`
      : `<span class="badge-todo">Chưa đạt</span>`;
    panel.innerHTML = `
      <div class="ex-kicker"><span>Bài ${esc(ex.id)} · ~${ex.minutes} phút</span>${badge}</div>
      <h2 class="ex-title">${esc(ex.title)}</h2>
      <div class="ex-mission">${ex.mission_html}</div>
      <div class="pass-when"><strong>Tiêu chí đạt:</strong> ${esc(ex.pass_when).replace(/`([^`]+)`/g, "<code>$1</code>")}</div>
      <div class="ex-section">Tự kiểm tra</div>
      <pre class="check-cmd">${esc(ex.check_cmd)}</pre>
      <button class="btn btn-soft btn-xs btn-run-check">▶ Chạy trong terminal</button>
      <details class="help">
        <summary>💡 Gợi ý</summary>
        <div class="hint-box">${esc(ex.hint)}</div>
      </details>
      <details class="help">
        <summary>🔑 Lời giải</summary>
        <div class="solution-box">
          <div class="solution-toolbar">
            <span>Lời giải tham khảo</span>
            <div>
              <button class="chip btn-copy-sol">Copy</button>
              <button class="chip btn-run-sol">Chạy vào terminal</button>
            </div>
          </div>
          <pre>${esc(ex.solution)}</pre>
        </div>
      </details>
      <div class="doc-links">${renderDocLinks(ex.docs)}</div>
      <p class="workspace-note">${esc(lab.workspace_note)}</p>
    `;
    panel.querySelector(".btn-run-check").addEventListener("click", () => sendToTerminal(ex.check_cmd));
    panel.querySelector(".btn-copy-sol").addEventListener("click", async (ev) => {
      const btn = ev.currentTarget;
      try {
        await navigator.clipboard.writeText(ex.solution);
        btn.textContent = "Đã copy!";
        setTimeout(() => (btn.textContent = "Copy"), 1200);
      } catch (_) {}
    });
    const runSolution = panel.querySelector(".btn-run-sol");
    if (/<[A-Z]+>|^vim /m.test(ex.solution)) runSolution.remove(); // needs a human
    else runSolution.addEventListener("click", () => sendToTerminal(ex.solution));
  }

  function renderKnowledge(ex) {
    $("panel-knowledge").innerHTML = `
      <div class="ex-kicker"><span>Bài ${esc(ex.id)} · ${esc(ex.title)}</span></div>
      <div class="knowledge-body">${ex.knowledge_html}</div>
      <div class="doc-links">${renderDocLinks(ex.docs)}</div>
    `;
  }

  // ---------- Status & Cluster Topology ----------
  async function refreshStatus() {
    try {
      const s = await api("/api/status");
      const pill = $("cluster-pill");
      const text = $("cluster-pill-text");
      pill.classList.remove("ok", "err");
      if (s.ready) {
        pill.classList.add("ok");
        const ver = (s.version || "12.3").split("-")[0];
        text.textContent = `${s.readyNodes}/${s.nodes} nodes · MariaDB ${ver}`;
      } else if (s.connected) {
        text.textContent = `${s.readyNodes}/${s.nodes} nodes sẵn sàng`;
      } else {
        pill.classList.add("err");
        text.textContent = "Chưa kết nối được MariaDB";
      }
    } catch (_) {
      $("cluster-pill").className = "status-pill err";
      $("cluster-pill-text").textContent = "Server offline";
    }
  }

  async function refreshCluster() {
    const box = $("cluster-cards");
    box.innerHTML = `<div class="workspace-note">Đang lấy trạng thái 3 node MariaDB...</div>`;
    try {
      const snap = await api("/api/cluster");
      const nodeHtml = (snap.nodes || [])
        .map((n) => {
          const isPrimary = n.name === "primary";
          const cls = !n.ready ? "down" : isPrimary ? "primary" : "replica";
          if (!n.ready) {
            return `
              <div class="node-card down">
                <div class="node-top">
                  <span class="node-name">${esc(n.host)}</span>
                  <span class="badge-todo">OFFLINE</span>
                </div>
                <div style="font-size:12px;color:#991B1B">${esc(n.error || "Không kết nối được")}</div>
              </div>
            `;
          }
          let replHtml = "";
          if (n.replica) {
            const r = n.replica;
            const healthy = r.io_running === "Yes" && r.sql_running === "Yes";
            replHtml = `
              <div class="repl-box ${healthy ? "" : "warn"}">
                IO: <strong>${esc(r.io_running)}</strong> · SQL: <strong>${esc(r.sql_running)}</strong> ·
                Lag: <strong>${r.seconds_behind ?? "NULL"}s</strong> · Delay: <strong>${r.sql_delay ?? 0}s</strong> ·
                GTID IO: <strong>${esc(r.gtid_io_pos || "—")}</strong>
                ${r.last_error ? `<div style="margin-top:4px;color:#991B1B">Error: ${esc(r.last_error)}</div>` : ""}
              </div>
            `;
          }
          const hit = n.buffer_hit_ratio !== null && n.buffer_hit_ratio !== undefined ? `${n.buffer_hit_ratio}%` : "N/A";
          return `
            <div class="node-card ${cls}">
              <div class="node-top">
                <span class="node-name">${esc(n.host)} <small style="color:#64748B">(server_id=${esc(n.server_id)} · ${esc(n.alias)})</small></span>
                <span class="node-role">${esc(n.role)} · RO=${n.read_only ? "ON" : "OFF"}</span>
              </div>
              <div class="kv-grid">
                <div class="kv-item"><span class="kv-label">Version</span><span class="kv-val">${esc(n.version)}</span></div>
                <div class="kv-item"><span class="kv-label">Buffer Pool Hit</span><span class="kv-val">${esc(hit)}</span></div>
                <div class="kv-item"><span class="kv-label">GTID Current Pos</span><span class="kv-val">${esc(n.gtid_current_pos || "(empty)")}</span></div>
                <div class="kv-item"><span class="kv-label">Threads / Conns</span><span class="kv-val">${esc(n.threads_running)} running / ${esc(n.threads_connected)} conn</span></div>
              </div>
              ${replHtml}
            </div>
          `;
        })
        .join("");

      const dbs = snap.databases || [];
      const dbHtml = dbs.length
        ? `<div class="node-card"><div class="node-top"><span class="node-name">User Databases (Primary)</span><span class="node-role">${dbs.length} DB</span></div><div class="kv-grid">${dbs
            .map(
              (d) =>
                `<div class="kv-item"><span class="kv-label">${esc(d.name)}</span><span class="kv-val">${d.tables} tables · ${d.size_mb} MB</span></div>`
            )
            .join("")}</div></div>`
        : "";

      box.innerHTML = nodeHtml + dbHtml;
    } catch (err) {
      box.innerHTML = `<div class="workspace-note">Lỗi tải cluster: ${esc(err.message)}</div>`;
    }
  }

  // ---------- Actions & Job Modal ----------
  async function runAction(action) {
    const titles = {
      setup: `Setup LAB ${String(state.currentLab).padStart(2, "0")}`,
      verify: `Verify LAB ${String(state.currentLab).padStart(2, "0")}`,
      cleanup: `Kết thúc LAB ${String(state.currentLab).padStart(2, "0")}`,
      doctor: "MariaDB-KIT Doctor",
    };
    openModal(titles[action] || action, "Đang gửi yêu cầu tới backend...");
    try {
      const { id } = await api("/api/action", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action, lab: state.currentLab }),
      });
      pollJob(id, action);
    } catch (err) {
      $("job-log").textContent = `ERROR: ${err.message}`;
      $("job-status").textContent = "Thất bại";
    }
  }

  function pollJob(jobId, action) {
    if (state.jobPollTimer) clearTimeout(state.jobPollTimer);
    const tick = async () => {
      try {
        const job = await api(`/api/job/${jobId}`);
        $("job-log").textContent = job.output || "";
        $("job-log").scrollTop = $("job-log").scrollHeight;

        if (job.results && job.results.length) {
          job.results.forEach((r) => (state.results[r.id] = r.status));
          const box = $("job-results");
          box.classList.remove("hidden");
          box.innerHTML = job.results
            .map(
              (r) => `
              <div class="res-row ${r.status === "PASS" ? "pass" : "fail"}">
                <span class="res-badge">${esc(r.status)}</span>
                <strong>${esc(r.id)}</strong>
                <span>${esc(r.title)}</span>
                <span style="margin-left:auto;color:#475569;font-size:11.5px">${esc(r.detail)}</span>
              </div>
            `
            )
            .join("");
        }

        if (job.state === "running") {
          $("job-status").textContent = "Đang thực thi...";
          state.jobPollTimer = setTimeout(tick, 400);
        } else {
          const ok = job.code === 0;
          $("job-modal-sub").textContent = "";
          $("job-status").textContent = ok ? "✓ Hoàn tất thành công" : "✗ Có mục chưa đạt (xem chi tiết)";
          if (action === "verify") {
            const prog = await api("/api/progress");
            state.passed = new Set(prog.passed || []);
            updateProgressBadges();
            if (state.labData) showExercise(state.exIndex);
          }
          refreshStatus();
          refreshCluster();
        }
      } catch (err) {
        $("job-status").textContent = `Lỗi polling: ${err.message}`;
      }
    };
    tick();
  }

  function openModal(title, sub) {
    $("job-modal-title").textContent = title;
    $("job-modal-sub").textContent = sub;
    $("job-log").textContent = "";
    $("job-results").innerHTML = "";
    $("job-results").classList.add("hidden");
    $("job-status").textContent = "Đang thực thi...";
    $("job-modal-backdrop").classList.remove("hidden");
  }

  function closeModal() {
    if (state.jobPollTimer) clearTimeout(state.jobPollTimer);
    $("job-modal-backdrop").classList.add("hidden");
  }

  function openDrawer() {
    $("drawer-backdrop").classList.remove("hidden");
    $("drawer").classList.remove("hidden");
  }

  function closeDrawer() {
    $("drawer-backdrop").classList.add("hidden");
    $("drawer").classList.add("hidden");
  }

  // ---------- Divider Drag ----------
  function initDivider() {
    const divider = $("divider");
    const left = $("left-pane");
    let dragging = false;

    divider.addEventListener("mousedown", () => {
      dragging = true;
      divider.classList.add("dragging");
      document.body.style.userSelect = "none";
    });
    window.addEventListener("mousemove", (ev) => {
      if (!dragging) return;
      const pct = Math.min(70, Math.max(28, (ev.clientX / window.innerWidth) * 100));
      left.style.width = `${pct}%`;
      fitTerminal();
    });
    window.addEventListener("mouseup", () => {
      if (!dragging) return;
      dragging = false;
      divider.classList.remove("dragging");
      document.body.style.userSelect = "";
      fitTerminal();
    });
  }

  // ---------- Event Wiring ----------
  function bindEvents() {
    $("btn-drawer").addEventListener("click", openDrawer);
    $("btn-drawer-close").addEventListener("click", closeDrawer);
    $("drawer-backdrop").addEventListener("click", closeDrawer);

    $("btn-setup").addEventListener("click", () => runAction("setup"));
    $("btn-verify").addEventListener("click", () => runAction("verify"));
    $("btn-cleanup").addEventListener("click", () => {
      if (confirm("Kết thúc Lab: xóa dữ liệu lab, file backup, file đáp án của lab này và đưa cụm về trạng thái sạch. Tiếp tục?")) {
        runAction("cleanup");
      }
    });
    $("btn-doctor").addEventListener("click", () => runAction("doctor"));

    $("btn-modal-close").addEventListener("click", closeModal);
    $("btn-modal-ok").addEventListener("click", closeModal);
    $("btn-refresh-cluster").addEventListener("click", refreshCluster);

    document.querySelectorAll(".tab").forEach((tab) => {
      tab.addEventListener("click", () => showTab(tab.dataset.tab));
    });
    $("btn-prev").addEventListener("click", () => {
      showExercise(state.exIndex - 1);
      showTab("knowledge");
    });
    $("btn-next").addEventListener("click", () => {
      showExercise(state.exIndex + 1);
      showTab("knowledge");
    });

    document.querySelectorAll(".term-quick .chip").forEach((chip) => {
      chip.addEventListener("click", () => sendToTerminal(chip.dataset.cmd));
    });

    $("btn-font-dec").addEventListener("click", () => {
      state.fontSize = Math.max(10, state.fontSize - 1);
      localStorage.setItem("mariadb_kit_font", String(state.fontSize));
      state.term.options.fontSize = state.fontSize;
      fitTerminal();
    });
    $("btn-font-inc").addEventListener("click", () => {
      state.fontSize = Math.min(20, state.fontSize + 1);
      localStorage.setItem("mariadb_kit_font", String(state.fontSize));
      state.term.options.fontSize = state.fontSize;
      fitTerminal();
    });
    $("btn-term-clear").addEventListener("click", () => {
      if (state.term) state.term.clear();
    });
    $("btn-term-reconnect").addEventListener("click", () => connectTerminal(state.currentLab));
    $("btn-term-full").addEventListener("click", () => {
      $("workspace").classList.toggle("term-full");
      setTimeout(fitTerminal, 80);
    });
  }

  // ---------- Bootstrap ----------
  async function boot() {
    initTerminal();
    initDivider();
    bindEvents();
    await loadCurriculumAndProgress();
    await selectLab(state.currentLab);
    refreshStatus();
    setInterval(refreshStatus, 10000);
  }

  boot().catch((err) => {
    $("panel-tasks").innerHTML = `<div class="workspace-note">Lỗi khởi động MariaDB-KIT: ${esc(err.message)}</div>`;
  });
})();
