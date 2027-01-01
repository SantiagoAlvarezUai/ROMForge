/* ROMForge frontend conectado al backend local pywebview */

const state = {
  consoles: [],
  conversions: {},
  tools: {},
  toolsDir: "",
  config: {},
  activeConsoleId: "ps1",
  activeConversionId: "cd_to_chd",
  filter: "all",
  search: "",
  outputDir: "",
  optionsByConv: {},
  queue: [],
  logs: [],
  running: false,
  deleteOriginal: false,
  deleteConfirmed: false,
  deleteOldConfirmed: false,
  confirmAction: null,
  installingTools: new Set(),
  toolInstallStatus: {},
  bannerDismissed: false,
};

function api() {
  return window.pywebview && window.pywebview.api;
}

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function formatBytes(bytes) {
  if (bytes === null || bytes === undefined || Number.isNaN(bytes)) return "—";
  if (bytes === 0) return "0 B";
  const units = ["B", "KB", "MB", "GB", "TB"];
  const i = Math.min(units.length - 1, Math.floor(Math.log(Math.abs(bytes)) / Math.log(1024)));
  const val = bytes / Math.pow(1024, i);
  return `${val >= 100 || i === 0 ? val.toFixed(0) : val.toFixed(1)} ${units[i]}`;
}

function refreshIcons() {
  if (window.lucide && typeof window.lucide.createIcons === "function") {
    window.lucide.createIcons();
  }
}

function showToast(msg, tone = "info") {
  const container = document.getElementById("toast-container");
  const el = document.createElement("div");
  el.className = "toast";
  if (tone === "error") el.style.borderColor = "rgba(239,68,68,0.6)";
  if (tone === "ok") el.style.borderColor = "rgba(34,197,94,0.6)";
  if (tone === "warn") el.style.borderColor = "rgba(245,158,11,0.6)";
  el.textContent = msg;
  container.appendChild(el);
  setTimeout(() => el.remove(), 3400);
}

function getActiveConsole() {
  return state.consoles.find((c) => c.id === state.activeConsoleId) || state.consoles[0];
}

function getActiveConversion() {
  return state.conversions[state.activeConversionId];
}

function getConvOptions(convId) {
  if (!state.optionsByConv[convId]) {
    const conv = state.conversions[convId];
    const defaults = {};
    if (conv && Array.isArray(conv.options_schema)) {
      for (const field of conv.options_schema) {
        if (field.key === "threads" && state.config.default_threads) {
          defaults[field.key] = state.config.default_threads;
        } else {
          defaults[field.key] = field.default;
        }
      }
    }
    state.optionsByConv[convId] = defaults;
  }
  return state.optionsByConv[convId];
}

function applyAccent(consoleObj) {
  if (!consoleObj) return;
  const root = document.documentElement.style;
  root.setProperty("--accent", consoleObj.accent);
  root.setProperty("--accent-rgb", consoleObj.accent_rgb);
}

function renderToolPills() {
  const container = document.getElementById("tool-pills");
  const ordered = ["chdman", "DolphinTool", "maxcso", "extract-xiso", "7z"];
  container.innerHTML = ordered
    .map((key) => {
      const t = state.tools[key];
      if (!t) return "";
      const cls = t.found ? "ok" : "missing";
      const srcMap = {
        manual: "Ruta manual",
        tools: "Carpeta /tools/",
        path: "PATH del sistema",
        system: "Instalación del sistema",
        missing: "No encontrada",
      };
      const tip = `${t.label} (${t.exe}) — ${srcMap[t.source] || t.source}${t.path ? "\n" + t.path : ""}`;
      return `<button type="button" class="tool-pill" data-tool-key="${escapeHtml(key)}" title="${escapeHtml(tip)}">
        <span class="status-dot ${cls}"></span>
        <span>${escapeHtml(t.label)}</span>
      </button>`;
    })
    .join("");

  container.querySelectorAll(".tool-pill").forEach((btn) => {
    btn.addEventListener("click", () => openSettingsModal());
  });
}

