// Trends module (extracted from app.js)
// Relies on globals defined in app.js (historySpark, checkinDateEl, setActiveTab, etc).

let floatingTipEl = null;
let floatingTipTarget = null;
let floatingTipText = "";

function bindFloatingTip(targetEl, getText) {
  if (!targetEl) return;
  const textFn =
    typeof getText === "function"
      ? getText
      : () => (targetEl?.dataset ? targetEl.dataset.tip || "" : "");
  const show = () => showFloatingTip(targetEl, textFn());
  targetEl.addEventListener("mouseenter", show);
  targetEl.addEventListener("mouseleave", hideFloatingTip);
  targetEl.addEventListener("focus", show);
  targetEl.addEventListener("blur", hideFloatingTip);
}

function ensureFloatingTip() {
  if (floatingTipEl) return floatingTipEl;
  const el = document.createElement("div");
  el.className = "floating-tip";
  el.setAttribute("role", "tooltip");
  el.setAttribute("aria-hidden", "true");
  document.body.appendChild(el);
  floatingTipEl = el;
  // Hide on global interactions that would otherwise leave it dangling.
  window.addEventListener("scroll", hideFloatingTip, { passive: true });
  window.addEventListener("resize", hideFloatingTip, { passive: true });
  document.addEventListener("pointerdown", hideFloatingTip, { capture: true, passive: true });
  return el;
}

function positionFloatingTip() {
  const el = ensureFloatingTip();
  const target = floatingTipTarget;
  if (!target || !floatingTipText) return;
  el.textContent = floatingTipText;
  el.classList.add("show");
  el.setAttribute("aria-hidden", "false");

  // Position after layout so we can clamp to viewport.
  requestAnimationFrame(() => {
    if (!floatingTipTarget) return;
    const r = floatingTipTarget.getBoundingClientRect();
    const tr = el.getBoundingClientRect();
    const pad = 10;

    let left = r.left + r.width / 2 - tr.width / 2;
    left = Math.max(pad, Math.min(left, window.innerWidth - pad - tr.width));

    // Prefer above; if near the top, place below.
    let top = r.top - tr.height - 10;
    let below = false;
    if (top < pad) {
      top = r.bottom + 10;
      below = true;
    }
    el.classList.toggle("below", below);
    el.style.left = `${Math.round(left)}px`;
    el.style.top = `${Math.round(top)}px`;
  });
}

function showFloatingTip(targetEl, text) {
  if (!targetEl || !text) return;
  floatingTipTarget = targetEl;
  floatingTipText = String(text);
  positionFloatingTip();
}

function hideFloatingTip() {
  if (!floatingTipEl) return;
  floatingTipEl.classList.remove("show");
  floatingTipEl.setAttribute("aria-hidden", "true");
  floatingTipEl.style.left = "-9999px";
  floatingTipEl.style.top = "-9999px";
  floatingTipTarget = null;
  floatingTipText = "";
}

