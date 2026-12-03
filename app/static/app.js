(() => {
  const STORAGE_KEYS = {
    symbols: "sse_active_symbols_v2",
    columns: "sse_selected_columns_v3",
    watchlists: "sse_watchlists_v2",
    activeWatchlistId: "sse_active_watchlist_v1",
    columnSets: "sse_column_sets_v1",
    activeColumnSetId: "sse_active_column_set_v1",
    includeHeaders: "sse_include_headers_v1",
    revenueUnit: "sse_revenue_unit_v1",
  };

  const DEFAULT_SYMBOLS = ["BIDU", "AAPL", "MSFT", "NVDA"];

  const DEFAULT_WATCHLISTS = [
    { id: "wl-core", name: "Core Watchlist", symbols: ["BIDU", "AAPL", "MSFT", "NVDA", "JNJ"] },
    { id: "wl-tech", name: "Starter Tech", symbols: ["AAPL", "MSFT", "NVDA", "GOOGL", "AMZN", "META"] },
    { id: "wl-div", name: "Dividend Mix", symbols: ["SCHD", "JNJ", "KO", "O", "VOO"] },
  ];

  const NUMERIC_FORMATS = new Set([
    "currency",
    "percent",
    "number",
    "integer",
    "large_number",
    "large_integer",
  ]);

  const COLORED_PERCENT_KEYS = new Set([
    "change_pct",
    "perf_1w",
    "perf_1m",
    "perf_3m",
    "perf_6m",
    "perf_ytd",
    "perf_1y",
    "latest_qtr_surprise_pct",
    "price_target_upside",
  ]);

  const state = {
    schemaColumns: [],
    schemaPresets: [],
    selectedColumnKeys: [],
    symbols: [],
    watchlists: [],
    activeWatchlistId: null,
    editingWatchlistId: null,
    columnSets: [],
    activeColumnSetId: null,
    editingColumnSetId: null,
    columnSearchTerm: "",
    suggestions: [],
    highlightedIndex: -1,
    searchDebounceTimer: null,
    searchAbortController: null,
    lastResponse: null,
    loading: false,
    feedbackTimer: null,
  };

  const el = {
    demoBadge: document.getElementById("demoBadge"),
    demoBanner: document.getElementById("demoBanner"),
    symbolForm: document.getElementById("symbolForm"),
    symbolInput: document.getElementById("symbolInput"),
    autocompleteMenu: document.getElementById("autocompleteMenu"),
    getDataBtn: document.getElementById("getDataBtn"),
    clearSymbolsBtn: document.getElementById("clearSymbolsBtn"),
    symbolChips: document.getElementById("symbolChips"),
    // Watchlists
    watchlistButtons: document.getElementById("watchlistButtons"),
    updateWatchlistBtn: document.getElementById("updateWatchlistBtn"),
    newWatchlistBtn: document.getElementById("newWatchlistBtn"),
    resetWatchlistsBtn: document.getElementById("resetWatchlistsBtn"),
    watchlistEditorForm: document.getElementById("watchlistEditorForm"),
    watchlistNameInput: document.getElementById("watchlistNameInput"),
    watchlistSymbolsInput: document.getElementById("watchlistSymbolsInput"),
    useCurrentChipsBtn: document.getElementById("useCurrentChipsBtn"),
    deleteWatchlistEditorBtn: document.getElementById("deleteWatchlistEditorBtn"),
    cancelWatchlistEditorBtn: document.getElementById("cancelWatchlistEditorBtn"),
    // Column sets
    columnSetButtons: document.getElementById("columnSetButtons"),
    updateColumnSetBtn: document.getElementById("updateColumnSetBtn"),
    newColumnSetBtn: document.getElementById("newColumnSetBtn"),
    resetColumnSetsBtn: document.getElementById("resetColumnSetsBtn"),
    columnSetEditorForm: document.getElementById("columnSetEditorForm"),
    columnSetNameInput: document.getElementById("columnSetNameInput"),
    columnSetPreviewHint: document.getElementById("columnSetPreviewHint"),
    deleteColumnSetEditorBtn: document.getElementById("deleteColumnSetEditorBtn"),
    cancelColumnSetEditorBtn: document.getElementById("cancelColumnSetEditorBtn"),
    // Column picker
    columnsDetails: document.getElementById("columnsDetails"),
    columnCountHint: document.getElementById("columnCountHint"),
    columnSearchInput: document.getElementById("columnSearchInput"),
    columnsGrid: document.getElementById("columnsGrid"),
    selectAllColsBtn: document.getElementById("selectAllColsBtn"),
    resetColsBtn: document.getElementById("resetColsBtn"),
    // Table & export
    statusSummary: document.getElementById("statusSummary"),
    includeHeadersCheckbox: document.getElementById("includeHeadersCheckbox"),
    revenueUnitSelect: document.getElementById("revenueUnitSelect"),
    refreshBtn: document.getElementById("refreshBtn"),
    downloadCsvBtn: document.getElementById("downloadCsvBtn"),
    copyExcelBtn: document.getElementById("copyExcelBtn"),
    copyFeedback: document.getElementById("copyFeedback"),
    warningBanner: document.getElementById("warningBanner"),
    errorBanner: document.getElementById("errorBanner"),
    tableHead: document.getElementById("tableHead"),
    tableBody: document.getElementById("tableBody"),
  };

  function loadJson(key, fallback) {
    try {
      const raw = localStorage.getItem(key);
      return raw ? JSON.parse(raw) : fallback;
    } catch {
      return fallback;
    }
  }

  function saveJson(key, value) {
    try {
      localStorage.setItem(key, JSON.stringify(value));
    } catch {
      // Ignore storage quota errors in restricted browsing modes.
    }
  }

  function arraysEqual(a, b) {
    if (!Array.isArray(a) || !Array.isArray(b) || a.length !== b.length) return false;
    return a.every((val, idx) => val === b[idx]);
  }

  function parseSymbolTokens(rawText) {
    if (!rawText) return [];
    const parts = rawText.split(/[\s,;]+/);
    const valid = [];
    const seen = new Set();
    for (const part of parts) {
      const cleaned = part.trim().replace(/^\$+/, "").toUpperCase();
      if (!cleaned) continue;
      if (/^[A-Z0-9^][A-Z0-9.\-^=]{0,14}$/.test(cleaned) && !seen.has(cleaned)) {
        seen.add(cleaned);
        valid.push(cleaned);
      }
    }
    return valid;
  }

  function addSymbolsFromInput() {
    const raw = el.symbolInput.value.trim();
    if (!raw) return false;
    const incoming = parseSymbolTokens(raw);
    if (incoming.length === 0) {
      showError("No valid stock symbols found in input.");
      return false;
    }
    const existing = new Set(state.symbols);
    for (const sym of incoming) {
      if (!existing.has(sym)) {
        existing.add(sym);
        state.symbols.push(sym);
      }
    }
    el.symbolInput.value = "";
    closeAutocomplete();
    saveJson(STORAGE_KEYS.symbols, state.symbols);
    renderChips();
    renderWatchlists();
    return true;
  }

  // --- Symbol Autocomplete ---

  function getActiveSearchFragment(raw) {
    const match = raw.match(/^(.*[,;\n])\s*([^,;\n]*)$/);
    if (match) {
      return { prefix: match[1], query: match[2].trim() };
    }
    return { prefix: "", query: raw.trim() };
  }

  function closeAutocomplete() {
    state.suggestions = [];
    state.highlightedIndex = -1;
    el.autocompleteMenu.innerHTML = "";
    el.autocompleteMenu.classList.add("hidden");
    el.symbolInput.setAttribute("aria-expanded", "false");
  }

  function selectAutocompleteSuggestion(item) {
    if (!item || !item.symbol) return;
    const { prefix } = getActiveSearchFragment(el.symbolInput.value);
    const priorTokens = parseSymbolTokens(prefix);
    const toAdd = [...priorTokens, item.symbol];
    const existing = new Set(state.symbols);
    for (const sym of toAdd) {
      if (!existing.has(sym)) {
        existing.add(sym);
        state.symbols.push(sym);
      }
    }
    el.symbolInput.value = "";
    closeAutocomplete();
    saveJson(STORAGE_KEYS.symbols, state.symbols);
    renderChips();
    renderWatchlists();
    fetchAndRender(false);
    el.symbolInput.focus();
  }

  function renderAutocomplete() {
    el.autocompleteMenu.innerHTML = "";
    if (!state.suggestions || state.suggestions.length === 0) {
      closeAutocomplete();
      return;
    }

    const selectedSet = new Set(state.symbols);
    state.suggestions.forEach((item, index) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = `autocomplete-item${index === state.highlightedIndex ? " active" : ""}`;
      btn.setAttribute("role", "option");
      btn.setAttribute("aria-selected", index === state.highlightedIndex ? "true" : "false");

      const left = document.createElement("div");
      left.className = "autocomplete-left";

      const symSpan = document.createElement("span");
      symSpan.className = "autocomplete-sym";
      symSpan.textContent = item.symbol;

      const nameSpan = document.createElement("span");
      nameSpan.className = "autocomplete-name";
      nameSpan.textContent = item.name;

      left.append(symSpan, nameSpan);

      const meta = document.createElement("div");
      meta.className = "autocomplete-meta";
      if (selectedSet.has(item.symbol)) {
        const added = document.createElement("span");
        added.className = "autocomplete-added";
        added.textContent = "Added";
        meta.appendChild(added);
      }
      if (item.exchange) {
        const exch = document.createElement("span");
        exch.className = "tag-badge";
        exch.textContent = item.exchange;
        meta.appendChild(exch);
      }
      if (item.type) {
        const type = document.createElement("span");
        type.className = "tag-badge";
        type.textContent = item.type;
        meta.appendChild(type);
      }

      btn.append(left, meta);
      btn.addEventListener("mousedown", (event) => {
        event.preventDefault();
        selectAutocompleteSuggestion(item);
      });
      el.autocompleteMenu.appendChild(btn);
    });

    el.autocompleteMenu.classList.remove("hidden");
    el.symbolInput.setAttribute("aria-expanded", "true");
  }

  async function runAutocompleteSearch(query) {
    if (state.searchAbortController) {
      state.searchAbortController.abort();
    }
    const controller = new AbortController();
    state.searchAbortController = controller;

    try {
      const resp = await fetch(
        `/api/search?q=${encodeURIComponent(query)}&limit=8`,
        { signal: controller.signal }
      );
      if (!resp.ok) return;
      const payload = await resp.json();
      const { query: currentQuery } = getActiveSearchFragment(el.symbolInput.value);
      if (currentQuery.toLowerCase() !== query.toLowerCase()) return;
      state.suggestions = payload.results || [];
      state.highlightedIndex = state.suggestions.length > 0 ? 0 : -1;
      renderAutocomplete();
    } catch (err) {
      if (err && err.name !== "AbortError") {
        closeAutocomplete();
      }
    }
  }

  function renderChips() {
    el.symbolChips.innerHTML = "";
    if (state.symbols.length === 0) {
      const hint = document.createElement("span");
      hint.className = "muted";
      hint.textContent = "No symbols selected yet.";
      el.symbolChips.appendChild(hint);
      return;
    }
    for (const sym of state.symbols) {
      const chip = document.createElement("span");
      chip.className = "chip";

      const label = document.createElement("span");
      label.textContent = sym;

      const removeBtn = document.createElement("button");
      removeBtn.type = "button";
      removeBtn.className = "chip-remove";
      removeBtn.setAttribute("aria-label", `Remove ${sym}`);
      removeBtn.textContent = "×";
      removeBtn.addEventListener("click", () => {
        state.symbols = state.symbols.filter((item) => item !== sym);
        saveJson(STORAGE_KEYS.symbols, state.symbols);
        renderChips();
        renderWatchlists();
      });

      chip.append(label, removeBtn);
      el.symbolChips.appendChild(chip);
    }
  }

  // --- Editable Watchlists ---

  function openWatchlistEditor(listId) {
    state.editingWatchlistId = listId;
    if (listId) {
      const target = state.watchlists.find((w) => w.id === listId);
      if (!target) return;
      el.watchlistNameInput.value = target.name;
      el.watchlistSymbolsInput.value = target.symbols.join(", ");
      el.deleteWatchlistEditorBtn.classList.remove("hidden");
    } else {
      el.watchlistNameInput.value = "";
      el.watchlistSymbolsInput.value = state.symbols.join(", ");
      el.deleteWatchlistEditorBtn.classList.add("hidden");
    }
    el.watchlistEditorForm.classList.remove("hidden");
    el.watchlistNameInput.focus();
  }

  function closeWatchlistEditor() {
    state.editingWatchlistId = null;
    el.watchlistEditorForm.classList.add("hidden");
    el.watchlistNameInput.value = "";
    el.watchlistSymbolsInput.value = "";
  }

  function renderWatchlists() {
    el.watchlistButtons.innerHTML = "";

    for (const list of state.watchlists) {
      const pill = document.createElement("div");
      const isActive = list.id === state.activeWatchlistId;
      pill.className = `list-pill${isActive ? " active" : ""}`;

      const loadBtn = document.createElement("button");
      loadBtn.type = "button";
      loadBtn.className = "list-pill-load";
      loadBtn.textContent = list.name;
      loadBtn.title = list.symbols.join(", ");
      loadBtn.addEventListener("click", () => {
        state.activeWatchlistId = list.id;
        state.symbols = [...list.symbols];
        saveJson(STORAGE_KEYS.activeWatchlistId, state.activeWatchlistId);
        saveJson(STORAGE_KEYS.symbols, state.symbols);
        renderChips();
        renderWatchlists();
        fetchAndRender(false);
      });

      const editBtn = document.createElement("button");
      editBtn.type = "button";
      editBtn.className = "list-pill-edit";
      editBtn.textContent = "✎";
      editBtn.title = `Edit ${list.name}`;
      editBtn.setAttribute("aria-label", `Edit watchlist ${list.name}`);
      editBtn.addEventListener("click", () => openWatchlistEditor(list.id));

      pill.append(loadBtn, editBtn);
      el.watchlistButtons.appendChild(pill);
    }

    const activeList = state.watchlists.find((w) => w.id === state.activeWatchlistId);
    if (activeList && state.symbols.length > 0 && !arraysEqual(activeList.symbols, state.symbols)) {
      el.updateWatchlistBtn.textContent = `Update "${activeList.name}"`;
      el.updateWatchlistBtn.classList.remove("hidden");
    } else {
      el.updateWatchlistBtn.classList.add("hidden");
    }
  }

  // --- Editable Column Sets ---

  function updateColumnSetEditorHint() {
    el.columnSetPreviewHint.textContent = `Check or uncheck columns below (${state.selectedColumnKeys.length} selected), then click Save.`;
  }

  function openColumnSetEditor(setId) {
    state.editingColumnSetId = setId;
    if (setId) {
      const target = state.columnSets.find((s) => s.id === setId);
      if (!target) return;
      state.activeColumnSetId = target.id;
      saveJson(STORAGE_KEYS.activeColumnSetId, state.activeColumnSetId);
      applySelectedColumns(target.columns);
      el.columnSetNameInput.value = target.name;
      el.deleteColumnSetEditorBtn.classList.remove("hidden");
    } else {
      el.columnSetNameInput.value = "";
      el.deleteColumnSetEditorBtn.classList.add("hidden");
    }
    el.columnsDetails.open = true;
    updateColumnSetEditorHint();
    el.columnSetEditorForm.classList.remove("hidden");
    el.columnSetNameInput.focus();
  }

  function closeColumnSetEditor() {
    state.editingColumnSetId = null;
    el.columnSetEditorForm.classList.add("hidden");
    el.columnSetNameInput.value = "";
  }

  function applySelectedColumns(keys) {
    const validSet = new Set(state.schemaColumns.map((c) => c.key));
    const filtered = state.schemaColumns
      .filter((c) => keys.includes(c.key) && validSet.has(c.key))
      .map((c) => c.key);
    if (filtered.length === 0) return;

    state.selectedColumnKeys = filtered;
    saveJson(STORAGE_KEYS.columns, state.selectedColumnKeys);
    renderColumnsPicker();
    renderColumnSets();
    if (!el.columnSetEditorForm.classList.contains("hidden")) {
      updateColumnSetEditorHint();
    }
    if (state.symbols.length > 0) {
      fetchAndRender(false);
    }
  }

  function renderColumnSets() {
    el.columnSetButtons.innerHTML = "";

    for (const colSet of state.columnSets) {
      const pill = document.createElement("div");
      const isActive = colSet.id === state.activeColumnSetId;
      pill.className = `list-pill${isActive ? " active" : ""}`;

      const loadBtn = document.createElement("button");
      loadBtn.type = "button";
      loadBtn.className = "list-pill-load";
      loadBtn.textContent = colSet.name;
      loadBtn.title = `${colSet.columns.length} columns`;
      loadBtn.addEventListener("click", () => {
        state.activeColumnSetId = colSet.id;
        saveJson(STORAGE_KEYS.activeColumnSetId, state.activeColumnSetId);
        applySelectedColumns(colSet.columns);
      });

      const editBtn = document.createElement("button");
      editBtn.type = "button";
      editBtn.className = "list-pill-edit";
      editBtn.textContent = "✎";
      editBtn.title = `Edit ${colSet.name}`;
      editBtn.setAttribute("aria-label", `Edit column set ${colSet.name}`);
      editBtn.addEventListener("click", () => openColumnSetEditor(colSet.id));

      pill.append(loadBtn, editBtn);
      el.columnSetButtons.appendChild(pill);
    }

    const activeSet = state.columnSets.find((s) => s.id === state.activeColumnSetId);
    if (activeSet && !arraysEqual(activeSet.columns, state.selectedColumnKeys)) {
      el.updateColumnSetBtn.textContent = `Update "${activeSet.name}"`;
      el.updateColumnSetBtn.classList.remove("hidden");
    } else {
      el.updateColumnSetBtn.classList.add("hidden");
    }
  }

  // --- Column Picker ---

  function updateColumnHint() {
    const total = state.schemaColumns.length;
    const count = state.selectedColumnKeys.length;
    el.columnCountHint.textContent = `(${count} of ${total} selected)`;
  }

  function renderColumnsPicker() {
    el.columnsGrid.innerHTML = "";
    const term = state.columnSearchTerm.trim().toLowerCase();
    const groups = new Map();

    for (const col of state.schemaColumns) {
      if (
        term &&
        !col.label.toLowerCase().includes(term) &&
        !col.key.toLowerCase().includes(term) &&
        !col.group.toLowerCase().includes(term)
      ) {
        continue;
      }
      if (!groups.has(col.group)) groups.set(col.group, []);
      groups.get(col.group).push(col);
    }

    const selectedSet = new Set(state.selectedColumnKeys);
    for (const [groupName, cols] of groups.entries()) {
      const box = document.createElement("div");
      box.className = "col-group";

      const header = document.createElement("div");
      header.className = "col-group-header";

      const heading = document.createElement("h3");
      heading.className = "col-group-title";
      heading.textContent = groupName;

      const toggles = document.createElement("div");
      toggles.className = "col-group-toggles";

      const allBtn = document.createElement("button");
      allBtn.type = "button";
      allBtn.className = "link-btn";
      allBtn.textContent = "All";
      allBtn.addEventListener("click", () => {
        const nextSet = new Set(state.selectedColumnKeys);
        for (const c of cols) nextSet.add(c.key);
        applySelectedColumns(Array.from(nextSet));
      });

      const noneBtn = document.createElement("button");
      noneBtn.type = "button";
      noneBtn.className = "link-btn";
      noneBtn.textContent = "None";
      noneBtn.addEventListener("click", () => {
        const groupKeys = new Set(cols.map((c) => c.key));
        const next = state.selectedColumnKeys.filter((k) => !groupKeys.has(k));
        if (next.length === 0) {
          showError("Keep at least one column selected.");
          return;
        }
        applySelectedColumns(next);
      });

      toggles.append(allBtn, noneBtn);
      header.append(heading, toggles);
      box.appendChild(header);

      for (const col of cols) {
        const label = document.createElement("label");
        label.className = "col-check";
        label.title = col.description || col.label;

        const checkbox = document.createElement("input");
        checkbox.type = "checkbox";
        checkbox.checked = selectedSet.has(col.key);
        checkbox.addEventListener("change", () => {
          const nextSet = new Set(state.selectedColumnKeys);
          if (checkbox.checked) {
            nextSet.add(col.key);
          } else {
            nextSet.delete(col.key);
          }
          if (nextSet.size === 0) {
            checkbox.checked = true;
            return;
          }
          applySelectedColumns(Array.from(nextSet));
        });

        const text = document.createElement("span");
        text.textContent = col.label;
        label.append(checkbox, text);
        box.appendChild(label);
      }
      el.columnsGrid.appendChild(box);
    }
    updateColumnHint();
  }

  // --- Formatting & Export ---

  function formatShortNumber(num, prefix = "") {
    const abs = Math.abs(num);
    const sign = num < 0 ? "-" : "";
    if (abs >= 1e12) return `${sign}${prefix}${(abs / 1e12).toFixed(2)}T`;
    if (abs >= 1e9) return `${sign}${prefix}${(abs / 1e9).toFixed(2)}B`;
    if (abs >= 1e6) return `${sign}${prefix}${(abs / 1e6).toFixed(2)}M`;
    return `${sign}${prefix}${Math.round(abs).toLocaleString()}`;
  }

  function formatDisplayValue(value, fmt) {
    if (value === null || value === undefined || value === "") return "—";
    if (fmt === "currency") {
      return `$${Number(value).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
    }
    if (fmt === "percent") {
      const pct = Number(value) * 100;
      return `${pct.toFixed(2)}%`;
    }
    if (fmt === "number") {
      return Number(value).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
    }
    if (fmt === "integer") {
      return Math.round(Number(value)).toLocaleString();
    }
    if (fmt === "large_number") {
      return formatShortNumber(Number(value), "$");
    }
    if (fmt === "large_integer") {
      return formatShortNumber(Number(value), "");
    }
    return String(value);
  }

  // Must stay aligned with app/services/export.py format_excel_value()
  function formatExcelValue(value, fmt, revenueUnit = "raw") {
    if (value === null || value === undefined) return "";
    if (fmt === "percent") {
      return `${(Number(value) * 100).toFixed(2)}%`;
    }
    if (fmt === "currency" || fmt === "number") {
      return Number(value).toFixed(2);
    }
    if (fmt === "integer" || fmt === "large_integer") {
      return String(Math.round(Number(value)));
    }
    if (fmt === "large_number") {
      const num = Number(value);
      if (revenueUnit === "billions") return (num / 1e9).toFixed(2);
      if (revenueUnit === "short") return formatShortNumber(num, "$").replace(/,/g, "");
      return String(Math.round(num));
    }
    return String(value).replace(/[\t\r\n]+/g, " ").trim();
  }

  function buildTsv(data, includeHeaders, revenueUnit) {
    const lines = [];
    if (includeHeaders) {
      lines.push(data.columns.map((c) => c.label).join("\t"));
    }
    for (const row of data.rows) {
      const cells = data.columns.map((col) =>
        formatExcelValue(row.values?.[col.key], col.format, revenueUnit)
      );
      lines.push(cells.join("\t"));
    }
    return lines.join("\r\n");
  }

  function csvEscape(cell) {
    if (/[",\r\n]/.test(cell)) {
      return `"${cell.replace(/"/g, '""')}"`;
    }
    return cell;
  }

  function buildCsv(data, includeHeaders, revenueUnit) {
    const lines = [];
    if (includeHeaders) {
      lines.push(data.columns.map((c) => csvEscape(c.label)).join(","));
    }
    for (const row of data.rows) {
      const cells = data.columns.map((col) =>
        csvEscape(formatExcelValue(row.values?.[col.key], col.format, revenueUnit))
      );
      lines.push(cells.join(","));
    }
    return `${lines.join("\r\n")}\r\n`;
  }

  function showError(msg) {
    if (!msg) {
      el.errorBanner.classList.add("hidden");
      el.errorBanner.textContent = "";
      return;
    }
    el.errorBanner.textContent = msg;
    el.errorBanner.classList.remove("hidden");
  }

  function showWarning(msg) {
    if (!msg) {
      el.warningBanner.classList.add("hidden");
      el.warningBanner.textContent = "";
      return;
    }
    el.warningBanner.textContent = msg;
    el.warningBanner.classList.remove("hidden");
  }

  function renderTable(data) {
    el.tableHead.innerHTML = "";
    el.tableBody.innerHTML = "";

    if (!data || !data.rows || data.rows.length === 0) {
      const tr = document.createElement("tr");
      const td = document.createElement("td");
      td.className = "empty-state";
      td.textContent = "Add symbols above and click Get Data.";
      tr.appendChild(td);
      el.tableBody.appendChild(tr);
      el.copyExcelBtn.disabled = true;
      el.downloadCsvBtn.disabled = true;
      return;
    }

    const headRow = document.createElement("tr");
    for (const col of data.columns) {
      const th = document.createElement("th");
      th.textContent = col.label;
      if (NUMERIC_FORMATS.has(col.format)) th.className = "num";
      headRow.appendChild(th);
    }
    el.tableHead.appendChild(headRow);

    const erroredSymbols = [];
    for (const row of data.rows) {
      const tr = document.createElement("tr");
      if (!row.ok) erroredSymbols.push(`${row.symbol} (${row.error || "failed"})`);

      for (const col of data.columns) {
        const td = document.createElement("td");
        const raw = row.values?.[col.key];
        if (NUMERIC_FORMATS.has(col.format)) td.classList.add("num");

        if (!row.ok && col.key !== "symbol") {
          if (col.key === data.columns.find((c) => c.key !== "symbol")?.key) {
            td.className = "row-error";
            td.textContent = row.error || "Error";
          } else {
            td.textContent = "—";
          }
          tr.appendChild(td);
          continue;
        }

        if (col.key === "symbol") {
          td.classList.add("cell-symbol");
          td.textContent = raw || row.symbol;
        } else {
          td.textContent = formatDisplayValue(raw, col.format);
          if (COLORED_PERCENT_KEYS.has(col.key) && typeof raw === "number") {
            if (raw > 0) td.classList.add("cell-pos");
            else if (raw < 0) td.classList.add("cell-neg");
          }
        }
        tr.appendChild(td);
      }
      el.tableBody.appendChild(tr);
    }

    const warnings = [];
    if (data.invalid_symbols && data.invalid_symbols.length > 0) {
      warnings.push(`Skipped invalid symbols: ${data.invalid_symbols.join(", ")}`);
    }
    if (erroredSymbols.length > 0) {
      warnings.push(`Some symbols had errors: ${erroredSymbols.join("; ")}`);
    }
    showWarning(warnings.join(" • "));

    const updatedTime = new Date(data.fetched_at).toLocaleTimeString([], {
      hour: "numeric",
      minute: "2-digit",
    });
    el.statusSummary.textContent = `${data.rows.length} symbol${data.rows.length === 1 ? "" : "s"} • ${data.columns.length} cols • Updated ${updatedTime}`;
    el.copyExcelBtn.disabled = false;
    el.downloadCsvBtn.disabled = false;
  }

  function setLoading(isLoading) {
    state.loading = isLoading;
    el.getDataBtn.disabled = isLoading;
    el.refreshBtn.disabled = isLoading;
    if (isLoading) {
      el.statusSummary.textContent = "Loading...";
    }
  }

  async function fetchAndRender(forceRefresh) {
    if (state.symbols.length === 0) {
      state.lastResponse = null;
      renderTable(null);
      el.statusSummary.textContent = "Add symbols above";
      showWarning("");
      showError("");
      return;
    }

    showError("");
    setLoading(true);
    try {
      const response = await fetch("/api/data", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          symbols: state.symbols,
          columns: state.selectedColumnKeys,
          force_refresh: Boolean(forceRefresh),
        }),
      });
      const payload = await response.json();
      if (!response.ok) {
        throw new Error(payload.detail || "Failed to fetch stock data.");
      }
      state.lastResponse = payload;
      renderTable(payload);
    } catch (err) {
      showError(err.message || "Unexpected error while loading data.");
      el.statusSummary.textContent = "Error loading data";
    } finally {
      setLoading(false);
    }
  }

  async function copyToClipboard(text) {
    if (navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(text);
      return;
    }
    const area = document.createElement("textarea");
    area.value = text;
    area.setAttribute("readonly", "");
    area.style.position = "fixed";
    area.style.left = "-9999px";
    document.body.appendChild(area);
    area.select();
    const ok = document.execCommand("copy");
    document.body.removeChild(area);
    if (!ok) throw new Error("Clipboard copy was blocked by the browser.");
  }

  function showCopyToast() {
    el.copyFeedback.classList.remove("hidden");
    if (state.feedbackTimer) clearTimeout(state.feedbackTimer);
    state.feedbackTimer = setTimeout(() => {
      el.copyFeedback.classList.add("hidden");
    }, 3200);
  }

  function bindEvents() {
    el.symbolInput.addEventListener("input", () => {
      if (state.searchDebounceTimer) clearTimeout(state.searchDebounceTimer);
      const { query } = getActiveSearchFragment(el.symbolInput.value);
      const cleanQ = query.replace(/^\$+/, "");
      if (!cleanQ) {
        closeAutocomplete();
        return;
      }
      state.searchDebounceTimer = setTimeout(() => {
        runAutocompleteSearch(cleanQ);
      }, 180);
    });

    el.symbolInput.addEventListener("keydown", (event) => {
      if (el.autocompleteMenu.classList.contains("hidden") || state.suggestions.length === 0) {
        return;
      }
      if (event.key === "ArrowDown") {
        event.preventDefault();
        state.highlightedIndex = (state.highlightedIndex + 1) % state.suggestions.length;
        renderAutocomplete();
      } else if (event.key === "ArrowUp") {
        event.preventDefault();
        state.highlightedIndex =
          (state.highlightedIndex - 1 + state.suggestions.length) % state.suggestions.length;
        renderAutocomplete();
      } else if (event.key === "Escape") {
        event.preventDefault();
        closeAutocomplete();
      } else if (event.key === "Enter" && state.highlightedIndex >= 0) {
        event.preventDefault();
        selectAutocompleteSuggestion(state.suggestions[state.highlightedIndex]);
      }
    });

    document.addEventListener("click", (event) => {
      if (!el.symbolForm.contains(event.target)) {
        closeAutocomplete();
      }
    });

    el.symbolForm.addEventListener("submit", (event) => {
      event.preventDefault();
      closeAutocomplete();
      const added = addSymbolsFromInput();
      if (added || state.symbols.length > 0) {
        fetchAndRender(false);
      }
    });

    el.getDataBtn.addEventListener("click", () => {
      addSymbolsFromInput();
      fetchAndRender(false);
    });

    el.clearSymbolsBtn.addEventListener("click", () => {
      state.symbols = [];
      state.lastResponse = null;
      el.symbolInput.value = "";
      saveJson(STORAGE_KEYS.symbols, state.symbols);
      renderChips();
      renderWatchlists();
      renderTable(null);
      showWarning("");
      showError("");
      el.statusSummary.textContent = "Cleared";
    });

    // Watchlist editor events
    el.newWatchlistBtn.addEventListener("click", () => {
      showError("");
      openWatchlistEditor(null);
    });

    el.useCurrentChipsBtn.addEventListener("click", () => {
      el.watchlistSymbolsInput.value = state.symbols.join(", ");
    });

    el.cancelWatchlistEditorBtn.addEventListener("click", closeWatchlistEditor);

    el.updateWatchlistBtn.addEventListener("click", () => {
      const target = state.watchlists.find((w) => w.id === state.activeWatchlistId);
      if (!target || state.symbols.length === 0) return;
      target.symbols = [...state.symbols];
      saveJson(STORAGE_KEYS.watchlists, state.watchlists);
      renderWatchlists();
    });

    el.resetWatchlistsBtn.addEventListener("click", () => {
      state.watchlists = DEFAULT_WATCHLISTS.map((w) => ({ ...w, symbols: [...w.symbols] }));
      state.activeWatchlistId = state.watchlists[0].id;
      saveJson(STORAGE_KEYS.watchlists, state.watchlists);
      saveJson(STORAGE_KEYS.activeWatchlistId, state.activeWatchlistId);
      closeWatchlistEditor();
      renderWatchlists();
    });

    el.watchlistEditorForm.addEventListener("submit", (event) => {
      event.preventDefault();
      const name = el.watchlistNameInput.value.trim();
      const parsed = parseSymbolTokens(el.watchlistSymbolsInput.value);
      if (!name || parsed.length === 0) {
        showError("Watchlist requires a name and at least one valid symbol.");
        return;
      }
      showError("");

      if (state.editingWatchlistId) {
        const target = state.watchlists.find((w) => w.id === state.editingWatchlistId);
        if (target) {
          target.name = name;
          target.symbols = parsed;
          if (state.activeWatchlistId === target.id) {
            state.symbols = [...parsed];
            saveJson(STORAGE_KEYS.symbols, state.symbols);
            renderChips();
            fetchAndRender(false);
          }
        }
      } else {
        const newId = `wl-${Date.now()}`;
        state.watchlists.push({ id: newId, name, symbols: parsed });
        state.activeWatchlistId = newId;
        state.symbols = [...parsed];
        saveJson(STORAGE_KEYS.activeWatchlistId, newId);
        saveJson(STORAGE_KEYS.symbols, state.symbols);
        renderChips();
        fetchAndRender(false);
      }

      saveJson(STORAGE_KEYS.watchlists, state.watchlists);
      closeWatchlistEditor();
      renderWatchlists();
    });

    el.deleteWatchlistEditorBtn.addEventListener("click", () => {
      if (!state.editingWatchlistId) return;
      state.watchlists = state.watchlists.filter((w) => w.id !== state.editingWatchlistId);
      if (state.activeWatchlistId === state.editingWatchlistId) {
        state.activeWatchlistId = null;
        saveJson(STORAGE_KEYS.activeWatchlistId, null);
      }
      saveJson(STORAGE_KEYS.watchlists, state.watchlists);
      closeWatchlistEditor();
      renderWatchlists();
    });

    // Column set editor events
    el.newColumnSetBtn.addEventListener("click", () => {
      showError("");
      openColumnSetEditor(null);
    });

    el.cancelColumnSetEditorBtn.addEventListener("click", closeColumnSetEditor);

    el.updateColumnSetBtn.addEventListener("click", () => {
      const target = state.columnSets.find((s) => s.id === state.activeColumnSetId);
      if (!target || state.selectedColumnKeys.length === 0) return;
      target.columns = [...state.selectedColumnKeys];
      saveJson(STORAGE_KEYS.columnSets, state.columnSets);
      renderColumnSets();
    });

    el.resetColumnSetsBtn.addEventListener("click", () => {
      state.columnSets = state.schemaPresets.map((p) => ({ ...p, columns: [...p.columns] }));
      state.activeColumnSetId = state.columnSets[0]?.id || null;
      saveJson(STORAGE_KEYS.columnSets, state.columnSets);
      saveJson(STORAGE_KEYS.activeColumnSetId, state.activeColumnSetId);
      closeColumnSetEditor();
      if (state.columnSets[0]) {
        applySelectedColumns(state.columnSets[0].columns);
      } else {
        renderColumnSets();
      }
    });

    el.columnSetEditorForm.addEventListener("submit", (event) => {
      event.preventDefault();
      const name = el.columnSetNameInput.value.trim();
      if (!name || state.selectedColumnKeys.length === 0) {
        showError("Column set requires a name and at least one selected column.");
        return;
      }
      showError("");

      if (state.editingColumnSetId) {
        const target = state.columnSets.find((s) => s.id === state.editingColumnSetId);
        if (target) {
          target.name = name;
          target.columns = [...state.selectedColumnKeys];
          state.activeColumnSetId = target.id;
          saveJson(STORAGE_KEYS.activeColumnSetId, target.id);
        }
      } else {
        const newId = `cs-${Date.now()}`;
        state.columnSets.push({
          id: newId,
          name,
          columns: [...state.selectedColumnKeys],
        });
        state.activeColumnSetId = newId;
        saveJson(STORAGE_KEYS.activeColumnSetId, newId);
      }

      saveJson(STORAGE_KEYS.columnSets, state.columnSets);
      closeColumnSetEditor();
      renderColumnSets();
    });

    el.deleteColumnSetEditorBtn.addEventListener("click", () => {
      if (!state.editingColumnSetId) return;
      state.columnSets = state.columnSets.filter((s) => s.id !== state.editingColumnSetId);
      if (state.activeColumnSetId === state.editingColumnSetId) {
        state.activeColumnSetId = null;
        saveJson(STORAGE_KEYS.activeColumnSetId, null);
      }
      saveJson(STORAGE_KEYS.columnSets, state.columnSets);
      closeColumnSetEditor();
      renderColumnSets();
    });

    // Column search and quick buttons
    el.columnSearchInput.addEventListener("input", () => {
      state.columnSearchTerm = el.columnSearchInput.value;
      renderColumnsPicker();
    });

    el.selectAllColsBtn.addEventListener("click", () => {
      state.activeColumnSetId = "all";
      saveJson(STORAGE_KEYS.activeColumnSetId, "all");
      applySelectedColumns(state.schemaColumns.map((c) => c.key));
    });

    el.resetColsBtn.addEventListener("click", () => {
      state.activeColumnSetId = "dad-collection";
      saveJson(STORAGE_KEYS.activeColumnSetId, "dad-collection");
      applySelectedColumns(
        state.schemaColumns.filter((c) => c.default_visible !== false).map((c) => c.key)
      );
    });

    el.includeHeadersCheckbox.addEventListener("change", () => {
      saveJson(STORAGE_KEYS.includeHeaders, el.includeHeadersCheckbox.checked);
    });

    el.revenueUnitSelect.addEventListener("change", () => {
      saveJson(STORAGE_KEYS.revenueUnit, el.revenueUnitSelect.value);
    });

    el.refreshBtn.addEventListener("click", () => {
      addSymbolsFromInput();
      fetchAndRender(true);
    });

    el.copyExcelBtn.addEventListener("click", async () => {
      if (!state.lastResponse) return;
      const tsv = buildTsv(
        state.lastResponse,
        el.includeHeadersCheckbox.checked,
        el.revenueUnitSelect.value
      );
      try {
        await copyToClipboard(tsv);
        showCopyToast();
      } catch (err) {
        showError(err.message || "Could not copy to clipboard.");
      }
    });

    el.downloadCsvBtn.addEventListener("click", () => {
      if (!state.lastResponse) return;
      const csv = buildCsv(
        state.lastResponse,
        el.includeHeadersCheckbox.checked,
        el.revenueUnitSelect.value
      );
      const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = "stock-data.csv";
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      URL.revokeObjectURL(url);
    });
  }

  async function init() {
    bindEvents();
    el.copyExcelBtn.disabled = true;
    el.downloadCsvBtn.disabled = true;

    const savedHeaders = loadJson(STORAGE_KEYS.includeHeaders, true);
    el.includeHeadersCheckbox.checked = Boolean(savedHeaders);

    const savedRevUnit = loadJson(STORAGE_KEYS.revenueUnit, "raw");
    if (["raw", "billions", "short"].includes(savedRevUnit)) {
      el.revenueUnitSelect.value = savedRevUnit;
    }

    const savedWatchlists = loadJson(STORAGE_KEYS.watchlists, null);
    state.watchlists = Array.isArray(savedWatchlists) && savedWatchlists.length > 0
      ? savedWatchlists
      : DEFAULT_WATCHLISTS.map((w) => ({ ...w, symbols: [...w.symbols] }));
    state.activeWatchlistId = loadJson(STORAGE_KEYS.activeWatchlistId, state.watchlists[0]?.id || null);

    // Migrate any legacy default watchlist naming in localStorage
    let watchlistsMigrated = false;
    state.watchlists = state.watchlists.map((w) => {
      if (w.id === "wl-dad" || w.name === "Dad's Sample") {
        watchlistsMigrated = true;
        if (state.activeWatchlistId === w.id) {
          state.activeWatchlistId = "wl-core";
        }
        return { ...w, id: "wl-core", name: "Core Watchlist" };
      }
      return w;
    });
    if (watchlistsMigrated) {
      saveJson(STORAGE_KEYS.watchlists, state.watchlists);
      saveJson(STORAGE_KEYS.activeWatchlistId, state.activeWatchlistId);
    }

    const savedSymbols = loadJson(STORAGE_KEYS.symbols, null);
    state.symbols = Array.isArray(savedSymbols) && savedSymbols.length > 0
      ? savedSymbols
      : [...DEFAULT_SYMBOLS];

    renderChips();
    renderWatchlists();

    try {
      const res = await fetch("/api/schema");
      if (!res.ok) throw new Error("Failed to load column schema.");
      const schema = await res.json();

      if (schema.demo_mode) {
        el.demoBadge.classList.remove("hidden");
        el.demoBanner.classList.remove("hidden");
      }

      state.schemaColumns = schema.columns || [];
      state.schemaPresets = schema.presets || [];

      const validKeys = new Set(state.schemaColumns.map((c) => c.key));
      const savedColumnSets = loadJson(STORAGE_KEYS.columnSets, null);
      if (Array.isArray(savedColumnSets) && savedColumnSets.length > 0) {
        state.columnSets = savedColumnSets;
      } else {
        state.columnSets = state.schemaPresets.map((p) => ({
          id: p.id,
          name: p.name,
          columns: [...p.columns],
        }));
      }
      state.activeColumnSetId = loadJson(STORAGE_KEYS.activeColumnSetId, "dad-collection");

      // Migrate legacy preset naming to Dad Collection in localStorage
      let colSetsMigrated = false;
      state.columnSets = state.columnSets.map((s) => {
        if (s.id === "dads-core" || s.name === "Dad's Core (17)") {
          colSetsMigrated = true;
          if (state.activeColumnSetId === s.id) {
            state.activeColumnSetId = "dad-collection";
          }
          return { ...s, id: "dad-collection", name: "Dad Collection" };
        }
        return s;
      });
      if (state.activeColumnSetId === "dads-core") {
        state.activeColumnSetId = "dad-collection";
        colSetsMigrated = true;
      }
      if (colSetsMigrated) {
        saveJson(STORAGE_KEYS.columnSets, state.columnSets);
        saveJson(STORAGE_KEYS.activeColumnSetId, state.activeColumnSetId);
      }

      const savedCols = loadJson(STORAGE_KEYS.columns, null);
      const filteredSaved = Array.isArray(savedCols)
        ? savedCols.filter((k) => validKeys.has(k))
        : [];

      state.selectedColumnKeys = filteredSaved.length > 0
        ? filteredSaved
        : state.schemaColumns.filter((c) => c.default_visible !== false).map((c) => c.key);

      renderColumnsPicker();
      renderColumnSets();
      if (state.symbols.length > 0) {
        await fetchAndRender(false);
      }
    } catch (err) {
      showError(err.message || "Could not initialize application.");
    }
  }

  document.addEventListener("DOMContentLoaded", init);
})();