function renderSidebar() {
  const q = state.search.trim().toLowerCase();
  const filtered = state.consoles.filter((c) => {
    if (state.filter !== "all" && c.category !== state.filter) return false;
    if (!q) return true;
    return (
      c.name.toLowerCase().includes(q) ||
      c.short_name.toLowerCase().includes(q) ||
      c.subtitle.toLowerCase().includes(q)
    );
  });

  document.getElementById("sidebar-count").textContent = `${filtered.length} consola${filtered.length === 1 ? "" : "s"}`;

  const list = document.getElementById("console-list");
  list.innerHTML = filtered
    .map((c) => {
      const active = c.id === state.activeConsoleId;
      return `<button type="button" class="console-item ${active ? "active" : ""}" data-console="${escapeHtml(c.id)}">
        <span class="console-swatch" style="color:${escapeHtml(c.accent)}; background: rgba(${escapeHtml(c.accent_rgb)}, 0.14);">
          <i data-lucide="${escapeHtml(c.icon || "disc")}" class="w-4 h-4"></i>
        </span>
        <span class="min-w-0 flex-1">
          <span class="block text-xs font-semibold truncate">${escapeHtml(c.name)}</span>
          <span class="block text-[10px] text-slate-400 truncate">${escapeHtml(c.subtitle)}</span>
        </span>
      </button>`;
    })
    .join("");

  list.querySelectorAll(".console-item").forEach((btn) => {
    btn.addEventListener("click", () => selectConsole(btn.dataset.console));
  });
  refreshIcons();
}

function selectConsole(consoleId) {
  state.activeConsoleId = consoleId;
  const c = getActiveConsole();
  if (!c) return;
  applyAccent(c);
  if (!c.conversions.includes(state.activeConversionId)) {
    state.activeConversionId = c.conversions[0];
  }
  renderSidebar();
  renderActiveConsole();
}

function renderActiveConsole() {
  const c = getActiveConsole();
  if (!c) return;

  document.getElementById("header-console-badge").textContent = c.short_name;
  document.getElementById("header-subtitle").textContent = `${c.name} · ${c.subtitle}`;
  document.getElementById("active-console-title").textContent = c.name;
  document.getElementById("active-console-subtitle").textContent = c.subtitle;

  const grid = document.getElementById("conversion-grid");
  grid.innerHTML = c.conversions
    .map((convId) => {
      const conv = state.conversions[convId];
      const active = convId === state.activeConversionId;
      const isIdeal = Array.isArray(conv.ideal_for) && conv.ideal_for.includes(c.id);
      const toolInfo = state.tools[conv.tool];
      const toolOk = toolInfo && toolInfo.found;
      const note =
        (conv.notes_by_console && conv.notes_by_console[c.id]) || conv.default_note || "";
      return `<button type="button" class="conv-card ${active ? "active" : ""}" data-conv="${escapeHtml(convId)}">
        <div class="flex items-center justify-between gap-2 w-full">
          <span class="text-xs font-semibold text-white truncate">${escapeHtml(conv.label)}</span>
          ${isIdeal ? `<span class="ideal-badge">IDEAL</span>` : ""}
        </div>
        <div class="flex items-center gap-1.5 text-[10px] text-slate-400">
          <span class="status-dot ${toolOk ? "ok" : "missing"}"></span>
          <span>${escapeHtml(conv.tool)}</span>
        </div>
        <p class="text-[10px] text-slate-400 leading-snug mt-0.5">${escapeHtml(note)}</p>
      </button>`;
    })
    .join("");

  grid.querySelectorAll(".conv-card").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.activeConversionId = btn.dataset.conv;
      renderActiveConsole();
    });
  });

  const conv = getActiveConversion();
  const toolInfo = conv ? state.tools[conv.tool] : null;
  const warnEl = document.getElementById("active-tool-warning");
  if (toolInfo && !toolInfo.found) {
    warnEl.classList.remove("hidden");
    warnEl.querySelector("span").textContent = `${toolInfo.exe} no detectado`;
  } else {
    warnEl.classList.add("hidden");
  }

  const addLabel = document.getElementById("btn-add-files-label");
  addLabel.textContent =
    conv && conv.input_mode === "folder" ? "Añadir carpeta de juego" : "Añadir archivos";

  renderDynamicOptions();
  refreshIcons();
}