function renderHistory(items = []) {
  clearEl(historySpark);

  const clamp = (v, min, max) => Math.min(Math.max(v, min), max);
  const HISTORY_MAX_TIME = 180;

  const safeDateFrom = (entry) => {
    const cd = entry?.checkin_date;
    if (cd && typeof cd === "string" && cd.length >= 10) return cd.slice(0, 10);
    const ts = entry?.timestamp;
    if (ts && typeof ts === "string" && ts.length >= 10) return ts.slice(0, 10);
    return "";
  };
  const safeTimeFrom = (entry) => {
    const ts = entry?.timestamp;
    if (ts && typeof ts === "string" && ts.length >= 16) return ts.slice(11, 16);
    return "";
  };

  const jumpToEntry = (entry) => {
    const dateStr = safeDateFrom(entry);
    const timeStr = safeTimeFrom(entry);
    if (checkinDateEl && dateStr) {
      checkinDateEl.value = dateStr;
      checkinDateEl.dispatchEvent(new Event("change", { bubbles: true }));
    }
    if (typeof setCheckinTime === "function" && timeStr) {
      try {
        setCheckinTime(timeStr, { triggerLoad: true });
      } catch (e) {
        // ignore
      }
    }
    setActiveTab("home");
  };

  const computeReadiness = (st) => {
    const energyMap = { low: 35, ok: 70, high: 95 };
    const sleepMap = { poor: 35, ok: 70, great: 95 };
    const stressMap = { low: 90, med: 65, high: 35 };
    const crampsMap = { none: 100, mild: 85, moderate: 65, high: 40 };
    const bleedingMap = { none: 100, light: 90, medium: 75, heavy: 55 };
    const e = energyMap[st?.energy] ?? 70;
    const s = sleepMap[st?.sleep] ?? 70;
    const t = stressMap[st?.stress] ?? 65;
    const c = crampsMap[st?.cramps] ?? 100;
    const b = bleedingMap[st?.bleeding] ?? 100;
    const raw = 0.35 * e + 0.30 * s + 0.20 * t + 0.10 * c + 0.05 * b;
    const pct = clamp(Math.round(raw), 0, 100);
    const label = pct >= 78 ? "Go for it" : pct >= 60 ? "Steady" : pct >= 42 ? "Gentle" : "Rest";
    return { pct, label };
  };

  const summarizeCounts = (entries, field, allowed) => {
    const counts = Object.fromEntries(allowed.map((k) => [k, 0]));
    entries.forEach((e) => {
      const v = e?.user_state?.[field];
      if (v && Object.prototype.hasOwnProperty.call(counts, v)) counts[v] += 1;
    });
    const total = allowed.reduce((acc, k) => acc + (counts[k] || 0), 0);
    return { counts, total };
  };

  const summarizeMappedCounts = (entries, field, allowed, mapFn) => {
    const counts = Object.fromEntries(allowed.map((k) => [k, 0]));
    entries.forEach((e) => {
      const raw = e?.user_state?.[field];
      const v = mapFn ? mapFn(raw) : raw;
      if (v && Object.prototype.hasOwnProperty.call(counts, v)) counts[v] += 1;
    });
    const total = allowed.reduce((acc, k) => acc + (counts[k] || 0), 0);
    return { counts, total };
  };

  const createDonutSvg = (parts = []) => {
    const svgNS = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(svgNS, "svg");
    svg.classList.add("donut-svg");
    svg.setAttribute("viewBox", "0 0 100 100");
    svg.setAttribute("aria-hidden", "true");

    const cx = 50;
    const cy = 50;
    const r = 42;
    const stroke = 10;
    const circumference = 2 * Math.PI * r;

    const track = document.createElementNS(svgNS, "circle");
    track.setAttribute("cx", String(cx));
    track.setAttribute("cy", String(cy));
    track.setAttribute("r", String(r));
    track.setAttribute("fill", "none");
    track.setAttribute("stroke-width", String(stroke));
    track.setAttribute("class", "donut-track");
    svg.appendChild(track);

    const total = parts.reduce((acc, p) => acc + (p.value || 0), 0);
    let offset = 0;
    const segs = [];
    parts.forEach((p) => {
      const value = Number(p.value || 0);
      if (!total || value <= 0) return;
      const len = (value / total) * circumference;
      const seg = document.createElementNS(svgNS, "circle");
      seg.setAttribute("cx", String(cx));
      seg.setAttribute("cy", String(cy));
      seg.setAttribute("r", String(r));
      seg.setAttribute("fill", "none");
      seg.setAttribute("stroke", p.color);
      seg.setAttribute("stroke-width", String(stroke));
      seg.setAttribute("stroke-linecap", "round");
      seg.setAttribute("class", "donut-seg");
      // Stagger the draw-in so the donut feels animated and readable.
      // (Delay is capped so charts with many segments don't take too long.)
      seg.style.transitionDelay = `${Math.min(480, segs.length * 120)}ms`;
      seg.setAttribute("stroke-dashoffset", String(-offset));
      // Start collapsed, then expand (CSS transition makes it feel alive).
      seg.setAttribute("stroke-dasharray", `0 ${circumference.toFixed(2)}`);
      seg.dataset.dash = `${len.toFixed(2)} ${(circumference - len).toFixed(2)}`;
      svg.appendChild(seg);
      segs.push(seg);
      offset += len;
    });

    requestAnimationFrame(() => {
      segs.forEach((seg) => {
        const dash = seg.dataset.dash;
        if (dash) seg.setAttribute("stroke-dasharray", dash);
      });
    });

    return svg;
  };

  const createDonutCard = ({ title, kpiValue, kpiLabel, metaValue, metaLabel, parts, tip }) => {
    const card = document.createElement("div");
    card.className = "trend-card";

    const total = parts.reduce((acc, p) => acc + (p.value || 0), 0);
    const isEmpty = total <= 0;

    const head = document.createElement("div");
    head.className = "trend-card-head";
    const t = document.createElement("div");
    t.className = "trend-card-title";
    t.textContent = title;
    const kpi = document.createElement("div");
    kpi.className = "trend-kpi";
    const kv = document.createElement("div");
    kv.className = "trend-kpi-value";
    kv.textContent = metaValue ?? "";
    const kl = document.createElement("div");
    kl.className = "trend-kpi-label";
    kl.textContent = metaLabel ?? "";
    kpi.appendChild(kv);
    kpi.appendChild(kl);
    head.appendChild(t);
    head.appendChild(kpi);

    const body = document.createElement("div");
    body.className = "donut";

    const ring = document.createElement("div");
    ring.className = "donut-ring has-tip";
    ring.tabIndex = 0;
    ring.dataset.tip = tip || "";
    ring.setAttribute("aria-label", tip || title);
    bindFloatingTip(ring);
    ring.appendChild(createDonutSvg(parts));

    const legend = document.createElement("div");
    legend.className = "donut-legend";
    parts.forEach((p) => {
      const row = document.createElement("div");
      row.className = "legend-item";
      const dot = document.createElement("span");
      dot.className = "legend-dot";
      dot.style.setProperty("--c", p.color);
      const txt = document.createElement("span");
      const strong = document.createElement("strong");
      strong.textContent = p.label;
      txt.appendChild(strong);
      const rest = document.createTextNode(` · ${p.value}`);
      txt.appendChild(rest);
      row.appendChild(dot);
      row.appendChild(txt);
      legend.appendChild(row);
    });

    body.appendChild(ring);
    body.appendChild(legend);

    card.appendChild(head);
    card.appendChild(body);
    return card;
  };

  const createBarCard = ({ title, kpiValue, kpiLabel, daily, clickable = true }) => {
    const card = document.createElement("div");
    card.className = "trend-card trend-card--wide";

    const head = document.createElement("div");
    head.className = "trend-card-head";
    const t = document.createElement("div");
    t.className = "trend-card-title";
    t.textContent = title;
    const kpi = document.createElement("div");
    kpi.className = "trend-kpi";
    const kv = document.createElement("div");
    kv.className = "trend-kpi-value";
    kv.textContent = kpiValue;
    const kl = document.createElement("div");
    kl.className = "trend-kpi-label";
    kl.textContent = kpiLabel;
    kpi.appendChild(kv);
    kpi.appendChild(kl);
    head.appendChild(t);
    head.appendChild(kpi);

    const wrap = document.createElement("div");
    wrap.className = "bar-chart";

    if (!daily.length) {
      const empty = document.createElement("div");
      empty.className = "trend-empty";
      empty.textContent = "No data yet";
      wrap.appendChild(empty);
    } else {
      daily.forEach((entry) => {
        const dateStr = safeDateFrom(entry);
        const st = entry?.user_state || {};
        const mins = clamp(st.time_available_min || 0, 0, HISTORY_MAX_TIME);
        const h = Math.round((mins / HISTORY_MAX_TIME) * 100);
        const hit = document.createElement(clickable ? "button" : "div");
        if (clickable) hit.type = "button";
        hit.className = `bar-hit has-tip${clickable ? "" : " bar-hit--static"}`;
        hit.dataset.tip = `${dateStr}${safeTimeFrom(entry) ? ` • ${safeTimeFrom(entry)}` : ""} • ${mins || 0} min`;
        if (clickable) {
          hit.setAttribute(
            "aria-label",
            `${dateStr || "—"}${safeTimeFrom(entry) ? ` ${safeTimeFrom(entry)}` : ""}: ${mins || 0} minutes available. Load this check-in.`
          );
        }
        bindFloatingTip(hit);
        if (clickable) hit.addEventListener("click", () => jumpToEntry(entry));

        const bar = document.createElement("div");
        bar.className = "bar";
        bar.style.setProperty("--h", String(Math.max(6, h)));

        const label = document.createElement("div");
        label.className = "bar-label";
        label.textContent = dateStr ? dateStr.slice(8, 10) : "";

        const item = document.createElement("div");
        item.className = "bar-item";
        hit.appendChild(bar);
        hit.appendChild(label);
        item.appendChild(hit);
        wrap.appendChild(item);
      });
    }

    card.appendChild(head);
    card.appendChild(wrap);
    return card;
  };

  const createSparkCard = ({ title, daily }) => {
    const card = document.createElement("div");
    card.className = "trend-card trend-card--wide";

    const head = document.createElement("div");
    head.className = "trend-card-head";
    const t = document.createElement("div");
    t.className = "trend-card-title";
    t.textContent = title;
    const kpi = document.createElement("div");
    kpi.className = "trend-kpi";

    let avgPct = 0;
    if (daily.length) {
      avgPct = Math.round(
        daily.reduce((acc, e) => acc + computeReadiness(e?.user_state || {}).pct, 0) / daily.length
      );
    }
    const avgLabel =
      avgPct >= 78 ? "Go for it" : avgPct >= 60 ? "Steady" : avgPct >= 42 ? "Gentle" : "Rest";
    const kv = document.createElement("div");
    kv.className = "trend-kpi-value";
    kv.textContent = daily.length ? `${avgPct}%` : "—";
    const kl = document.createElement("div");
    kl.className = "trend-kpi-label";
    kl.textContent = daily.length ? `${avgLabel} avg` : "No data yet";
    kpi.appendChild(kv);
    kpi.appendChild(kl);
    head.appendChild(t);
    head.appendChild(kpi);

    const wrap = document.createElement("div");
    wrap.className = "spark-wrap";

    if (!daily.length) {
      const empty = document.createElement("div");
      empty.className = "trend-empty";
      empty.textContent = "Save a check-in to see your readiness trend.";
      wrap.appendChild(empty);
    } else {
      const vals = daily.map((e) => computeReadiness(e?.user_state || {}).pct);
      const n = vals.length;
      const svgNS = "http://www.w3.org/2000/svg";
      const svg = document.createElementNS(svgNS, "svg");
      svg.classList.add("sparkline");
      svg.setAttribute("viewBox", "0 0 100 40");
      svg.setAttribute("aria-hidden", "true");

      const baseY = 36;
      const topPad = 4;
      const height = baseY - topPad;
      const points = vals.map((v, i) => {
        const x = n === 1 ? 50 : (i * 100) / (n - 1);
        const y = baseY - (clamp(v, 0, 100) / 100) * height;
        return { x, y };
      });

      let path = null;
      if (n >= 2) {
        const dLine = points
          .map((p, i) => `${i === 0 ? "M" : "L"} ${p.x.toFixed(2)} ${p.y.toFixed(2)}`)
          .join(" ");
        const dArea = `M ${points[0].x.toFixed(2)} ${baseY} ${points
          .map((p) => `L ${p.x.toFixed(2)} ${p.y.toFixed(2)}`)
          .join(" ")} L ${points[points.length - 1].x.toFixed(2)} ${baseY} Z`;

        const area = document.createElementNS(svgNS, "path");
        area.setAttribute("d", dArea);
        area.setAttribute("class", "sparkline-area");
        svg.appendChild(area);

        path = document.createElementNS(svgNS, "path");
        path.setAttribute("d", dLine);
        path.setAttribute("class", "sparkline-path");
        svg.appendChild(path);
      }

      // Always show dots so even a single day renders “something”.
      const dots = document.createElementNS(svgNS, "g");
      dots.setAttribute("class", "sparkline-dots");
      const dotEls = [];
      points.forEach((p, i) => {
        const c = document.createElementNS(svgNS, "circle");
        c.setAttribute("cx", p.x.toFixed(2));
        c.setAttribute("cy", p.y.toFixed(2));
        c.setAttribute("r", i === points.length - 1 ? "2.4" : "1.8");
        c.setAttribute("class", i === points.length - 1 ? "spark-point spark-point--last" : "spark-point");
        dotEls.push(c);
        dots.appendChild(c);
      });
      svg.appendChild(dots);

      wrap.appendChild(svg);

      // Make the sparkline interactive: hover/focus shows details; click loads that day's latest check-in.
      const hits = document.createElement("div");
      hits.className = "spark-hits";
      const xs = points.map((p) => p.x);
      const activate = (idx) => {
        dotEls.forEach((el, i) => {
          el.classList.toggle("spark-point--active", i === idx);
        });
      };
      const deactivate = () => {
        dotEls.forEach((el) => el.classList.remove("spark-point--active"));
      };
      daily.forEach((entry, i) => {
        const x = xs[i] ?? 0;
        const left = i === 0 ? 0 : (xs[i - 1] + x) / 2;
        const right = i === n - 1 ? 100 : (x + xs[i + 1]) / 2;
        const w = Math.max(0, right - left);
        const st = entry?.user_state || {};
        const r = computeReadiness(st);
        const dateStr = safeDateFrom(entry);
        const timeStr = safeTimeFrom(entry);

        const hit = document.createElement("button");
        hit.type = "button";
        hit.className = "spark-hit";
        hit.style.left = `${left}%`;
        hit.style.width = `${w}%`;
        hit.dataset.tip = `${timeStr ? `${timeStr} • ` : ""}${dateStr || "—"} • ${r.pct}% ready • ${r.label}`;
        hit.setAttribute(
          "aria-label",
          `${dateStr || "—"}${timeStr ? ` ${timeStr}` : ""}: readiness ${r.pct}% (${r.label}). Load this check-in.`
        );
        bindFloatingTip(hit);
        hit.addEventListener("mouseenter", () => activate(i));
        hit.addEventListener("mouseleave", deactivate);
        hit.addEventListener("focus", () => activate(i));
        hit.addEventListener("blur", deactivate);
        hit.addEventListener("click", () => {
          hideFloatingTip();
          jumpToEntry(entry);
        });
        hits.appendChild(hit);
      });
      wrap.appendChild(hits);

      requestAnimationFrame(() => {
        if (!path) return;
        try {
          const len = path.getTotalLength();
          path.style.setProperty("--dash", String(len));
          path.style.strokeDasharray = String(len);
          path.style.strokeDashoffset = String(len);
        } catch (e) {
          // ignore
        }
      });
    }

    card.appendChild(head);
    card.appendChild(wrap);
    return card;
  };

  const root = document.createElement("div");
  root.className = "trends-root";

  const head = document.createElement("div");
  head.className = "trends-head";
  const title = document.createElement("div");
  title.className = "trends-title";
  title.textContent = "Overview";
  const sub = document.createElement("div");
  sub.className = "trends-sub";
  head.appendChild(title);
  head.appendChild(sub);
  root.appendChild(head);

  // Aggregate: latest check-in per date (prevents multiple check-ins/day from skewing “days” charts)
  const latestByDate = new Map();
  items.forEach((entry) => {
    const dateStr = safeDateFrom(entry);
    if (!dateStr) return;
    const prev = latestByDate.get(dateStr);
    if (!prev) {
      latestByDate.set(dateStr, entry);
      return;
    }
    const a = new Date(prev.timestamp || `${dateStr}T00:00:00`);
    const b = new Date(entry.timestamp || `${dateStr}T00:00:00`);
    if (b > a) latestByDate.set(dateStr, entry);
  });
  const daily = Array.from(latestByDate.values()).sort((a, b) => {
    const da = safeDateFrom(a);
    const db = safeDateFrom(b);
    return da.localeCompare(db);
  });
  const recentDaily = daily.slice(-14);
  const recentBars = daily.slice(-10);

  // Now that we know how many unique days we have, set the header copy.
  sub.textContent = items.length
    ? `Based on ${items.length} check-ins • ${daily.length} days tracked • tap the timeline bars to load a check-in`
    : "No check-ins yet — your charts will appear after your first save.";

  const grid = document.createElement("div");
  grid.className = "trends-grid";

  // Donut: Energy distribution (days)
  const { counts: energyCounts, total: energyTotal } = summarizeCounts(recentDaily, "energy", [
    "low",
    "ok",
    "high",
  ]);
  const energyParts = [
    { key: "low", label: "Low", value: energyCounts.low || 0, color: "rgba(14,165,233,0.78)" },
    { key: "ok", label: "OK", value: energyCounts.ok || 0, color: "rgba(255,0,110,0.80)" },
    { key: "high", label: "High", value: energyCounts.high || 0, color: "rgba(131,56,236,0.68)" },
  ];
  const energyHighDays = energyCounts.high || 0;
  grid.appendChild(
    createDonutCard({
      title: "Energy",
      kpiValue: String(energyHighDays),
      kpiLabel: "high days",
      metaValue: `${energyTotal}d`,
      metaLabel: "tracked",
      parts: energyParts,
      tip: energyTotal ? `Last ${energyTotal} days • high: ${energyHighDays}` : "No data yet",
    })
  );

  // Donut: Sleep distribution (days)
  const { counts: sleepCounts, total: sleepTotal } = summarizeCounts(recentDaily, "sleep", [
    "poor",
    "ok",
    "great",
  ]);
  const sleepParts = [
    { key: "poor", label: "Poor", value: sleepCounts.poor || 0, color: "rgba(249,115,22,0.78)" },
    { key: "ok", label: "OK", value: sleepCounts.ok || 0, color: "rgba(20,184,166,0.72)" },
    { key: "great", label: "Great", value: sleepCounts.great || 0, color: "rgba(131,56,236,0.68)" },
  ];
  const sleepGreat = sleepCounts.great || 0;
  grid.appendChild(
    createDonutCard({
      title: "Sleep",
      kpiValue: String(sleepGreat),
      kpiLabel: "great nights",
      metaValue: `${sleepTotal}d`,
      metaLabel: "tracked",
      parts: sleepParts,
      tip: sleepTotal ? `Last ${sleepTotal} days • great: ${sleepGreat}` : "No data yet",
    })
  );

  // Donut: Stress distribution (days)
  const { counts: stressCounts, total: stressTotal } = summarizeCounts(recentDaily, "stress", [
    "low",
    "med",
    "high",
  ]);
  const stressParts = [
    { key: "low", label: "Low", value: stressCounts.low || 0, color: "rgba(34,197,94,0.78)" },
    { key: "med", label: "Med", value: stressCounts.med || 0, color: "rgba(245,158,11,0.80)" },
    { key: "high", label: "High", value: stressCounts.high || 0, color: "rgba(239,68,68,0.78)" },
  ];
  const stressLow = stressCounts.low || 0;
  grid.appendChild(
    createDonutCard({
      title: "Stress",
      kpiValue: String(stressLow),
      kpiLabel: "low days",
      metaValue: `${stressTotal}d`,
      metaLabel: "tracked",
      parts: stressParts,
      tip: stressTotal ? `Last ${stressTotal} days • low: ${stressLow}` : "No data yet",
    })
  );

  // Donut: Check-in time of day (per check-in)
  const timeBuckets = { morning: 0, afternoon: 0, evening: 0, night: 0 };
  items.forEach((e) => {
    const ts = e?.timestamp || "";
    const h = ts && ts.length >= 13 ? Number(ts.slice(11, 13)) : NaN;
    if (!Number.isFinite(h)) return;
    if (h >= 5 && h <= 11) timeBuckets.morning += 1;
    else if (h >= 12 && h <= 16) timeBuckets.afternoon += 1;
    else if (h >= 17 && h <= 21) timeBuckets.evening += 1;
    else timeBuckets.night += 1;
  });
  const timeTotal = Object.values(timeBuckets).reduce((a, b) => a + b, 0);
  const timeParts = [
    { key: "morning", label: "Morning", value: timeBuckets.morning, color: "rgba(14,165,233,0.78)" },
    { key: "afternoon", label: "Afternoon", value: timeBuckets.afternoon, color: "rgba(255,0,110,0.80)" },
    { key: "evening", label: "Evening", value: timeBuckets.evening, color: "rgba(131,56,236,0.68)" },
    { key: "night", label: "Night", value: timeBuckets.night, color: "rgba(20,184,166,0.72)" },
  ];
  const peak = timeParts.slice().sort((a, b) => (b.value || 0) - (a.value || 0))[0] || timeParts[0];
  grid.appendChild(
    createDonutCard({
      title: "Check-in time",
      kpiValue: String(peak?.value || 0),
      kpiLabel: peak?.label ? `peak: ${peak.label}` : "peak",
      metaValue: `${timeTotal}`,
      metaLabel: "check-ins",
      parts: timeParts,
      tip: timeTotal ? `Based on ${timeTotal} check-ins` : "No data yet",
    })
  );

  // Donut: Cycle (days on period)
  const cycleCounts = { on: 0, off: 0 };
  recentDaily.forEach((e) => {
    const phase = String(e?.user_state?.cycle_phase || "").toLowerCase();
    if (phase === "menstrual") cycleCounts.on += 1;
    else cycleCounts.off += 1;
  });
  const cycleTotal = cycleCounts.on + cycleCounts.off;
  const cycleParts = [
    { key: "on", label: "On period", value: cycleCounts.on, color: "rgba(255,0,110,0.80)" },
    { key: "off", label: "Not on period", value: cycleCounts.off, color: "rgba(148,163,184,0.55)" },
  ];
  grid.appendChild(
    createDonutCard({
      title: "Cycle",
      kpiValue: String(cycleCounts.on),
      kpiLabel: "days on period",
      metaValue: `${cycleTotal}d`,
      metaLabel: "tracked",
      parts: cycleParts,
      tip: cycleTotal ? `Last ${cycleTotal} days • on period: ${cycleCounts.on}` : "No data yet",
    })
  );

  // Donut: Soreness distribution (days)
  const { counts: soreCounts, total: soreTotal } = summarizeCounts(recentDaily, "soreness", [
    "none",
    "mild",
    "moderate",
    "high",
  ]);
  const soreParts = [
    { key: "none", label: "None", value: soreCounts.none || 0, color: "rgba(34,197,94,0.78)" },
    { key: "mild", label: "Mild", value: soreCounts.mild || 0, color: "rgba(20,184,166,0.72)" },
    { key: "moderate", label: "Moderate", value: soreCounts.moderate || 0, color: "rgba(245,158,11,0.80)" },
    { key: "high", label: "High", value: soreCounts.high || 0, color: "rgba(239,68,68,0.78)" },
  ];
  grid.appendChild(
    createDonutCard({
      title: "Soreness",
      kpiValue: "",
      kpiLabel: "",
      metaValue: `${soreTotal}d`,
      metaLabel: "tracked",
      parts: soreParts,
      tip: soreTotal ? `Last ${soreTotal} days` : "No data yet",
    })
  );

  // Donut: Motivation distribution (days)
  const { counts: motCounts, total: motTotal } = summarizeCounts(recentDaily, "motivation", [
    "low",
    "ok",
    "high",
  ]);
  const motParts = [
    { key: "low", label: "Low", value: motCounts.low || 0, color: "rgba(249,115,22,0.78)" },
    { key: "ok", label: "OK", value: motCounts.ok || 0, color: "rgba(255,0,110,0.80)" },
    { key: "high", label: "High", value: motCounts.high || 0, color: "rgba(131,56,236,0.68)" },
  ];
  grid.appendChild(
    createDonutCard({
      title: "Motivation",
      kpiValue: "",
      kpiLabel: "",
      metaValue: `${motTotal}d`,
      metaLabel: "tracked",
      parts: motParts,
      tip: motTotal ? `Last ${motTotal} days` : "No data yet",
    })
  );

  // Donut: Location mix (days) — bucketed so it stays readable.
  const locBucket = (raw) => {
    const s = String(raw || "").toLowerCase();
    if (!s) return null;
    if (s.includes("pool") || s.includes("swim") || s.includes("water")) return "pool";
    if (s.includes("gym") || s.includes("studio") || s.includes("club")) return "gym";
    if (s.includes("home")) return "home";
    if (s.includes("outside") || s.includes("park") || s.includes("trail") || s.includes("nature") || s.includes("out")) return "outdoors";
    return null;
  };
  const { counts: locCounts, total: locTotal } = summarizeMappedCounts(
    recentDaily,
    "location",
    ["home", "outdoors", "gym", "pool"],
    locBucket
  );
  const locParts = [
    { key: "home", label: "Home", value: locCounts.home || 0, color: "rgba(20,184,166,0.72)" },
    { key: "outdoors", label: "Outdoors", value: locCounts.outdoors || 0, color: "rgba(255,0,110,0.80)" },
    { key: "gym", label: "Gym/Studio", value: locCounts.gym || 0, color: "rgba(131,56,236,0.68)" },
    { key: "pool", label: "Pool", value: locCounts.pool || 0, color: "rgba(14,165,233,0.78)" },
  ];
  grid.appendChild(
    createDonutCard({
      title: "Location",
      kpiValue: "",
      kpiLabel: "",
      metaValue: `${locTotal}d`,
      metaLabel: "tracked",
      parts: locParts,
      tip: locTotal ? `Last ${locTotal} days` : "No data yet",
    })
  );

  root.appendChild(grid);

  // Sparkline: readiness over recent days (latest check-in/day)
  root.appendChild(createSparkCard({ title: "Readiness (last 14 days)", daily: recentDaily }));

  // Bar chart: workout time available (last 10 days)
  let avgTime = 0;
  if (recentBars.length) {
    avgTime = Math.round(
      recentBars.reduce((acc, e) => acc + clamp(e?.user_state?.time_available_min || 0, 0, HISTORY_MAX_TIME), 0) /
        recentBars.length
    );
  }
  root.appendChild(
    createBarCard({
      title: "Workout time available",
      kpiValue: recentBars.length ? `${avgTime}m` : "—",
      kpiLabel: recentBars.length ? "avg / day" : "No data yet",
      daily: recentBars,
      clickable: false,
    })
  );

  // Clickable timeline (per check-in)
  const timelineCard = document.createElement("div");
  timelineCard.className = "trend-card trend-card--wide";
  const tlHead = document.createElement("div");
  tlHead.className = "trend-card-head";
  const tlTitle = document.createElement("div");
  tlTitle.className = "trend-card-title";
  tlTitle.textContent = "Check-ins timeline";
  const tlKpi = document.createElement("div");
  tlKpi.className = "trend-kpi";
  const tlKv = document.createElement("div");
  tlKv.className = "trend-kpi-value";
  tlKv.textContent = items.length ? String(items.length) : "—";
  const tlKl = document.createElement("div");
  tlKl.className = "trend-kpi-label";
  tlKl.textContent = items.length ? "check-ins" : "No data yet";
  tlKpi.appendChild(tlKv);
  tlKpi.appendChild(tlKl);
  tlHead.appendChild(tlTitle);
  tlHead.appendChild(tlKpi);

  const hint = document.createElement("div");
  hint.className = "text-dim";
  hint.style.margin = "0 0 10px 0";
  hint.textContent = items.length ? "Tap a bar to load that exact check-in." : "Your saved check-ins will appear here.";

  const barWrap = document.createElement("div");
  barWrap.className = "history-bar";

  const barsRow = document.createElement("div");
  barsRow.className = "history-bars-row";
  const axisRow = document.createElement("div");
  axisRow.className = "history-axis";
  barWrap.appendChild(barsRow);
  barWrap.appendChild(axisRow);

  const monthKeyFrom = (dateStr) => (dateStr && typeof dateStr === "string" ? dateStr.slice(0, 7) : "");
  const formatAxisMonth = (monthKey) => {
    if (!monthKey) return "";
    try {
      const d = new Date(`${monthKey}-01T00:00:00`);
      if (Number.isNaN(d.getTime())) return monthKey;
      return d.toLocaleDateString(undefined, { month: "short", year: "2-digit" });
    } catch {
      return monthKey;
    }
  };

  const minutesFromTime = (timeStr) => {
    if (!timeStr || typeof timeStr !== "string") return null;
    const m = timeStr.match(/^(\d{2}):(\d{2})$/);
    if (!m) return null;
    const hh = Number(m[1]);
    const mm = Number(m[2]);
    if (!Number.isFinite(hh) || !Number.isFinite(mm)) return null;
    if (hh < 0 || hh > 23 || mm < 0 || mm > 59) return null;
    return hh * 60 + mm;
  };

  const setTimeColorVars = (btn, timeStr) => {
    const mins = minutesFromTime(timeStr);
    if (mins == null) return;
    // Premium palette sweep (blue -> purple -> pink) across the day.
    const hue = 200 + (mins / 1440) * 140; // 200..340
    btn.style.setProperty("--c1", `hsla(${hue.toFixed(1)}, 92%, 56%, 0.86)`);
    btn.style.setProperty("--c2", `hsla(${(hue + 18).toFixed(1)}, 92%, 50%, 0.60)`);
  };
  if (items.length) {
    const rendered = items.slice().reverse();

    // Group counts by month for an x-axis (keeps DOM small even for multi-year histories).
    const groups = [];
    let lastKey = null;
    let countInGroup = 0;
    const pushGroup = () => {
      if (!lastKey) return;
      groups.push({ key: lastKey, count: countInGroup });
    };

    rendered.forEach((entry) => {
        const st = entry?.user_state || {};
        const energyMap = { low: 1, ok: 2, high: 3 };
        const energyVal = energyMap[st.energy] || 2;
        const timeVal = clamp(st.time_available_min || 15, 5, HISTORY_MAX_TIME);
        const readiness = computeReadiness(st).pct;
        const h = 10 + energyVal * 8 + (timeVal / HISTORY_MAX_TIME) * 26 + (readiness / 100) * 10;

        const dateStr = safeDateFrom(entry);
        const key = monthKeyFrom(dateStr);
        if (key && key !== lastKey) {
          pushGroup();
          lastKey = key;
          countInGroup = 0;
        }
        countInGroup += 1;

        const btn = document.createElement("button");
        btn.type = "button";
        // Use a floating tooltip so it doesn't get clipped by the scroll container.
        btn.className = "history-tip";
        btn.style.height = `${h}px`;
        const timeStr = safeTimeFrom(entry);
        // Hover should show time of check-in prominently.
        btn.dataset.tip = `${timeStr ? `${timeStr} • ` : ""}${dateStr || "—"} • ${readiness}% ready`;
        setTimeColorVars(btn, timeStr);
        btn.setAttribute(
          "aria-label",
          `${timeStr ? `${timeStr} ` : ""}${dateStr || "—"}: readiness ${readiness}% . Load this check-in.`
        );
        bindFloatingTip(btn);
        btn.addEventListener("click", () => {
          hideFloatingTip();
          jumpToEntry(entry);
        });
        barsRow.appendChild(btn);
      });

    pushGroup();

    // Build the x-axis labels aligned with the bar row (same bar width + gap).
    // CSS defines the canonical bar geometry via vars.
    const cs = getComputedStyle(barWrap);
    const barW = parseFloat(cs.getPropertyValue("--bar-w")) || 12;
    const gapW = parseFloat(cs.getPropertyValue("--bar-gap")) || 6;
    groups.forEach((g) => {
      const tick = document.createElement("div");
      tick.className = "history-tick";
      const w = g.count * barW + Math.max(0, g.count - 1) * gapW;
      tick.style.width = `${w}px`;
      const label = document.createElement("span");
      label.className = "history-tick-label";
      label.textContent = formatAxisMonth(g.key);
      tick.appendChild(label);
      axisRow.appendChild(tick);
    });
  } else {
    const empty = document.createElement("div");
    empty.className = "trend-empty";
    empty.textContent = "No data yet";
    barsRow.appendChild(empty);
    axisRow.style.display = "none";
  }

  timelineCard.appendChild(tlHead);
  timelineCard.appendChild(hint);
  timelineCard.appendChild(barWrap);
  root.appendChild(timelineCard);

  historySpark.appendChild(root);
  cacheHistory(items);
}