function renderDynamicOptions() {
  const container = document.getElementById("dynamic-options");
  const conv = getActiveConversion();
  if (!conv) {
    container.innerHTML = "";
    return;
  }
  const opts = getConvOptions(conv.id);
  const schema = conv.options_schema || [];
  if (schema.length === 0) {
    container.innerHTML = `<span class="text-[11px] text-slate-500">Sin opciones adicionales para esta conversión.</span>`;
    return;
  }

  container.innerHTML = schema
    .map((field) => {
      const val = opts[field.key];
      if (field.type === "select") {
        const choices = field.choices
          .map(
            (ch) =>
              `<option value="${escapeHtml(ch.value)}" ${String(val) === String(ch.value) ? "selected" : ""}>${escapeHtml(ch.label)}</option>`
          )
          .join("");
        return `<label class="flex items-center gap-1.5 text-[11px] text-slate-300">
          <span class="text-slate-400">${escapeHtml(field.label)}:</span>
          <select class="select-dark text-[11px] px-2 py-1" data-opt="${escapeHtml(field.key)}">${choices}</select>
        </label>`;
      }
      if (field.type === "range") {
        return `<label class="flex items-center gap-2 text-[11px] text-slate-300">
          <span class="text-slate-400">${escapeHtml(field.label)}:</span>
          <input type="range" min="${field.min}" max="${field.max}" value="${val}" data-opt="${escapeHtml(field.key)}" class="w-24 accent-sky-400" />
          <span class="font-bold text-white w-5 text-center" id="range-val-${escapeHtml(field.key)}">${val}</span>
        </label>`;
      }
      if (field.type === "number") {
        return `<label class="flex items-center gap-1.5 text-[11px] text-slate-300">
          <span class="text-slate-400">${escapeHtml(field.label)}:</span>
          <input type="number" min="${field.min}" max="${field.max}" value="${val}" data-opt="${escapeHtml(field.key)}" class="input-dark text-[11px] px-2 py-1 w-16" />
        </label>`;
      }
      if (field.type === "checkbox") {
        return `<label class="flex items-center gap-1.5 text-[11px] ${field.dangerous ? "text-amber-300" : "text-slate-300"} cursor-pointer">
          <input type="checkbox" ${val ? "checked" : ""} data-opt="${escapeHtml(field.key)}" ${field.dangerous ? 'data-dangerous="1"' : ""} class="accent-sky-400" />
          <span>${escapeHtml(field.label)}</span>
        </label>`;
      }
      return "";
    })
    .join("");

  container.querySelectorAll("[data-opt]").forEach((el) => {
    const key = el.dataset.opt;
    const isRange = el.type === "range";
    const isCheckbox = el.type === "checkbox";
    const isDangerous = el.dataset.dangerous === "1";
    const evtName = isRange ? "input" : "change";

    el.addEventListener(evtName, () => {
      if (isCheckbox && isDangerous && el.checked) {
        el.checked = false;
        openConfirmModal(
          "Confirmar flag -D de extract-xiso",
          "El flag -D elimina el archivo .iso/.old original tras reescribir la imagen Xbox. ¿Deseas habilitarlo?",
          () => {
            opts[key] = true;
            state.deleteOldConfirmed = true;
            el.checked = true;
          }
        );
        return;
      }
      if (isCheckbox && isDangerous && !el.checked) {
        state.deleteOldConfirmed = false;
      }
      if (isCheckbox) {
        opts[key] = el.checked;
      } else if (el.type === "number" || isRange) {
        opts[key] = Number(el.value);
        if (isRange) {
          const valSpan = document.getElementById(`range-val-${key}`);
          if (valSpan) valSpan.textContent = el.value;
        }
      } else {
        opts[key] = el.value;
      }
    });
  });
}

function renderOutputDir() {
  const label = document.getElementById("output-dir-label");
  const clearBtn = document.getElementById("btn-clear-output");
  if (state.outputDir) {
    label.textContent = state.outputDir;
    label.title = state.outputDir;
    clearBtn.classList.remove("hidden");
  } else {
    label.textContent = "Misma carpeta que cada archivo";
    label.title = "";
    clearBtn.classList.add("hidden");
  }
}

function renderQueue() {
  const tbody = document.getElementById("queue-tbody");
  const empty = document.getElementById("queue-empty");

  if (!state.queue.length) {
    tbody.innerHTML = "";
    empty.classList.remove("hidden");
  } else {
    empty.classList.add("hidden");
    tbody.innerHTML = state.queue
      .map((item) => {
        const statusLabelMap = {
          pending: "Pendiente",
          running: "Convirtiendo",
          ok: "OK",
          error: "Error",
          cancelled: "Cancelado",
        };
        const statusText = statusLabelMap[item.status] || item.status;
        const pct = item.progress !== null && item.progress !== undefined ? Math.round(item.progress) : null;
        const progBar =
          item.status === "running"
            ? `<div class="prog-track"><div class="prog-fill" style="width:${pct ?? 20}%"></div></div>`
            : "";

        const finalText = item.is_verify
          ? "—"
          : item.output_size !== null && item.output_size !== undefined
            ? formatBytes(item.output_size)
            : "—";

        let savedHtml = "—";
        if (!item.is_verify && item.savings_pct !== null && item.savings_pct !== undefined) {
          const color = item.savings_pct > 0 ? "text-emerald-400" : "text-slate-400";
          const sign = item.savings_pct > 0 ? "-" : "";
          savedHtml = `<span class="font-semibold ${color}">${sign}${Math.abs(item.savings_pct).toFixed(1)}%</span>`;
        }

        const disableRemove = item.status === "running";
        return `<tr>
          <td class="max-w-[260px]">
            <div class="truncate font-medium text-slate-100" title="${escapeHtml(item.input_path)}">${escapeHtml(item.filename)}</div>
            <div class="truncate text-[10px] text-slate-500">${escapeHtml(item.message || "")}${item.deleted_source ? " · Original borrado" : ""}</div>
          </td>
          <td class="text-[11px] text-slate-300 whitespace-nowrap">${escapeHtml(item.conversion_label)}</td>
          <td class="text-right text-slate-300 whitespace-nowrap">${formatBytes(item.input_size)}</td>
          <td class="whitespace-nowrap">
            <span class="status-badge status-${escapeHtml(item.status)}">${escapeHtml(statusText)}${item.status === "running" && pct !== null ? ` ${pct}%` : ""}</span>
            ${progBar}
          </td>
          <td class="text-right text-slate-200 whitespace-nowrap">${finalText}</td>
          <td class="text-right whitespace-nowrap">${savedHtml}</td>
          <td class="text-right">
            <button type="button" class="btn-ghost p-1 remove-item" data-id="${escapeHtml(item.id)}" ${disableRemove ? "disabled" : ""} title="Quitar de la cola">
              <i data-lucide="x" class="w-3.5 h-3.5"></i>
            </button>
          </td>
        </tr>`;
      })
      .join("");

    tbody.querySelectorAll(".remove-item").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const res = await api().remove_queue_item(btn.dataset.id);
        state.queue = res || [];
        renderQueue();
      });
    });
  }

  // Stats
  const total = state.queue.length;
  const doneItems = state.queue.filter((it) => it.status === "ok");
  const doneNonVerify = doneItems.filter((it) => !it.is_verify && it.output_size !== null);
  const origSum = state.queue.reduce((acc, it) => acc + (it.input_size || 0), 0);
  const doneOrigSum = doneNonVerify.reduce((acc, it) => acc + (it.input_size || 0), 0);
  const finalSum = doneNonVerify.reduce((acc, it) => acc + (it.output_size || 0), 0);
  const savedPct = doneOrigSum > 0 ? (((doneOrigSum - finalSum) / doneOrigSum) * 100).toFixed(1) : "0.0";

  document.getElementById("stat-count").textContent = String(total);
  document.getElementById("stat-done").textContent = String(doneItems.length);
  document.getElementById("stat-orig").textContent = formatBytes(origSum);
  document.getElementById("stat-final").textContent = doneNonVerify.length ? formatBytes(finalSum) : "—";
  document.getElementById("stat-saved").textContent =
    doneNonVerify.length ? `${savedPct}%` : "0%";

  const startBtn = document.getElementById("btn-start");
  const cancelBtn = document.getElementById("btn-cancel");
  const runInd = document.getElementById("run-indicator");
  startBtn.disabled = state.running || !state.queue.some((it) => it.status === "pending");
  if (state.running) {
    cancelBtn.classList.remove("hidden");
    runInd.classList.remove("hidden");
  } else {
    cancelBtn.classList.add("hidden");
    runInd.classList.add("hidden");
  }
  refreshIcons();
}

function appendLog(entry) {
  const out = document.getElementById("log-output");
  const line = document.createElement("div");
  line.className = `log-line log-${entry.level || "info"}`;
  line.innerHTML = `<span class="log-ts">[${escapeHtml(entry.ts || "")}]</span>${escapeHtml(entry.text || "")}`;
  out.appendChild(line);
  while (out.childNodes.length > 600) {
    out.removeChild(out.firstChild);
  }
  if (document.getElementById("log-autoscroll").checked) {
    out.scrollTop = out.scrollHeight;
  }
}

function renderAllLogs() {
  const out = document.getElementById("log-output");
  out.innerHTML = "";
  for (const entry of state.logs) {
    appendLog(entry);
  }
}

function renderMissingBanner() {
  const banner = document.getElementById("missing-tools-banner");
  if (!banner) return;
  const missing = Object.values(state.tools).filter((t) => !t.found);
  const anyInstalling = state.installingTools.size > 0;

  if (state.bannerDismissed || (missing.length === 0 && !anyInstalling)) {
    banner.classList.add("hidden");
    return;
  }
  banner.classList.remove("hidden");
  const titleEl = document.getElementById("missing-banner-title");
  const descEl = document.getElementById("missing-banner-desc");
  const installBtn = document.getElementById("btn-banner-install-all");

  if (anyInstalling) {
    const names = Array.from(state.installingTools);
    const activeKey = names[0];
    const st = state.toolInstallStatus[activeKey];
    titleEl.textContent = `Instalando herramientas (${names.length} en cola)...`;
    descEl.textContent = st && st.message ? `${activeKey}: ${st.message}` : "Descargando desde fuentes oficiales...";
    installBtn.disabled = true;
  } else {
    const labels = missing.map((m) => m.label).join(", ");
    titleEl.textContent = `Falta${missing.length === 1 ? "" : "n"} ${missing.length} herramienta${missing.length === 1 ? "" : "s"} (${labels})`;
    descEl.textContent = "¿Querés instalarlas automáticamente ahora desde sus fuentes oficiales?";
    installBtn.disabled = false;
  }
}

function renderSettingsTools() {
  document.getElementById("settings-tools-dir").textContent = state.toolsDir || "/tools/";
  const list = document.getElementById("settings-tools-list");
  const installAllBtn = document.getElementById("btn-settings-install-all");
  const missingCount = Object.values(state.tools).filter((t) => !t.found).length;
  if (installAllBtn) {
    installAllBtn.disabled = missingCount === 0 || state.installingTools.size > 0;
    const span = installAllBtn.querySelector("span");
    if (span) {
      span.textContent =
        missingCount === 0
          ? "Todas listas"
          : `Instalar todas las faltantes (${missingCount})`;
    }
  }

  const srcLabels = {
    manual: "Manual",
    tools: "/tools/",
    path: "PATH",
    system: "Sistema",
    missing: "No encontrada",
  };
  list.innerHTML = Object.values(state.tools)
    .map((t) => {
      const badgeCls = t.found ? "status-ok" : "status-error";
      const isInstalling = state.installingTools.has(t.key);
      const st = state.toolInstallStatus[t.key];
      let progressHtml = "";
      if (st && (isInstalling || st.phase === "error" || st.phase === "done")) {
        const pct = st.pct !== null && st.pct !== undefined ? st.pct : isInstalling ? 25 : st.ok ? 100 : 100;
        const fillCls = st.phase === "error" ? "err" : st.phase === "done" && st.ok ? "ok" : "";
        const msgCls = st.phase === "error" ? "text-rose-400" : st.phase === "done" && st.ok ? "text-emerald-400" : "text-sky-300";
        progressHtml = `
          <div class="tool-install-bar"><div class="tool-install-fill ${fillCls}" style="width:${pct}%"></div></div>
          <p class="text-[10px] ${msgCls} mt-1">${escapeHtml(st.message || "")}</p>
        `;
      }

      const installBtnHtml = !t.found || isInstalling
        ? `<button type="button" class="btn-accent text-[11px] py-1 px-2 install-tool" data-key="${escapeHtml(t.key)}" ${isInstalling ? "disabled" : ""}>
            ${isInstalling ? "Instalando..." : "Instalar"}
          </button>`
        : "";

      return `<div class="p-3 rounded-lg border border-slate-800 bg-slate-900/60 space-y-1">
        <div class="flex items-center justify-between gap-3">
          <div class="min-w-0 flex-1">
            <div class="flex items-center gap-2 flex-wrap">
              <span class="status-dot ${t.found ? "ok" : "missing"}"></span>
              <span class="text-xs font-semibold text-white">${escapeHtml(t.label)}</span>
              <code class="text-[10px] text-slate-400">${escapeHtml(t.exe)}</code>
              <span class="status-badge ${badgeCls} text-[10px]">${escapeHtml(srcLabels[t.source] || t.source)}</span>
            </div>
            <p class="text-[10px] text-slate-400 mt-0.5">${escapeHtml(t.desc || "")}</p>
            ${t.install_note && !t.found ? `<p class="text-[10px] text-slate-500 mt-0.5">${escapeHtml(t.install_note)}</p>` : ""}
            <p class="text-[10px] text-slate-500 truncate mt-1" title="${escapeHtml(t.path || "")}">
              ${escapeHtml(t.path || "Pulsa 'Instalar' o selecciona la ruta manualmente.")}
            </p>
          </div>
          <div class="flex items-center gap-1.5 shrink-0 flex-wrap justify-end">
            ${installBtnHtml}
            <button type="button" class="btn-surface text-[11px] py-1 px-2 pick-tool" data-key="${escapeHtml(t.key)}">
              Examinar...
            </button>
            ${t.manual_path ? `<button type="button" class="btn-ghost text-[11px] py-1 px-2 clear-tool" data-key="${escapeHtml(t.key)}">Auto</button>` : ""}
            ${t.official_url ? `<button type="button" class="btn-ghost text-[11px] p-1 open-official" data-key="${escapeHtml(t.key)}" title="Abrir fuente oficial"><i data-lucide="external-link" class="w-3.5 h-3.5"></i></button>` : ""}
          </div>
        </div>
        ${progressHtml}
      </div>`;
    })
    .join("");

  list.querySelectorAll(".install-tool").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const key = btn.dataset.key;
      state.installingTools.add(key);
      state.toolInstallStatus[key] = { phase: "resolve", message: "Iniciando descarga...", pct: 2 };
      renderSettingsTools();
      renderMissingBanner();
      const res = await api().install_tool(key);
      if (res && !res.ok && res.error) {
        state.installingTools.delete(key);
        showToast(res.error, "error");
        renderSettingsTools();
        renderMissingBanner();
      }
    });
  });

  list.querySelectorAll(".open-official").forEach((btn) => {
    btn.addEventListener("click", () => api().open_official_url(btn.dataset.key));
  });

  list.querySelectorAll(".pick-tool").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const res = await api().pick_tool_exe(btn.dataset.key);
      if (res && res.tools) {
        state.tools = res.tools;
        renderToolPills();
        renderActiveConsole();
        renderMissingBanner();
        renderSettingsTools();
        if (res.ok) showToast("Ruta de herramienta actualizada.", "ok");
      }
    });
  });

  list.querySelectorAll(".clear-tool").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const res = await api().clear_tool_exe(btn.dataset.key);
      if (res && res.tools) {
        state.tools = res.tools;
        renderToolPills();
        renderActiveConsole();
        renderMissingBanner();
        renderSettingsTools();
        showToast("Volviendo a detección automática.", "info");
      }
    });
  });
  refreshIcons();
}

function openSettingsModal() {
  renderSettingsTools();
  document.getElementById("settings-modal").classList.remove("hidden");
  refreshIcons();
}

function closeSettingsModal() {
  document.getElementById("settings-modal").classList.add("hidden");
}

function openConfirmModal(title, body, onAccept) {
  document.getElementById("confirm-title").textContent = title;
  document.getElementById("confirm-body").textContent = body;
  state.confirmAction = onAccept;
  document.getElementById("confirm-modal").classList.remove("hidden");
}

function closeConfirmModal() {
  state.confirmAction = null;
  document.getElementById("confirm-modal").classList.add("hidden");
}

// Eventos push enviados desde Python
window.__romforgeEvent = function (evt) {
  if (!evt || !evt.type) return;
  if (evt.type === "queue_updated") {
    state.queue = evt.data || [];
    renderQueue();
  } else if (evt.type === "item_updated") {
    const updated = evt.data;
    const idx = state.queue.findIndex((it) => it.id === updated.id);
    if (idx !== -1) state.queue[idx] = updated;
    else state.queue.push(updated);
    renderQueue();
  } else if (evt.type === "log") {
    state.logs.push(evt.data);
    appendLog(evt.data);
  } else if (evt.type === "run_state") {
    state.running = Boolean(evt.data && evt.data.running);
    renderQueue();
  } else if (evt.type === "tool_install_progress") {
    const info = evt.data || {};
    const key = info.tool_key;
    if (key) {
      state.toolInstallStatus[key] = info;
      if (info.done) {
        state.installingTools.delete(key);
        showToast(`${key}: ${info.message || (info.ok ? "Lista" : "Error")}`, info.ok ? "ok" : "error");
      } else {
        state.installingTools.add(key);
      }
      renderMissingBanner();
      if (!document.getElementById("settings-modal").classList.contains("hidden")) {
        renderSettingsTools();
      }
    }
  } else if (evt.type === "tools_updated") {
    state.tools = evt.data || state.tools;
    renderToolPills();
    renderActiveConsole();
    renderMissingBanner();
    if (!document.getElementById("settings-modal").classList.contains("hidden")) {
      renderSettingsTools();
    }
  }
};

function bindEvents() {
  document.getElementById("console-search").addEventListener("input", (e) => {
    state.search = e.target.value;
    renderSidebar();
  });

  document.querySelectorAll(".filter-tab").forEach((tab) => {
    tab.addEventListener("click", () => {
      state.filter = tab.dataset.filter;
      document.querySelectorAll(".filter-tab").forEach((t) => t.classList.remove("active"));
      tab.classList.add("active");
      renderSidebar();
    });
  });

  document.getElementById("btn-open-settings").addEventListener("click", openSettingsModal);
  document.getElementById("btn-close-settings").addEventListener("click", closeSettingsModal);
  document.getElementById("settings-modal").addEventListener("click", (e) => {
    if (e.target.id === "settings-modal") closeSettingsModal();
  });

  document.getElementById("btn-open-tools-dir").addEventListener("click", () => api().open_tools_folder());
  document.getElementById("btn-settings-open-tools").addEventListener("click", () => api().open_tools_folder());
  document.getElementById("btn-settings-install-all").addEventListener("click", triggerInstallMissing);
  document.getElementById("btn-banner-install-all").addEventListener("click", triggerInstallMissing);
  document.getElementById("btn-banner-configure").addEventListener("click", openSettingsModal);
  document.getElementById("btn-banner-dismiss").addEventListener("click", () => {
    state.bannerDismissed = true;
    renderMissingBanner();
  });
  document.getElementById("btn-settings-refresh").addEventListener("click", async () => {
    state.tools = await api().refresh_tools();
    renderToolPills();
    renderActiveConsole();
    renderMissingBanner();
    renderSettingsTools();
    showToast("Herramientas redetectadas.", "ok");
  });

  document.getElementById("btn-confirm-cancel").addEventListener("click", closeConfirmModal);
  document.getElementById("btn-confirm-accept").addEventListener("click", () => {
    const fn = state.confirmAction;
    closeConfirmModal();
    if (typeof fn === "function") fn();
  });

  const deleteToggle = document.getElementById("toggle-delete-original");
  deleteToggle.addEventListener("change", () => {
    if (deleteToggle.checked) {
      deleteToggle.checked = false;
      openConfirmModal(
        "Activar eliminación del original",
        "¿Confirmas que deseas eliminar automáticamente los archivos originales (incluyendo pistas de .cue/.gdi) después de cada conversión exitosa?",
        () => {
          state.deleteOriginal = true;
          state.deleteConfirmed = true;
          deleteToggle.checked = true;
        }
      );
    } else {
      state.deleteOriginal = false;
      state.deleteConfirmed = false;
    }
  });

  document.getElementById("btn-add-files").addEventListener("click", async () => {
    const conv = getActiveConversion();
    const res = await api().pick_input_files(
      state.activeConsoleId,
      state.activeConversionId,
      state.outputDir,
      getConvOptions(conv.id)
    );
    if (res && res.error) showToast(res.error, "warn");
    if (res && res.queue) {
      state.queue = res.queue;
      renderQueue();
    }
  });

  document.getElementById("btn-add-folder").addEventListener("click", async () => {
    const conv = getActiveConversion();
    const res = await api().pick_input_folder(
      state.activeConsoleId,
      state.activeConversionId,
      state.outputDir,
      getConvOptions(conv.id)
    );
    if (res && res.error) showToast(res.error, "warn");
    if (res && res.ok && res.added > 0) showToast(`Se añadieron ${res.added} archivo(s).`, "ok");
    if (res && res.queue) {
      state.queue = res.queue;
      renderQueue();
    }
  });

  document.getElementById("btn-pick-output").addEventListener("click", async () => {
    const res = await api().pick_output_folder();
    if (res && res.ok) {
      state.outputDir = res.path || "";
      renderOutputDir();
    }
  });

  document.getElementById("btn-clear-output").addEventListener("click", async () => {
    await api().clear_output_folder();
    state.outputDir = "";
    renderOutputDir();
  });

  document.getElementById("btn-open-output").addEventListener("click", async () => {
    const res = await api().open_output_folder(state.outputDir);
    if (res && !res.ok && res.error) showToast(res.error, "error");
  });

  document.getElementById("btn-clear-done").addEventListener("click", async () => {
    state.queue = (await api().clear_completed()) || [];
    renderQueue();
  });

  document.getElementById("btn-clear-queue").addEventListener("click", async () => {
    state.queue = (await api().clear_queue()) || [];
    renderQueue();
  });

  document.getElementById("btn-start").addEventListener("click", async () => {
    const conv = getActiveConversion();
    const currentOpts = Object.assign({}, getConvOptions(conv.id));
    if (state.deleteOldConfirmed) {
      currentOpts.delete_old_confirmed = true;
    }
    const res = await api().start_queue({
      output_dir: state.outputDir,
      conversion_id: conv.id,
      options: currentOpts,
      delete_original: state.deleteOriginal,
      delete_confirmed: state.deleteConfirmed,
    });
    if (res && !res.ok && res.error) {
      showToast(res.error, "error");
    }
  });

  document.getElementById("btn-cancel").addEventListener("click", async () => {
    await api().cancel_queue();
  });

  document.getElementById("btn-clear-logs").addEventListener("click", async () => {
    await api().clear_logs();
    state.logs = [];
    renderAllLogs();
  });

  document.getElementById("btn-copy-logs").addEventListener("click", async () => {
    const text = state.logs.map((l) => `[${l.ts}] ${l.text}`).join("\n");
    try {
      await navigator.clipboard.writeText(text);
      showToast("Logs copiados al portapapeles.", "ok");
    } catch {
      showToast("No se pudo copiar al portapapeles.", "warn");
    }
  });
}

async function triggerInstallMissing() {
  const res = await api().install_missing_tools();
  if (res && !res.ok && res.error) {
    showToast(res.error, "error");
    return;
  }
  if (res && res.count === 0) {
    showToast("Todas las herramientas ya están instaladas.", "ok");
    return;
  }
  if (res && Array.isArray(res.tools)) {
    res.tools.forEach((k) => {
      state.installingTools.add(k);
      state.toolInstallStatus[k] = { phase: "queued", message: "En cola...", pct: 0 };
    });
    renderMissingBanner();
    if (!document.getElementById("settings-modal").classList.contains("hidden")) {
      renderSettingsTools();
    }
    showToast(`Instalando ${res.count} herramienta(s)...`, "info");
  }
}

async function bootstrap() {
  try {
    const data = await api().get_bootstrap();
    state.consoles = data.catalog.consoles || [];
    state.conversions = data.catalog.conversions || {};
    state.tools = data.tools || {};
    state.toolsDir = data.tools_dir || "";
    state.config = data.config || {};
    state.outputDir = state.config.last_output_dir || "";
    state.queue = data.queue || [];
    state.logs = data.logs || [];
    state.running = Boolean(data.running);
    state.installingTools = new Set(data.installing_tools || []);

    if (state.consoles.length) {
      state.activeConsoleId = state.consoles[0].id;
      state.activeConversionId = state.consoles[0].conversions[0];
      applyAccent(state.consoles[0]);
    }

    renderToolPills();
    renderSidebar();
    renderActiveConsole();
    renderMissingBanner();
    renderOutputDir();
    renderQueue();
    renderAllLogs();
    bindEvents();

    if (data.smoke_mode) {
      await api().smoke_ready(
        true,
        `consoles=${state.consoles.length}, conversions=${Object.keys(state.conversions).length}, tools=${Object.keys(state.tools).length}`
      );
    }
  } catch (err) {
    console.error("ROMForge bootstrap error:", err);
    if (api() && api().smoke_ready) {
      await api().smoke_ready(false, String(err));
    }
  }
}

window.addEventListener("pywebviewready", bootstrap);
if (window.pywebview && window.pywebview.api) {
  bootstrap();
}
