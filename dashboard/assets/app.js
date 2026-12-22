/* 淘宝用户行为数仓看板 —— 纯静态 ECharts 实现 */
(function () {
  "use strict";

  const DATA_FILES = [
    "meta", "kpi_dict", "overview", "behavior_mix", "weekday_trend",
    "funnel_overall", "funnel_daily", "retention", "repurchase_summary",
    "repurchase_dist", "activity_dist", "top_items", "category_kpi",
    "category_top_items", "cart_no_buy_items", "hour_trend", "user_segment",
    "buyer_level", "layer_counts", "quality", "range", "cross_theme"
  ];

  const PALETTE = ["#16c5d8", "#3b82f6", "#7c6cf6", "#f59e0b", "#10b981", "#ef4444"];
  const charts = {};
  let D = null;
  let PRODUCT_CACHE = null;
  let USER_CACHE = null;
  let state = { from: null, to: null, min: null, max: null, drillCategory: null };

  const $ = (sel) => document.querySelector(sel);
  const $$ = (sel) => Array.from(document.querySelectorAll(sel));

  const fmt = (v) => (v === null || v === undefined || v === "") ? "-" : Number(v).toLocaleString("zh-CN");
  const fmtW = (v) => {
    if (v === null || v === undefined) return "-";
    const n = Number(v);
    if (Math.abs(n) >= 1e8) return (n / 1e8).toFixed(2) + "亿";
    if (Math.abs(n) >= 1e4) return (n / 1e4).toFixed(1) + "万";
    return n.toLocaleString("zh-CN");
  };
  const pct = (v) => (v === null || v === undefined) ? "-" : (Number(v) * 100).toFixed(2) + "%";
  const pct1 = (v) => (v === null || v === undefined) ? "-" : (Number(v) * 100).toFixed(1) + "%";
  const shortDate = (s) => String(s || "").slice(5);
  const argMax = (arr, k) => arr.reduce((a, b) => (Number(b[k]) > Number(a[k]) ? b : a));
  const argMin = (arr, k) => arr.reduce((a, b) => (Number(b[k]) < Number(a[k]) ? b : a));
  const sumBy = (arr, k) => arr.reduce((s, r) => s + Number(r[k] || 0), 0);
  const meanBy = (arr, k) => arr.length ? sumBy(arr, k) / arr.length : null;
  const median = (vals) => {
    const a = vals.map(Number).filter((v) => Number.isFinite(v)).sort((x, y) => x - y);
    if (!a.length) return null;
    const m = Math.floor(a.length / 2);
    return a.length % 2 ? a[m] : (a[m - 1] + a[m]) / 2;
  };
  const ins = (id, html) => {
    const el = document.getElementById(id);
    if (el) el.innerHTML = `<span class="insight-tag">业务结论</span>${html}`;
  };

  /* ---------- 日期区间：商品类目 / 用户时段按日粒度重算 ---------- */
  function isFullRange() {
    return !state.min || (state.from === state.min && state.to === state.max);
  }

  function rangeFlags() {
    const days = (D.range && D.range.days) || [];
    const flags = new Uint8Array(days.length);
    for (let i = 0; i < days.length; i++) flags[i] = (days[i] >= state.from && days[i] <= state.to) ? 1 : 0;
    return flags;
  }

  function lastDayIdx(flags) {
    for (let i = flags.length - 1; i >= 0; i--) if (flags[i]) return i;
    return flags.length - 1;
  }

  /* 复刻 SQL Server NTILE(k)：按排序位置均分为 k 桶，前 n%k 桶各多 1 行 */
  function ntileBuckets(n, k) {
    const out = new Array(n);
    const base = Math.floor(n / k), rem = n % k;
    let pos = 0;
    for (let b = 0; b < k; b++) {
      const size = base + (b < rem ? 1 : 0);
      for (let j = 0; j < size; j++) out[pos++] = b + 1;
    }
    return out;
  }

  function computeProduct() {
    const R = D.range;
    const flags = rangeFlags();
    const n = R.items.length;
    const pv = new Float64Array(n), cartCnt = new Float64Array(n), buyCnt = new Float64Array(n);
    const buySet = new Array(n), cartSet = new Array(n);

    for (let k = 0; k < R.item_days.length; k++) {
      const row = R.item_days[k];
      if (!flags[row[1]]) continue;
      const i = row[0];
      pv[i] += row[2]; cartCnt[i] += row[3]; buyCnt[i] += row[4];
    }
    for (let k = 0; k < R.item_pairs.length; k++) {
      const row = R.item_pairs[k];
      if (!flags[row[2]]) continue;
      const i = row[0], u = row[1];
      if (row[3] === 1) (buySet[i] || (buySet[i] = new Set())).add(u);
      else (cartSet[i] || (cartSet[i] = new Set())).add(u);
    }

    const allItems = [];
    for (let i = 0; i < n; i++) {
      if (!(pv[i] || cartCnt[i] || buyCnt[i])) continue;
      const bs = buySet[i], cs = cartSet[i];
      allItems.push({
        item_id: R.items[i][0], category_id: R.items[i][1],
        pv_cnt: pv[i], cart_cnt: cartCnt[i], buy_cnt: buyCnt[i],
        buyer_uv: bs ? bs.size : 0, cart_uv: cs ? cs.size : 0,
        conversion_rate: pv[i] ? buyCnt[i] / pv[i] : 0
      });
    }
    allItems.sort((a, b) => b.buy_cnt - a.buy_cnt || b.pv_cnt - a.pv_cnt || a.item_id - b.item_id);

    const nC = R.cats.length;
    const cAgg = Array.from({ length: nC }, () => ({ pv: 0, cart: 0, buy: 0, uv: 0, buyer: 0 }));
    for (let k = 0; k < R.cat_days.length; k++) {
      const row = R.cat_days[k];
      if (!flags[row[1]]) continue;
      const a = cAgg[row[0]];
      a.pv += row[2]; a.cart += row[3]; a.buy += row[4]; a.uv += row[5]; a.buyer += row[6];
    }
    const totalPv = sumBy(filteredOverview(), "pv_cnt");
    const catsAll = [];
    for (let i = 0; i < nC; i++) {
      const a = cAgg[i];
      if (!(a.pv || a.cart || a.buy)) continue;
      catsAll.push({
        category_id: R.cats[i], pv_cnt: a.pv, cart_cnt: a.cart, buy_cnt: a.buy,
        uv: a.uv, buyer_uv: a.buyer,
        conversion_rate: a.uv ? a.buyer / a.uv : 0,
        pv_share: totalPv ? a.pv / totalPv : 0
      });
    }
    catsAll.sort((x, y) => y.pv_cnt - x.pv_cnt || x.category_id - y.category_id);

    const abandAll = [];
    for (let i = 0; i < n; i++) {
      const cs = cartSet[i];
      if (!cs || cs.size < 5) continue;
      const bs = buySet[i];
      let inter = 0;
      if (bs) cs.forEach((u) => { if (bs.has(u)) inter += 1; });
      abandAll.push({
        item_id: R.items[i][0], category_id: R.items[i][1],
        cart_uv: cs.size, buyer_uv: inter, abandon_uv: cs.size - inter,
        cart_to_buy_rate: cs.size ? inter / cs.size : 0
      });
    }
    abandAll.sort((x, y) => y.abandon_uv - x.abandon_uv || y.cart_uv - x.cart_uv || x.item_id - y.item_id);

    return { allItems, catsAll, abandAll };
  }

  function computeUser() {
    const R = D.range;
    const flags = rangeFlags();
    const endIdx = lastDayIdx(flags);
    const byUser = new Map();

    for (let k = 0; k < R.user_days.length; k++) {
      const row = R.user_days[k];
      const di = row[1];
      if (!flags[di]) continue;
      const ui = row[0];
      let u = byUser.get(ui);
      if (!u) { u = { uid: R.users[ui], days: 0, behavior: 0, buy: 0, pv: 0, fav: 0, cart: 0, last: -1 }; byUser.set(ui, u); }
      u.days += 1; u.behavior += row[2]; u.buy += row[3];
      u.pv += row[4] || 0; u.fav += row[5] || 0; u.cart += row[6] || 0;
      if (di > u.last) u.last = di;
    }
    const arr = Array.from(byUser.values());
    arr.forEach((u) => { u.recency = endIdx - u.last; });

    const assign = (keyFn, desc, field) => {
      const order = arr.map((_, i) => i).sort((a, b) => {
        const ka = keyFn(arr[a]), kb = keyFn(arr[b]);
        return (desc ? kb - ka : ka - kb) || arr[a].uid - arr[b].uid;
      });
      const ranks = ntileBuckets(order.length, 4);
      order.forEach((idx, pos) => { arr[idx][field] = ranks[pos]; });
    };
    assign((u) => u.recency, true, "r");
    assign((u) => u.days, false, "f");
    assign((u) => u.buy, false, "m");

    const totalUsers = arr.length;
    const SEG_ORDER = ["高活跃高频买家", "活跃低频买家", "一般买家", "高频低近期活跃买家", "浏览未购"];
    const segMap = new Map(SEG_ORDER.map((s) => [s, { user_cnt: 0, buyer_cnt: 0, behavior: 0, buy: 0 }]));
    arr.forEach((u) => {
      let name;
      if (u.buy === 0) name = "浏览未购";
      else if (u.r >= 3 && u.f >= 3 && u.m >= 3) name = "高活跃高频买家";
      else if (u.m >= 3 && u.r < 3) name = "高频低近期活跃买家";
      else if (u.f >= 3 && u.m < 3) name = "活跃低频买家";
      else name = "一般买家";
      const g = segMap.get(name);
      g.user_cnt += 1;
      if (u.buy > 0) g.buyer_cnt += 1;
      g.behavior += u.behavior; g.buy += u.buy;
    });
    const seg = SEG_ORDER.map((name, i) => {
      const g = segMap.get(name);
      return {
        segment_name: name, segment_order: i + 1, user_cnt: g.user_cnt,
        user_ratio: totalUsers ? g.user_cnt / totalUsers : 0,
        buyer_cnt: g.buyer_cnt,
        avg_behavior: g.user_cnt ? g.behavior / g.user_cnt : 0,
        avg_buy: g.user_cnt ? g.buy / g.user_cnt : 0
      };
    }).filter((g) => g.user_cnt > 0);

    const LV = ["未购买", "低频买家", "中频买家", "高频买家"];
    const lvAgg = LV.map(() => ({ user_cnt: 0, buy: 0 }));
    arr.forEach((u) => {
      const idx = u.buy === 0 ? 0 : u.buy <= 2 ? 1 : u.buy <= 5 ? 2 : 3;
      lvAgg[idx].user_cnt += 1; lvAgg[idx].buy += u.buy;
    });
    const bl = LV.map((name, i) => ({
      buyer_level: name, level_order: i + 1, user_cnt: lvAgg[i].user_cnt,
      user_ratio: totalUsers ? lvAgg[i].user_cnt / totalUsers : 0,
      avg_buy: lvAgg[i].user_cnt ? lvAgg[i].buy / lvAgg[i].user_cnt : 0
    })).filter((g) => g.user_cnt > 0);

    const AB_LABELS = ["1 天", "2 天", "3 天", "4-5 天", "6-7 天", "8-9 天", "10-19 天", "20 天及以上"];
    const abCnt = new Array(AB_LABELS.length).fill(0);
    arr.forEach((u) => {
      const bi = u.days === 1 ? 0 : u.days === 2 ? 1 : u.days === 3 ? 2 : u.days <= 5 ? 3 : u.days <= 7 ? 4 : u.days <= 9 ? 5 : u.days <= 19 ? 6 : 7;
      abCnt[bi] += 1;
    });
    const act = AB_LABELS.map((label, i) => ({
      active_days_bucket: label, bucket_order: i + 1, user_cnt: abCnt[i],
      user_ratio: totalUsers ? abCnt[i] / totalUsers : 0
    })).filter((g) => g.user_cnt > 0);

    const hour = Array.from({ length: 24 }, (_, h) => ({ hour_key: h, pv_cnt: 0, buy_cnt: 0, uv: 0, buyer_uv: 0 }));
    for (let k = 0; k < R.hour_days.length; k++) {
      const row = R.hour_days[k];
      if (!flags[row[0]]) continue;
      const h = hour[row[1]];
      h.pv_cnt += row[2]; h.buy_cnt += row[3]; h.uv += row[4]; h.buyer_uv += row[5];
    }
    const totalHourPv = sumBy(hour, "pv_cnt");
    hour.forEach((h) => {
      h.pv_share = totalHourPv ? h.pv_cnt / totalHourPv : 0;
      h.conversion_rate = h.uv ? h.buyer_uv / h.uv : 0;
    });

    const buyers = arr.filter((u) => u.buy > 0);
    const buyerUv = buyers.length;
    const repeat = buyers.filter((u) => u.buy >= 2).length;
    const ge3 = buyers.filter((u) => u.buy >= 3).length;
    const totalBuy = buyers.reduce((s, u) => s + u.buy, 0);
    const rep = [{
      buyer_uv: buyerUv, repurchase_uv: repeat,
      repurchase_rate: buyerUv ? repeat / buyerUv : 0,
      avg_buy_cnt_per_buyer: buyerUv ? totalBuy / buyerUv : 0,
      repeat_buyers_ge3: ge3,
      repeat_buyers_ge3_rate: buyerUv ? ge3 / buyerUv : 0
    }];

    const RD_LABELS = ["1 次", "2 次", "3 次", "4-5 次", "6-9 次", "10 次及以上"];
    const rdCnt = new Array(6).fill(0);
    buyers.forEach((u) => {
      const bi = u.buy === 1 ? 0 : u.buy === 2 ? 1 : u.buy === 3 ? 2 : u.buy <= 5 ? 3 : u.buy <= 9 ? 4 : 5;
      rdCnt[bi] += 1;
    });
    const repDist = RD_LABELS.map((label, i) => ({
      buy_cnt_bucket: label, bucket_order: i + 1, user_cnt: rdCnt[i]
    })).filter((r) => r.user_cnt > 0);

    const viewed = arr.filter((u) => u.pv > 0);
    const reached = [viewed.length,
      viewed.filter((u) => u.fav > 0 || u.cart > 0 || u.buy > 0).length,
      viewed.filter((u) => u.cart > 0 || u.buy > 0).length,
      viewed.filter((u) => u.buy > 0).length];
    const funnel = ["浏览", "收藏及更深", "加购及更深", "购买"].map((name, i) => ({
      step_no: i + 1, step_name: name, user_cnt: reached[i],
      conv_from_prev: i && reached[i - 1] ? reached[i] / reached[i - 1] : null,
      conv_from_first: reached[0] ? reached[i] / reached[0] : null
    }));
    return { seg, bl, act, hour, rep, repDist, funnel };
  }

  function productData() {
    if (isFullRange() || !D.range) return null;
    const key = state.from + "|" + state.to;
    if (PRODUCT_CACHE && PRODUCT_CACHE.key === key) return PRODUCT_CACHE.data;
    PRODUCT_CACHE = { key, data: computeProduct() };
    return PRODUCT_CACHE.data;
  }

  function userData() {
    if (isFullRange() || !D.range) return null;
    const key = state.from + "|" + state.to;
    if (USER_CACHE && USER_CACHE.key === key) return USER_CACHE.data;
    USER_CACHE = { key, data: computeUser() };
    return USER_CACHE.data;
  }

  async function loadData() {
    const data = window.DW_DATA || {};
    const missing = DATA_FILES.filter(name => !data[name]);
    await Promise.all(missing.map(async name => {
      try {
        const response = await fetch(`data/${name}.json`, { cache: "no-store" });
        if (!response.ok) throw new Error(`${name}: HTTP ${response.status}`);
        data[name] = await response.json();
      } catch (error) {
        if (name !== "cross_theme") throw error;
        console.warn("跨主题数据加载失败", error);
      }
    }));
    return data;
  }

  function chart(id) {
    if (!charts[id]) {
      charts[id] = echarts.init(document.getElementById(id), null, { renderer: "canvas" });
    }
    return charts[id];
  }

  function baseGrid(extra) {
    return Object.assign({ left: 54, right: 46, top: 44, bottom: 34, containLabel: true }, extra || {});
  }

  function axisLabelStyle() {
    return { color: "#7b8ba3", fontSize: 11, fontFamily: "Microsoft YaHei" };
  }

  function splitLineStyle() {
    return { lineStyle: { color: "#eef3f9", type: "dashed" } };
  }

  function tooltipBase() {
    return {
      trigger: "axis",
      backgroundColor: "rgba(14,26,43,.94)",
      borderWidth: 0,
      textStyle: { color: "#e8f0fa", fontSize: 12 },
      axisPointer: { type: "line", lineStyle: { color: "rgba(22,197,216,.4)" } }
    };
  }

  function inRange(dt) {
    if (!state.from || !state.to) return true;
    return dt >= state.from && dt <= state.to;
  }

  /* ====================== 概览 ====================== */
  function renderLayerBars(rows) {
    const colors = { ODS: "#16c5d8", DWD: "#3b82f6", DWS: "#7c6cf6", ADS: "#f59e0b" };
    const bars = rows.slice().sort((a, b) => b.rows - a.rows);
    $("#chartLayers").style.height = (bars.length * 32 + 52) + "px";
    const plot = chart("chartLayers");
    plot.resize();
    plot.setOption({
      grid: { left: 208, right: 88, top: 8, bottom: 44 },
      tooltip: {
        ...tooltipBase(), confine: true, axisPointer: { type: "shadow" },
        formatter: ([point]) => {
          const row = bars[point.dataIndex];
          return `${row.layer} 层 · ${row.table}<br/>行数：${fmt(row.rows)}`;
        }
      },
      xAxis: {
        type: "log", min: 1, axisLabel: { ...axisLabelStyle(), formatter: fmtW, hideOverlap: true },
        splitLine: splitLineStyle()
      },
      yAxis: {
        type: "category", inverse: true,
        data: bars.map(r => r.layer + " · " + r.table.split(".").pop()),
        axisLabel: { ...axisLabelStyle(), interval: 0, fontSize: 12, margin: 12 },
        axisLine: { show: false }, axisTick: { show: false }
      },
      series: [{
        type: "bar", barWidth: 18, barMinHeight: 4,
        data: bars.map(r => ({
          value: Number(r.rows),
          itemStyle: { color: colors[r.layer], borderRadius: [0, 6, 6, 0] }
        })),
        label: { show: true, position: "right", distance: 8, formatter: p => fmtW(p.value), color: "#425570", fontSize: 12 }
      }]
    }, { notMerge: true });
  }

  function renderOverview() {
    const layers = D.layer_counts || [];
    const byLayer = { ODS: [], DWD: [], DWS: [], ADS: [] };
    layers.forEach((r) => { if (byLayer[r.layer]) byLayer[r.layer].push(r); });
    const cards = [
      { cls: "", code: "ODS", name: "贴源层", desc: "原始日志 / 格式规范化", rows: byLayer.ODS.find(r => r.table === "ods.user_behavior_raw")?.rows || 0, tables: byLayer.ODS.length },
      { cls: "dwd", code: "DWD", name: "明细层", desc: "事实表 + 维度表", rows: byLayer.DWD.find(r => r.table.includes("fact"))?.rows || 0, tables: byLayer.DWD.length },
      { cls: "dws", code: "DWS", name: "汇总层", desc: "主题轻度聚合", rows: byLayer.DWS.reduce((s, r) => s + Number(r.rows), 0), tables: byLayer.DWS.length },
      { cls: "ads", code: "ADS", name: "应用层", desc: "KPI 宽表 / 看板", rows: (D.overview || []).length, tables: byLayer.ADS.length }
    ];
    $("#layerCards").innerHTML = cards.map((c) => `
      <div class="card layer-card ${c.cls}">
        <div class="layer-title">${c.code} · ${c.name}</div>
        <div class="layer-rows">${c.code === "ADS" ? c.tables + " 张" : fmtW(c.rows)}</div>
        <div class="layer-desc">${c.desc}${c.code !== "ADS" ? " · " + c.tables + " 张表" : ""}</div>
      </div>`).join("");

    const q = (D.quality && D.quality.checks) || [];
    $("#qualityHint").textContent = D.quality
      ? `通过 ${D.quality.passed}/${D.quality.total_checks}`
      : "暂无质检结果";
    $("#qualityList").innerHTML = q.map((c) => {
      const cls = c.status === "PASS" ? "" : (c.status === "WARN" ? "warn" : "error");
      return `<div class="q-item"><span class="q-dot ${cls}"></span>
        <div><div class="q-name">${c.name}</div><div class="q-detail">${c.detail}</div></div></div>`;
    }).join("") || `<div class="q-detail">运行 etl/03_quality_check.py 生成质检结果</div>`;

    const kpis = D.kpi_dict || [];
    $("#kpiTable tbody").innerHTML = kpis.map((k) => `
      <tr><td>${k.kpi_name}</td><td class="num"><b>${k.kpi_value}</b> <span style="color:#8c9bb0">${k.unit || ""}</span></td>
      <td style="color:#6b7a90">${k.definition}</td></tr>`).join("");

    const coreTables = new Set([
      "ods.user_behavior_raw", "dwd.fact_user_behavior", "dwd.dim_item",
      "dws.item_day_agg", "dws.user_day_agg", "ads.overview_daily"
    ]);
    const groups = { all: layers.filter(r => coreTables.has(r.table)), ...byLayer };
    const filters = $("#layerFilters");
    filters.innerHTML = Object.entries(groups).map(([key, rows]) =>
      `<button type="button" data-layer="${key}" aria-controls="chartLayers">${key === "all" ? "全部概览" : key + "（" + rows.length + "）"}</button>`
    ).join("");
    const odsRows = Number(byLayer.ODS.find((r) => r.table === "ods.user_behavior_raw")?.rows || 0);
    const dwdRows = Number(byLayer.DWD.find((r) => r.table.includes("fact"))?.rows || 0);
    const behRows = sumBy(D.overview || [], "behavior_cnt");
    const overviewInsight = `ODS 落地 <b>${fmtW(odsRows)}</b> 行，DWD 按用户、商品、类目、行为与小时合并为 <b>${fmtW(dwdRows)}</b> 行。`
      + `behavior_cnt 保留原始行为次数，合计 <b>${fmtW(behRows)}</b> 次；同小时多次行为不能仅凭字段相同认定为重复上报。`;
    function selectLayer(key) {
      for (const button of filters.children) {
        button.setAttribute("aria-pressed", String(button.dataset.layer === key));
      }
      const rows = groups[key];
      renderLayerBars(rows);
      if (key === "all" || !rows.length) {
        ins("insightLayers", overviewInsight);
      } else {
        const max = Math.max(...rows.map(r => Number(r.rows)));
        const largest = rows.filter(r => Number(r.rows) === max).map(r => r.table);
        ins("insightLayers", `${key} 层共 <b>${rows.length} 张表</b>，行数最多的是 ${largest.join("、")}（${fmt(max)} 行）。`);
      }
    }
    filters.onclick = event => {
      const button = event.target.closest("button");
      if (button) selectLayer(button.dataset.layer);
    };
    selectLayer("all");
  }

  /* ====================== 大盘 ====================== */
  function filteredOverview() {
    return (D.overview || []).filter((r) => inRange(String(r.dt).slice(0, 10)));
  }

  function renderDashboard() {
    const rows = filteredOverview();
    const sum = (k) => rows.reduce((s, r) => s + Number(r[k] || 0), 0);
    const avg = (k) => rows.length ? sum(k) / rows.length : 0;
    const kpis = [
      { k: "区间行为总次数", v: fmtW(sum("behavior_cnt")), s: "pv+fav+cart+buy", c: "cyan" },
      { k: "区间购买次数", v: fmtW(sum("buy_cnt")), s: "buy 行为记录数", c: "blue" },
      { k: "日均活跃用户", v: fmtW(avg("uv")), s: rows.length + " 天平均", c: "violet" },
      { k: "日均购买用户", v: fmtW(avg("buyer_uv")), s: "buy 去重用户", c: "orange" },
      { k: "日均浏览 PV", v: fmtW(avg("pv_cnt")), s: "行为类型 pv", c: "green" },
      { k: "日均购买率", v: pct2(sum("buyer_uv") / Math.max(sum("uv"), 1)), s: "购买用户 / 活跃用户", c: "red" }
    ];
    $("#kpiCards").innerHTML = kpis.map((x) => `
      <div class="kpi ${x.c}">
        <div class="kpi-kicker">${x.k}</div>
        <div class="kpi-value small">${x.v}</div>
        <div class="kpi-sub">${x.s}</div>
      </div>`).join("");

    const dates = rows.map((r) => r.dt_label);
    chart("chartDaily").setOption({
      grid: baseGrid({ right: 62 }),
      tooltip: { ...tooltipBase(), formatter: (ps) => {
        let h = ps[0].axisValue + "<br/>";
        ps.forEach((p) => { h += `${p.marker}${p.seriesName}：${fmt(p.value)}<br/>`; });
        return h;
      }},
      legend: { top: 6, right: 8, textStyle: { color: "#6b7a90", fontSize: 11 } },
      xAxis: { type: "category", data: dates, axisLabel: axisLabelStyle(), axisLine: { lineStyle: { color: "#dfe7f1" } } },
      yAxis: [
        { type: "value", name: "PV", nameTextStyle: { color: "#93a3b8", fontSize: 10 }, axisLabel: { ...axisLabelStyle(), formatter: fmtW }, splitLine: splitLineStyle() },
        { type: "value", name: "用户数", nameTextStyle: { color: "#93a3b8", fontSize: 10 }, axisLabel: { ...axisLabelStyle(), formatter: fmtW }, splitLine: { show: false } }
      ],
      series: [
        { name: "PV", type: "bar", data: rows.map((r) => r.pv_cnt), barMaxWidth: 28,
          itemStyle: { borderRadius: [5, 5, 0, 0], color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [{ offset: 0, color: "#2fd3e4" }, { offset: 1, color: "#8fe8f1" }]) } },
        { name: "活跃用户", type: "line", yAxisIndex: 1, smooth: true, data: rows.map((r) => r.uv), symbolSize: 7, lineStyle: { width: 2.6, color: "#3b82f6" }, itemStyle: { color: "#3b82f6" } },
        { name: "购买用户", type: "line", yAxisIndex: 1, smooth: true, data: rows.map((r) => r.buyer_uv), symbolSize: 6, lineStyle: { width: 2.2, color: "#7c6cf6" }, itemStyle: { color: "#7c6cf6" } }
      ]
    });
    if (rows.length) {
      const peak = argMax(rows, "pv_cnt");
      const low = argMin(rows, "pv_cnt");
      ins("insightDaily", `流量峰值出现在 <b>${peak.dt_label}</b>（PV ${fmtW(peak.pv_cnt)}，购买用户 ${fmt(peak.buyer_uv)} 人），`
        + `低谷在 ${low.dt_label}（PV ${fmtW(low.pv_cnt)}）。PV 与购买用户走势在部分日期同步，但仅凭该图不能判断因果关系；`
        + `大促与投放应安排在流量上升期，并同步做好承接。`);
    }

    const mix = D.behavior_mix || [];
    chart("chartBehaviorMix").setOption({
      tooltip: { ...tooltipBase(), trigger: "item", formatter: (p) => `${p.name}<br/>次数：${fmt(p.value)}<br/>占比：${pct1(p.data.ratio)}` },
      legend: { bottom: 4, textStyle: { color: "#6b7a90", fontSize: 11 } },
      series: [{
        type: "pie", radius: ["48%", "72%"], center: ["50%", "45%"], avoidLabelOverlap: true,
        itemStyle: { borderColor: "#fff", borderWidth: 3, borderRadius: 6 },
        label: { formatter: (p) => `${p.name}\n${pct1(p.data.ratio)}`, color: "#5b6b82", fontSize: 11, lineHeight: 16 },
        data: mix.map((r, i) => ({ name: r.behavior_name, value: r.behavior_cnt, ratio: r.ratio, itemStyle: { color: PALETTE[i % PALETTE.length] } }))
      }]
    });
    const mixMap = {};
    mix.forEach((r) => { mixMap[r.behavior_code] = r; });
    const pvRatio = mixMap.pv ? Number(mixMap.pv.ratio) : 0;
    const favRatio = mixMap.fav ? Number(mixMap.fav.ratio) : 0;
    const cartRatio = mixMap.cart ? Number(mixMap.cart.ratio) : 0;
    const buyRatio = mixMap.buy ? Number(mixMap.buy.ratio) : 0;
    ins("insightBehaviorMix", `浏览占 <b>${pct1(pvRatio)}</b>，收藏与加购合计 <b class="warn">${pct1(favRatio + cartRatio)}</b>，`
      + `购买仅 <b>${pct1(buyRatio)}</b>。兴趣表达（收藏/加购）到成交之间落差明显，建议对收藏未购、加购未购用户做定向优惠券与提醒召回。`);

    const wd = D.weekday_trend || [];
    chart("chartWeekday").setOption({
      grid: baseGrid({ right: 58 }),
      tooltip: tooltipBase(),
      legend: { top: 4, right: 6, textStyle: { color: "#6b7a90", fontSize: 11 } },
      xAxis: { type: "category", data: wd.map((r) => r.weekday_name), axisLabel: axisLabelStyle(), axisLine: { lineStyle: { color: "#dfe7f1" } } },
      yAxis: [
        { type: "value", name: "PV", axisLabel: { ...axisLabelStyle(), formatter: fmtW }, splitLine: splitLineStyle() },
        { type: "value", name: "购买用户", axisLabel: { ...axisLabelStyle(), formatter: fmtW }, splitLine: { show: false } }
      ],
      series: [
        { name: "PV", type: "bar", data: wd.map((r) => r.pv_cnt), barMaxWidth: 26, itemStyle: { color: "#3b82f6", borderRadius: [5, 5, 0, 0] } },
        { name: "购买用户", type: "line", yAxisIndex: 1, smooth: true, data: wd.map((r) => r.buyer_uv), symbolSize: 6, lineStyle: { width: 2.4, color: "#f59e0b" }, itemStyle: { color: "#f59e0b" } }
      ]
    });
    if (wd.length) {
      const wdPeak = argMax(wd, "pv_cnt");
      const wdLow = argMin(wd, "pv_cnt");
      ins("insightWeekday", `<b>${wdPeak.weekday_name}</b> PV 最高（${fmtW(wdPeak.pv_cnt)}），<b>${wdLow.weekday_name}</b> 最低（${fmtW(wdLow.pv_cnt)}）。`
        + `周内节律稳定，营销排期应向高峰日倾斜，低谷日适合做内容种草与用户唤醒，平滑周内流量波动。`);
    }

    chart("chartBuyerRate").setOption({
      grid: baseGrid({ right: 30 }),
      tooltip: { ...tooltipBase(), formatter: (ps) => `${ps[0].axisValue}<br/>${ps[0].marker}购买率：${pct(ps[0].value)}` },
      xAxis: { type: "category", data: dates, axisLabel: axisLabelStyle(), axisLine: { lineStyle: { color: "#dfe7f1" } } },
      yAxis: { type: "value", axisLabel: { ...axisLabelStyle(), formatter: (v) => (v * 100).toFixed(1) + "%" }, splitLine: splitLineStyle() },
      series: [{
        type: "line", smooth: true, data: rows.map((r) => r.buyer_rate), symbolSize: 6,
        lineStyle: { width: 2.6, color: "#10b981" }, itemStyle: { color: "#10b981" },
        areaStyle: { color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [{ offset: 0, color: "rgba(16,185,129,.30)" }, { offset: 1, color: "rgba(16,185,129,.02)" }]) }
      }]
    });
    if (rows.length) {
      const brAvg = sumBy(rows, "buyer_uv") / Math.max(sumBy(rows, "uv"), 1);
      const brPeak = argMax(rows, "buyer_rate");
      const brLow = argMin(rows, "buyer_rate");
      ins("insightBuyerRate", `区间整体购买率 <b>${pct2(brAvg)}</b>，最高 ${pct2(brPeak.buyer_rate)}（${shortDate(brPeak.dt)}），`
        + `最低 <b class="warn">${pct2(brLow.buyer_rate)}</b>（${shortDate(brLow.dt)}）。购买率明显低于均值的日期应排查流量质量与活动节奏，`
        + `避免“高流量、低转化”造成资源浪费。`);
    }
  }

  function pct2(v) { return (Number(v) * 100).toFixed(2) + "%"; }

  /* ====================== 漏斗 ====================== */
  function renderFunnel() {
    const ud = userData();
    const f = ud ? ud.funnel : (D.funnel_overall || []);
    chart("chartFunnel").setOption({
      tooltip: { ...tooltipBase(), trigger: "item", formatter: (p) => `${p.name}<br/>用户数：${fmt(p.value)}` },
      series: [{
        type: "funnel", left: "9%", right: "9%", top: 16, bottom: 16,
        minSize: "26%", maxSize: "96%", sort: "descending", gap: 6,
        label: { show: true, position: "inside", color: "#fff", fontSize: 13, lineHeight: 20,
          formatter: (p) => `${p.name}\n${fmt(p.value)} 人` },
        itemStyle: { borderColor: "#fff", borderWidth: 2 },
        data: f.map((r, i) => ({
          name: r.step_name, value: r.user_cnt,
          itemStyle: { color: ["#16c5d8", "#38a3f5", "#7c6cf6", "#f59e0b"][i] }
        }))
      }]
    });
    if (f.length) {
      const overall = f[f.length - 1].conv_from_first;
      ins("insightFunnel", `所选区间浏览且购买的用户占浏览用户 <b>${pct(overall)}</b>。收藏及更深包含收藏、加购或购买；加购及更深包含加购或购买。`
        + `按用户区间去重，不要求同一商品或行为先后；各层人数比例不代表严格的顺序路径转化。`);
    }

    $("#funnelSteps").innerHTML = f.map((r) => {
      const width = f.length ? (Number(r.user_cnt) / Number(f[0].user_cnt) * 100) : 0;
      return `<div class="fstep">
        <div class="fstep-top"><span class="fstep-name">${r.step_no}. ${r.step_name}</span>
          <span class="fstep-users">${fmt(r.user_cnt)} 人</span></div>
        <div class="fstep-bar"><span style="width:${Math.max(width, 2).toFixed(1)}%"></span></div>
        <div class="fstep-rate"><span>环节转化 <b>${r.conv_from_prev != null ? pct(r.conv_from_prev) : "-"}</b></span>
          <span>整体转化 <b>${pct(r.conv_from_first)}</b></span></div>
      </div>`;
    }).join("");

    const fd = (D.funnel_daily || []).filter((r) => inRange(String(r.dt).slice(0, 10)));
    chart("chartFunnelDaily").setOption({
      grid: baseGrid(),
      tooltip: { ...tooltipBase(), valueFormatter: (v) => pct(v) },
      legend: { top: 4, right: 6, textStyle: { color: "#6b7a90", fontSize: 11 } },
      xAxis: { type: "category", data: fd.map((r) => shortDate(r.dt)), axisLabel: axisLabelStyle(), axisLine: { lineStyle: { color: "#dfe7f1" } } },
      yAxis: { type: "value", axisLabel: { ...axisLabelStyle(), formatter: (v) => (v * 100).toFixed(1) + "%" }, splitLine: splitLineStyle() },
      series: [
        { name: "浏览→收藏及更深", type: "line", smooth: true, data: fd.map((r) => r.pv_to_fav), symbolSize: 5, lineStyle: { width: 2, color: "#16c5d8" }, itemStyle: { color: "#16c5d8" } },
        { name: "收藏及更深→加购及更深", type: "line", smooth: true, data: fd.map((r) => r.fav_to_cart), symbolSize: 5, lineStyle: { width: 2, color: "#3b82f6" }, itemStyle: { color: "#3b82f6" } },
        { name: "加购及更深→购买", type: "line", smooth: true, data: fd.map((r) => r.cart_to_buy), symbolSize: 5, lineStyle: { width: 2.4, color: "#f59e0b" }, itemStyle: { color: "#f59e0b" } },
        { name: "浏览→购买", type: "line", smooth: true, data: fd.map((r) => r.pv_to_buy), symbolSize: 5, lineStyle: { width: 2, type: "dashed", color: "#7c6cf6" }, itemStyle: { color: "#7c6cf6" } }
      ]
    });
    if (fd.length) {
      ins("insightFunnelDaily", `各日浏览用户中，收藏及更深的平均覆盖比例为 <b>${pct(meanBy(fd, "pv_to_fav"))}</b>，`
        + `购买的平均覆盖比例为 ${pct(meanBy(fd, "pv_to_buy"))}。各日按用户去重，深层行为计入较浅层；这些比例不代表按时间先后完成的路径。`);
    }
  }

  /* ====================== 留存复购 ====================== */
  function renderRetention() {
    const ud = userData();
    const rep = ud ? (ud.rep[0] || {}) : ((D.repurchase_summary || [])[0] || {});
    const ret = (D.retention || []).filter((r) => inRange(String(r.dt).slice(0, 10)));
    const baseRet = sumBy(ret, "active_uv");
    const avgRet = baseRet ? sumBy(ret, "next_day_active_uv") / baseRet : null;
    const cards = [
      { k: "加权次日留存率", v: avgRet == null ? "-" : pct2(avgRet), s: "Σ次日回访 / Σ当日活跃", c: "cyan" },
      { k: "复购率", v: rep.repurchase_rate == null ? "-" : pct2(rep.repurchase_rate), s: "购买≥2 次 / 购买用户", c: "violet" },
      { k: "复购用户数", v: fmt(rep.repurchase_uv), s: "购买用户 " + fmt(rep.buyer_uv) + " 人", c: "blue" },
      { k: "人均购买次数", v: rep.avg_buy_cnt_per_buyer == null ? "-" : Number(rep.avg_buy_cnt_per_buyer).toFixed(2), s: "购买次数 / 购买用户", c: "orange" }
    ];
    $("#retentionCards").innerHTML = cards.map((x) => `
      <div class="kpi ${x.c}"><div class="kpi-kicker">${x.k}</div>
        <div class="kpi-value small">${x.v}</div><div class="kpi-sub">${x.s}</div></div>`).join("");

    chart("chartRetention").setOption({
      grid: baseGrid({ right: 60 }),
      tooltip: { ...tooltipBase(), formatter: (ps) => {
        let h = ps[0].axisValue + "<br/>";
        ps.forEach((p) => { h += `${p.marker}${p.seriesName}：${p.seriesName.includes("率") ? pct(p.value) : fmt(p.value)}<br/>`; });
        return h;
      }},
      legend: { top: 4, right: 6, textStyle: { color: "#6b7a90", fontSize: 11 } },
      xAxis: { type: "category", data: ret.map((r) => shortDate(r.dt)), axisLabel: axisLabelStyle(), axisLine: { lineStyle: { color: "#dfe7f1" } } },
      yAxis: [
        { type: "value", name: "用户数", axisLabel: { ...axisLabelStyle(), formatter: fmtW }, splitLine: splitLineStyle() },
        { type: "value", name: "留存率", axisLabel: { ...axisLabelStyle(), formatter: (v) => (v * 100).toFixed(0) + "%" }, splitLine: { show: false } }
      ],
      series: [
        { name: "当日活跃", type: "bar", data: ret.map((r) => r.active_uv), barMaxWidth: 22, itemStyle: { color: "rgba(22,197,216,.75)", borderRadius: [4, 4, 0, 0] } },
        { name: "次日活跃", type: "bar", data: ret.map((r) => r.next_day_active_uv), barMaxWidth: 22, itemStyle: { color: "rgba(59,130,246,.75)", borderRadius: [4, 4, 0, 0] } },
        { name: "次日留存率", type: "line", yAxisIndex: 1, smooth: true, data: ret.map((r) => r.retention_rate), symbolSize: 6, lineStyle: { width: 2.4, color: "#f59e0b" }, itemStyle: { color: "#f59e0b" } }
      ]
    });
    if (ret.length) {
      const best = argMax(ret, "retention_rate");
      const worst = argMin(ret, "retention_rate");
      ins("insightRetention", `区间加权次日留存率为 <b>${pct2(avgRet)}</b>，单日最高 ${pct2(best.retention_rate)}（${shortDate(best.dt)}），`
        + `最低 ${pct2(worst.retention_rate)}（${shortDate(worst.dt)}）。以所选日期为观察日，次日可以在筛选区间外；数据末日没有次日记录，不纳入计算。`);
    }

    const dist = ud ? ud.repDist : (D.repurchase_dist || []);
    chart("chartRepurchase").setOption({
      grid: baseGrid({ right: 26 }),
      tooltip: { ...tooltipBase(), formatter: (p) => `${p[0].axisValue}<br/>用户数：${fmt(p[0].value)}` },
      xAxis: { type: "category", data: dist.map((r) => r.buy_cnt_bucket), axisLabel: { ...axisLabelStyle(), interval: 0 }, axisLine: { lineStyle: { color: "#dfe7f1" } } },
      yAxis: { type: "value", name: "用户数", axisLabel: { ...axisLabelStyle(), formatter: fmtW }, splitLine: splitLineStyle() },
      series: [{
        type: "bar", data: dist.map((r, i) => ({ value: r.user_cnt, itemStyle: { color: PALETTE[i % PALETTE.length], borderRadius: [5, 5, 0, 0] } })),
        barMaxWidth: 30, label: { show: true, position: "top", formatter: (p) => fmt(p.value), color: "#6b7a90", fontSize: 10 }
      }]
    });
    if (dist.length) {
      const dTotal = sumBy(dist, "user_cnt");
      const onceRow = dist.find((r) => Number(r.bucket_order) === 1) || dist[0];
      const once = Number(onceRow.user_cnt || 0);
      const repeatShare = dTotal ? 1 - once / dTotal : 0;
      ins("insightRepurchase", `购买 1 次的用户占 <b>${pct1(1 - repeatShare)}</b>，2 次及以上占 <b class="warn">${pct1(repeatShare)}</b>。`
        + `复购按购买日志次数定义；源数据没有订单号、金额或退款信息，不能据此估算订单复购率和客户营收价值。`);
    }

    const act = ud ? ud.act : (D.activity_dist || []);
    chart("chartActivity").setOption({
      grid: baseGrid({ right: 26 }),
      tooltip: { ...tooltipBase(), formatter: (p) => `${p[0].axisValue}<br/>用户数：${fmt(p[0].value)}<br/>占比：${pct1(p[0].data.ratio)}` },
      xAxis: { type: "category", data: act.map((r) => r.active_days_bucket), axisLabel: { ...axisLabelStyle(), interval: 0 }, axisLine: { lineStyle: { color: "#dfe7f1" } } },
      yAxis: { type: "value", name: "用户数", axisLabel: { ...axisLabelStyle(), formatter: fmtW }, splitLine: splitLineStyle() },
      series: [{
        type: "bar", data: act.map((r, i) => ({ value: r.user_cnt, ratio: r.user_ratio, itemStyle: { color: ["#16c5d8", "#34b7e8", "#3b82f6", "#6d7cf6", "#7c6cf6", "#a56cf6"][i % 6], borderRadius: [5, 5, 0, 0] } })),
        barMaxWidth: 34,
        label: { show: true, position: "top", formatter: (p) => fmtW(p.value) + " / " + pct1(p.data.ratio), color: "#6b7a90", fontSize: 10 }
      }]
    });
    if (act.length) {
      const topBucket = argMax(act, "user_cnt");
      ins("insightActivity", `活跃天数最集中的区间是 <b>${topBucket.active_days_bucket}</b>（${fmt(topBucket.user_cnt)} 人，占 ${pct1(topBucket.user_ratio)}）。`
        + `多数用户活跃深度有限，日活仍有提升空间，可用签到、任务体系与消息推送增加回访频次，培育高频活跃用户。`);
    }
  }

  /* ====================== 商品类目 ====================== */
  function renderProduct() {
    const pd = productData();
    $("#productRankHint").textContent = pd ? "所选区间候选集内，按购买次数排序" : "按购买次数排序";
    const items = (pd ? pd.allItems : (D.top_items || [])).slice(0, 15);
    chart("chartTopItems").setOption({
      grid: baseGrid({ left: 16, right: 66, top: 12, bottom: 18 }),
      tooltip: { ...tooltipBase(), trigger: "item", formatter: (p) => {
        const d = items[p.dataIndex];
        return `商品 #${d.item_id}<br/>类目 #${d.category_id}<br/>浏览：${fmt(d.pv_cnt)}<br/>加购：${fmt(d.cart_cnt)}<br/>购买：${fmt(d.buy_cnt)}<br/>购买用户：${fmt(d.buyer_uv)}<br/>购买/浏览次数比：${pct(d.conversion_rate)}`;
      }},
      xAxis: { type: "value", axisLabel: { ...axisLabelStyle(), formatter: fmtW }, splitLine: splitLineStyle() },
      yAxis: {
        type: "category", inverse: true,
        data: items.map((r) => `#${r.item_id}`),
        axisLabel: { ...axisLabelStyle(), fontSize: 10 }, axisTick: { show: false }, axisLine: { show: false }
      },
      series: [{
        type: "bar", data: items.map((r) => r.buy_cnt), barMaxWidth: 15,
        itemStyle: { borderRadius: [0, 5, 5, 0], color: new echarts.graphic.LinearGradient(1, 0, 0, 0, [{ offset: 0, color: "#f59e0b" }, { offset: 1, color: "#ffd28a" }]) },
        label: { show: true, position: "right", formatter: (p) => fmt(p.value), color: "#6b7a90", fontSize: 10 }
      }]
    });
    if (items.length) {
      const buyTotal = sumBy(filteredOverview(), "buy_cnt");
      const top15Buy = sumBy(items, "buy_cnt");
      const first = items[0];
      const share = buyTotal ? top15Buy / buyTotal : 0;
      ins("insightTopItems", `购买第一的商品 <b>#${first.item_id}</b>（类目 #${first.category_id}）购买日志 <b>${fmt(first.buy_cnt)}</b> 次、`
        + `购买/浏览次数比 ${pct(first.conversion_rate)}；Top 15 合计 ${fmt(top15Buy)} 次，占全部购买的 ${pct1(share)}。`
        + `头部商品${share >= 0.2 ? "集中度较高" : "集中度不高"}，可作为爆款运营与关联推荐的核心，并用头部流量带动长尾商品。`);
    }

    const catAll = pd ? pd.catsAll : (D.category_kpi || []);
    const cats = catAll.slice(0, 12);
    const catRateName = pd ? "加权日购买率" : "用户购买率";
    const catBuyerName = pd ? "购买人日" : "购买用户";
    const catUvName = pd ? "活跃人日" : "去重用户";
    const catChart = chart("chartCategories");
    catChart.setOption({
      grid: baseGrid({ right: 56 }),
      tooltip: { ...tooltipBase(), formatter: (ps) => {
        const idx = ps[0].dataIndex; const d = cats[idx];
        return `类目 #${d.category_id}<br/>PV：${fmt(d.pv_cnt)}<br/>${catUvName}：${fmt(d.uv)}<br/>${catBuyerName}：${fmt(d.buyer_uv)}<br/>${catRateName}：${pct(d.conversion_rate)}`;
      }},
      xAxis: { type: "category", data: cats.map((r) => "#" + r.category_id), axisLabel: { ...axisLabelStyle(), fontSize: 10, rotate: 28 }, axisLine: { lineStyle: { color: "#dfe7f1" } } },
      yAxis: [
        { type: "value", name: "PV", axisLabel: { ...axisLabelStyle(), formatter: fmtW }, splitLine: splitLineStyle() },
        { type: "value", name: catRateName, axisLabel: { ...axisLabelStyle(), formatter: (v) => (v * 100).toFixed(0) + "%" }, splitLine: { show: false } }
      ],
      series: [
        { name: "PV", type: "bar", data: cats.map((r, i) => ({ value: r.pv_cnt, itemStyle: { color: PALETTE[i % PALETTE.length], borderRadius: [4, 4, 0, 0], cursor: "pointer" } })), barMaxWidth: 28 },
        { name: catRateName, type: "line", yAxisIndex: 1, data: cats.map((r) => r.conversion_rate), symbolSize: 5, lineStyle: { width: 2, color: "#0f172a" }, itemStyle: { color: "#0f172a" } }
      ]
    });
    catChart.off("click");
    catChart.on("click", (p) => {
      const d = cats[p.dataIndex];
      if (d) drillToCategory(d.category_id);
    });
    if (cats.length) {
      const c0 = cats[0];
      ins("insightCategories", `类目 <b>#${c0.category_id}</b> PV 最高（${fmtW(c0.pv_cnt)}，占 ${pct1(c0.pv_share)}），`
        + `${catBuyerName} ${fmt(c0.buyer_uv)} ${pd ? "人日" : "人"}、${catRateName} ${pct(c0.conversion_rate)}。头部类目贡献主要流量，`
        + `可点击柱条下钻查看该类目 Top 商品，用于选品与详情页优化。`
        + (pd ? " 人日按每日去重后累计，不是区间去重人数；加权日购买率=购买人日/活跃人日。" : ""));
    }

    const scatter = catAll.map((r) => [Number(r.pv_cnt), Number(r.conversion_rate) * 100, Number(r.buyer_uv), r.category_id]);
    chart("chartCategoryScatter").setOption({
      grid: baseGrid({ left: 58, bottom: 40 }),
      tooltip: { ...tooltipBase(), trigger: "item", formatter: (p) => `类目 #${p.value[3]}<br/>PV：${fmt(p.value[0])}<br/>${catRateName}：${p.value[1].toFixed(2)}%<br/>${catBuyerName}：${fmt(p.value[2])}` },
      xAxis: { type: "log", name: "PV", nameTextStyle: { color: "#93a3b8", fontSize: 10 }, axisLabel: { ...axisLabelStyle(), formatter: fmtW }, splitLine: splitLineStyle() },
      yAxis: { type: "value", name: catRateName, nameTextStyle: { color: "#93a3b8", fontSize: 10 }, axisLabel: { ...axisLabelStyle(), formatter: (v) => v.toFixed(1) + "%" }, splitLine: splitLineStyle() },
      series: [{
        type: "scatter",
        data: scatter,
        symbolSize: (val) => Math.max(7, Math.min(30, Math.sqrt(Number(val[2])) / 2.2)),
        itemStyle: { color: "rgba(59,130,246,.62)", borderColor: "#3b82f6", borderWidth: 1 }
      }]
    });
    if (catAll.length) {
      const pvMed = median(catAll.map((r) => r.pv_cnt));
      const convMed = median(catAll.map((r) => r.conversion_rate));
      const highLow = catAll.filter((r) => Number(r.pv_cnt) >= pvMed && Number(r.conversion_rate) < convMed)
        .sort((a, b) => Number(b.pv_cnt) - Number(a.pv_cnt))[0];
      const highHigh = catAll.filter((r) => Number(r.pv_cnt) >= pvMed && Number(r.conversion_rate) >= convMed)
        .sort((a, b) => Number(b.pv_cnt) - Number(a.pv_cnt))[0];
      let html = `横轴为 PV 规模、纵轴为${catRateName}，气泡大小代表${catBuyerName}。`;
      if (highLow) {
        html += `高流量但转化低于中位数的类目如 <b>#${highLow.category_id}</b>（PV ${fmtW(highLow.pv_cnt)}，转化 ${pct(highLow.conversion_rate)}），`
          + `是详情页、价格与评价优化的重点；`;
      }
      if (highHigh) {
        html += `<b class="good">#${highHigh.category_id}</b> 兼具高流量与高转化（${pct(highHigh.conversion_rate)}），适合加大曝光与投放。`;
      }
      ins("insightCategoryScatter", html);
    }

    const aband = (pd ? pd.abandAll : (D.cart_no_buy_items || [])).slice(0, 15);
    chart("chartCartAbandon").setOption({
      grid: baseGrid({ left: 16, right: 66, top: 12, bottom: 18 }),
      tooltip: { ...tooltipBase(), trigger: "item", formatter: (p) => {
        const d = aband[p.dataIndex];
        return `商品 #${d.item_id}<br/>类目 #${d.category_id}<br/>加购用户：${fmt(d.cart_uv)}<br/>同区间也购买：${fmt(d.buyer_uv)}<br/>加购未购：${fmt(d.abandon_uv)}<br/>加购转化率：${pct(d.cart_to_buy_rate)}`;
      }},
      xAxis: { type: "value", axisLabel: { ...axisLabelStyle(), formatter: fmtW }, splitLine: splitLineStyle() },
      yAxis: { type: "category", inverse: true, data: aband.map((r) => `#${r.item_id}`), axisLabel: { ...axisLabelStyle(), fontSize: 10 }, axisTick: { show: false }, axisLine: { show: false } },
      series: [{
        type: "bar", data: aband.map((r) => r.abandon_uv), barMaxWidth: 15,
        itemStyle: { borderRadius: [0, 5, 5, 0], color: new echarts.graphic.LinearGradient(1, 0, 0, 0, [{ offset: 0, color: "#ef4444" }, { offset: 1, color: "#fca5a5" }]) },
        label: { show: true, position: "right", formatter: (p) => fmt(p.value), color: "#6b7a90", fontSize: 10 }
      }]
    });
    if (aband.length) {
      const a0 = argMax(aband, "abandon_uv");
      const totalAbandon = sumBy(aband, "abandon_uv");
      ins("insightCartAbandon", `加购未购人数最多的是商品 <b>#${a0.item_id}</b>（${fmt(a0.abandon_uv)} 人，加购用户购买覆盖率仅 `
        + `<b class="warn">${pct(a0.cart_to_buy_rate)}</b>）；Top 15 合计 ${fmt(totalAbandon)} 人。`
        + `加购后未购买是距成交最近的流失，建议对这类商品做定向发券、库存与价格提醒，促成临门一脚。`);
    }

    state.drillCategory = null;
    renderItemTable(pd);
  }

  function renderItemTable(pd) {
    let rows, title;
    if (state.drillCategory != null) {
      if (pd) {
        rows = pd.allItems
          .filter((r) => String(r.category_id) === String(state.drillCategory))
          .slice(0, 5)
          .map((r, i) => Object.assign({ item_rank: i + 1 }, r));
      } else {
        rows = (D.category_top_items || []).filter((r) => String(r.category_id) === String(state.drillCategory));
      }
      title = `类目下钻：类目 #${state.drillCategory} 的 Top 商品`;
      $("#rollupBtn").classList.remove("hidden");
    } else if (pd) {
      rows = pd.allItems.slice(0, 20).map((r, i) => Object.assign({ item_rank: i + 1 }, r));
      title = "类目下钻：全部热门商品";
      $("#rollupBtn").classList.add("hidden");
    } else {
      rows = (D.top_items || []).slice(0, 20).map((r) => ({
        item_rank: r.rank_no, item_id: r.item_id, category_id: r.category_id,
        pv_cnt: r.pv_cnt, cart_cnt: r.cart_cnt, buy_cnt: r.buy_cnt,
        buyer_uv: r.buyer_uv, conversion_rate: r.conversion_rate
      }));
      title = "类目下钻：全部热门商品";
      $("#rollupBtn").classList.add("hidden");
    }
    $("#drillTitle").textContent = title;
    if (!rows.length) {
      $("#itemTable tbody").innerHTML = `<tr><td colspan="8" style="color:#8c9bb0;text-align:center;padding:18px">该维度暂无下钻明细（仅对 Top 类目提供下钻）</td></tr>`;
      ins("insightItemTable", "当前维度暂无下钻明细，可返回全部热门商品查看整体 Top 商品结构。");
      return;
    }
    $("#itemTable tbody").innerHTML = rows.map((r) => `
      <tr><td>${r.item_rank}</td><td>#${r.item_id}</td><td>#${r.category_id}</td>
      <td class="num">${fmt(r.pv_cnt)}</td><td class="num">${fmt(r.cart_cnt)}</td>
      <td class="num">${fmt(r.buy_cnt)}</td><td class="num">${fmt(r.buyer_uv)}</td>
      <td class="num">${pct(r.conversion_rate)}</td></tr>`).join("");
    const totalBuy = sumBy(rows, "buy_cnt");
    const bestConv = argMax(rows, "conversion_rate");
    const scope = state.drillCategory != null ? `类目 #${state.drillCategory}` : "全部热门商品";
    ins("insightItemTable", `${scope}下共 ${rows.length} 个商品，合计购买 <b>${fmt(totalBuy)}</b> 次；`
      + `转化率最高的是 <b>#${bestConv.item_id}</b>（${pct(bestConv.conversion_rate)}，购买 ${fmt(bestConv.buy_cnt)} 次）。`
      + `可优先扶持高转化商品扩大曝光，并针对高浏览低购买商品优化价格与详情页。`);
  }

  function drillToCategory(catId) {
    state.drillCategory = catId;
    renderItemTable(productData());
    $("#itemTable").scrollIntoView({ behavior: "smooth", block: "center" });
  }

  function rollup() {
    state.drillCategory = null;
    renderItemTable(productData());
  }

  /* ====================== 用户时段 ====================== */
  function renderUser() {
    const ud = userData();
    const seg = ud ? ud.seg : (D.user_segment || []);
    chart("chartSegment").setOption({
      tooltip: { ...tooltipBase(), trigger: "item", formatter: (p) => `${p.name}<br/>用户数：${fmt(p.value)}<br/>占比：${pct1(p.data.ratio)}` },
      legend: { bottom: 0, textStyle: { color: "#6b7a90", fontSize: 10 } },
      series: [{
        type: "pie", radius: ["42%", "68%"], center: ["50%", "44%"],
        itemStyle: { borderColor: "#fff", borderWidth: 2, borderRadius: 4 },
        label: { show: false },
        data: seg.map((r, i) => ({ name: r.segment_name, value: r.user_cnt, ratio: r.user_ratio, itemStyle: { color: PALETTE[i % PALETTE.length] } }))
      }]
    });
    if (seg.length) {
      const sTop = argMax(seg, "user_cnt");
      ins("insightSegment", `占比最高的分层是 <b>${sTop.segment_name}</b>（${fmt(sTop.user_cnt)} 人，占 ${pct1(sTop.user_ratio)}，`
        + `人均行为 ${Number(sTop.avg_behavior).toFixed(1)} 次）。可对高活跃高频分层做回访维护，对低活跃分层做唤醒与首购激励，`
        + `实现分层差异化运营。`);
    }

    const bl = ud ? ud.bl : (D.buyer_level || []);
    const levelColors = ["#94a3b8", "#16c5d8", "#3b82f6", "#7c6cf6"];
    $("#buyerLegend").innerHTML = bl.map(r =>
      `<span style="--level-color:${levelColors[r.level_order - 1]}">${r.buyer_level}<b>${fmt(r.user_cnt)}</b>${pct1(r.user_ratio)}</span>`
    ).join("");
    chart("chartBuyerLevel").setOption({
      title: {
        text: fmt(sumBy(bl, "user_cnt")), subtext: "用户总数", left: "center", top: "middle",
        itemGap: 4, textStyle: { color: "#16263c", fontSize: 21 }
      },
      tooltip: { ...tooltipBase(), trigger: "item", formatter: p => `${p.name}<br/>用户数：${fmt(p.value)}<br/>占比：${pct(p.data.ratio)}` },
      series: [{
        type: "pie", radius: ["56%", "92%"], center: ["50%", "50%"],
        itemStyle: { borderColor: "#fff", borderWidth: 2 },
        label: { show: false },
        data: bl.map(r => ({ name: r.buyer_level, value: r.user_cnt, ratio: r.user_ratio, itemStyle: { color: levelColors[r.level_order - 1] } }))
      }]
    });
    if (bl.length) {
      const bTop = argMax(bl, "user_cnt");
      ins("insightBuyerLevel", `买家层级中 <b>${bTop.buyer_level}</b> 人数最多（${fmt(bTop.user_cnt)} 人，占 ${pct1(bTop.user_ratio)}）。`
        + `运营重点是推动未购与首购用户向上迁移，扩大腰部购买人群，并维护高频买家避免流失。`);
    }

    const hr = ud ? ud.hour : (D.hour_trend || []);
    chart("chartHourMini").setOption({
      grid: { left: 8, right: 8, top: 14, bottom: 8, containLabel: false },
      tooltip: { ...tooltipBase(), formatter: (p) => `${p[0].axisValue}:00<br/>PV：${fmt(p[0].value)}` },
      xAxis: { type: "category", data: hr.map((r) => r.hour_key), show: false },
      yAxis: { type: "value", show: false },
      series: [{
        type: "line", smooth: true, symbol: "none", data: hr.map((r) => r.pv_cnt),
        lineStyle: { width: 2, color: "#16c5d8" },
        areaStyle: { color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [{ offset: 0, color: "rgba(22,197,216,.45)" }, { offset: 1, color: "rgba(22,197,216,0)" }]) }
      }]
    });
    if (hr.length) {
      const hrPeak = argMax(hr, "pv_cnt");
      ins("insightHourMini", `全天流量在 <b>${hrPeak.hour_key}:00</b> 达到峰值（PV ${fmtW(hrPeak.pv_cnt)}，占全天 ${pct1(hrPeak.pv_share)}），`
        + `夜间低谷明显，资源投放应聚焦高峰时段。`);
    }

    const hourRateName = ud ? "加权日购买率" : "用户购买率";
    chart("chartHour").setOption({
      grid: baseGrid({ right: 62 }),
      tooltip: { ...tooltipBase(), formatter: (ps) => {
        let h = ps[0].axisValue + ":00<br/>";
        ps.forEach((p) => { h += `${p.marker}${p.seriesName}：${p.seriesName.includes("率") ? pct(p.value) : fmt(p.value)}<br/>`; });
        return h;
      }},
      legend: { top: 4, right: 6, textStyle: { color: "#6b7a90", fontSize: 11 } },
      xAxis: { type: "category", data: hr.map((r) => r.hour_key + ":00"), axisLabel: { ...axisLabelStyle(), interval: 1 }, axisLine: { lineStyle: { color: "#dfe7f1" } } },
      yAxis: [
        { type: "value", name: "次数", axisLabel: { ...axisLabelStyle(), formatter: fmtW }, splitLine: splitLineStyle() },
        { type: "value", name: "转化率", axisLabel: { ...axisLabelStyle(), formatter: (v) => (v * 100).toFixed(1) + "%" }, splitLine: { show: false } }
      ],
      series: [
        { name: "PV", type: "bar", data: hr.map((r) => r.pv_cnt), barMaxWidth: 16, itemStyle: { color: "rgba(22,197,216,.72)", borderRadius: [3, 3, 0, 0] } },
        { name: "购买次数", type: "bar", data: hr.map((r) => r.buy_cnt), barMaxWidth: 16, itemStyle: { color: "rgba(124,108,246,.72)", borderRadius: [3, 3, 0, 0] } },
        { name: hourRateName, type: "line", yAxisIndex: 1, smooth: true, data: hr.map((r) => r.conversion_rate), symbolSize: 5, lineStyle: { width: 2.2, color: "#f59e0b" }, itemStyle: { color: "#f59e0b" } }
      ]
    });
    if (hr.length) {
      const pvMed = median(hr.map((r) => r.pv_cnt));
      const cand = hr.filter((r) => Number(r.pv_cnt) >= pvMed);
      const peak = argMax(hr, "pv_cnt");
      const lowH = argMin(hr, "pv_cnt");
      const bestConv = argMax(cand.length ? cand : hr, "conversion_rate");
      ins("insightHour", `PV 峰值出现在 <b>${peak.hour_key}:00</b>（${fmtW(peak.pv_cnt)}，占全天 ${pct1(peak.pv_share)}），`
        + `${lowH.hour_key}:00 最低；在主要流量时段中，<b class="good">${bestConv.hour_key}:00</b> 的${hourRateName}最高`
        + `（${pct(bestConv.conversion_rate)}）。建议把推送与促销集中在高流量且高转化时段，提升触达与成交效率。`
        + (ud ? " 自选区间按活跃人日和购买人日累计，加权日购买率=购买人日/活跃人日，不是区间去重用户购买率。" : ""));
    }

    $("#segmentTable tbody").innerHTML = seg.map((r) => `
      <tr><td><b>${r.segment_name}</b></td><td class="num">${fmt(r.user_cnt)}</td>
      <td class="num">${pct(r.user_ratio)}</td><td class="num">${fmt(r.buyer_cnt)}</td>
      <td class="num">${Number(r.avg_behavior).toFixed(1)}</td>
      <td class="num">${Number(r.avg_buy).toFixed(2)}</td></tr>`).join("");
  }

  /* ====================== 筛选与导航 ====================== */
  function renderCrossTheme() {
    const { segments, categories, hours } = D.cross_theme || {};
    if (!segments?.length || !Array.isArray(categories) || !hours?.length) {
      const error = $("#crossError");
      error.textContent = "跨主题数据未加载完整。请按 Ctrl + F5 刷新，或检查 dashboard/data 下的 bundle.js 和 cross_theme.json。";
      for (const child of $("#view-cross").children) child.classList.toggle("hidden", child !== error);
      return;
    }
    const filters = $("#segmentFilters");
    const groups = [...new Set(segments.map(r => r.user_segment))];
    const selectGroup = name => {
      for (const button of filters.children) {
        button.setAttribute("aria-pressed", String(button.textContent === name));
      }
      const rows = segments.filter(r => r.user_segment === name);
      const first = rows[0];
      const users = D.user_segment.find(r => r.segment_name === name).user_cnt;
      $("#crossSegments tbody").innerHTML = rows.map(r => `
        <tr><td>#${r.category_id}</td><td><span class="share" aria-hidden="true"><i style="width:${100 * r.behavior_cnt / first.behavior_cnt}%"></i></span>${fmt(r.behavior_cnt)}</td>
        <td>${pct(r.behavior_cnt / r.segment_total)}</td>
        <td>${fmt(r.active_uv)}</td><td>${fmt(r.buy_cnt)}</td></tr>`).join("");
      ins("crossSummary", `本组共 <b>${fmt(users)}</b> 人，行为次数最多的类目为 <b>#${first.category_id}</b>，覆盖 ${fmt(first.active_uv)} 人（${pct(first.active_uv / users)}）。排名反映互动量，购买次数单独列示。`);
    };
    if (!filters.children.length) {
      for (const name of groups) {
        const button = document.createElement("button");
        button.type = "button";
        button.textContent = name;
        button.onclick = () => selectGroup(name);
        filters.appendChild(button);
      }
      if (groups.length) selectGroup(groups[0]);
    }
    const benchmark = categories[0];
    $("#crossBenchmark").textContent = benchmark
      ? `在浏览量前 100 的类目中，筛选浏览量不低于均值（${fmt(benchmark.avg_pv)}）且购买率低于均值（${pct(benchmark.avg_rate)}）的类目。`
      : "当前没有同时满足两个条件的类目。";
    $("#crossCategories tbody").innerHTML = categories.map(r => `
      <tr><td>#${r.category_id}</td><td>${fmt(r.pv_cnt)}</td><td>${fmt(r.uv)}</td>
      <td>${fmt(r.buyer_uv)}</td><td>${pct(r.buyer_rate)}</td></tr>`).join("");
    chart("chartCrossHours").setOption({
      grid: baseGrid({ left: 4, right: 4, top: 48, bottom: 8 }),
      legend: { top: 0 },
      tooltip: { ...tooltipBase(), confine: true, formatter: ([point]) => {
        const r = hours[point.dataIndex];
        return `${r.hour_key} 时<br/>浏览量：${fmt(r.pv_cnt)}<br/>买家 / 活跃人数：${fmt(r.buyer_uv)} / ${fmt(r.uv)}<br/>购买率：${pct(r.buyer_rate)}`;
      }},
      xAxis: { type: "category", data: hours.map(r => r.hour_key + "时"), axisLabel: axisLabelStyle() },
      yAxis: [
        { type: "value", axisLabel: { ...axisLabelStyle(), formatter: fmtW }, splitLine: splitLineStyle() },
        { type: "value", axisLabel: { ...axisLabelStyle(), formatter: pct1 }, splitLine: { show: false } }
      ],
      series: [
        { name: "浏览量", type: "bar", data: hours.map(r => r.pv_cnt), itemStyle: { color: PALETTE[0] } },
        { name: "购买率", type: "line", yAxisIndex: 1, data: hours.map(r => r.buyer_rate), color: PALETTE[2] }
      ]
    });
    if (hours.length) {
      const peak = argMax(hours, "pv_cnt"), best = argMax(hours, "buyer_rate");
      ins("crossHoursSummary", `<b>${peak.hour_key} 时</b>浏览量最高（${fmt(peak.pv_cnt)} 次），<b>${best.hour_key} 时</b>购买率最高（${pct(best.buyer_rate)}）。`);
    }
  }

  function setupFilters() {
    const rows = D.overview || [];
    if (!rows.length) return;
    const dates = rows.map((r) => String(r.dt).slice(0, 10)).sort();
    const min = dates[0], max = dates[dates.length - 1];
    const fromEl = $("#dateFrom"), toEl = $("#dateTo");
    fromEl.min = toEl.min = min; fromEl.max = toEl.max = max;
    state.min = min; state.max = max;

    const q = new URLSearchParams(location.search);
    let a = q.get("from") || min, b = q.get("to") || max;
    a = a < min ? min : (a > max ? max : a);
    b = b < min ? min : (b > max ? max : b);
    if (a > b) { const t = a; a = b; b = t; }
    fromEl.value = a; toEl.value = b;
    state.from = a; state.to = b;
    $("#filterBadge").textContent = (a === min && b === max) ? "全部日期" : `${shortDate(a)} ~ ${shortDate(b)}`;

    function apply() {
      let a = fromEl.value, b = toEl.value;
      if (!a || !b) return;
      if (a > b) { const t = a; a = b; b = t; }
      state.from = a; state.to = b;
      $("#filterBadge").textContent = (a === min && b === max) ? "全部日期" : `${shortDate(a)} ~ ${shortDate(b)}`;
      renderDashboard();
      renderFunnel();
      renderRetention();
      renderProduct();
      renderUser();
    }
    fromEl.onchange = apply;
    toEl.onchange = apply;
    $("#resetFilter").onclick = () => {
      fromEl.value = min; toEl.value = max; apply();
    };
  }

  const VIEW_TITLES = {
    cross: ["跨主题分析", "用户与商品、流量与购买表现的全周期对照"],
    overview: ["数仓概览", "分层架构、数据质量与指标口径"],
    dashboard: ["大盘概览", "流量规模、行为构成与每日购买率"],
    funnel: ["行为到达", "区间去重与嵌套到达比例，不要求同商品或行为先后"],
    retention: ["留存复购", "次日留存、复购率与用户活跃深度"],
    product: ["商品类目", "热门商品、类目分布与加购未购分析"],
    user: ["用户时段", "最近活跃、活跃天数、购买次数分层与 24 小时行为节律"]
  };

  function activateView(v) {
    if (!VIEW_TITLES[v]) v = "overview";
    $$(".nav-item").forEach((b) => b.classList.toggle("active", b.dataset.view === v));
    $$(".view").forEach((s) => s.classList.toggle("active", s.id === "view-" + v));
    $(".filters").classList.toggle("hidden", v === "cross");
    $("#crossPeriod").classList.toggle("hidden", v !== "cross");
    $("#crossPeriod").textContent = `全周期  ${state.min} 至 ${state.max}`;
    $("#pageTitle").textContent = VIEW_TITLES[v][0];
    $("#pageSub").textContent = VIEW_TITLES[v][1];
    requestAnimationFrame(() => {
      Object.values(charts).forEach((c) => c.resize());
      if (v === "dashboard") renderDashboard();
      if (v === "funnel") renderFunnel();
      if (v === "retention") renderRetention();
      if (v === "product") renderProduct();
      if (v === "user") renderUser();
      if (v === "cross") renderCrossTheme();
    });
  }

  function setupNav() {
    $$(".nav-item").forEach((btn) => {
      btn.onclick = () => {
        const v = btn.dataset.view;
        if (location.hash.slice(1) === v) activateView(v);
        else location.hash = v;
      };
    });
    window.addEventListener("hashchange", () => activateView(location.hash.slice(1)));
    $("#rollupBtn").onclick = rollup;
  }

  function renderMeta() {
    const m = D.meta || {};
    const dr = m.date_range || [];
    $("#sideDateRange").textContent = dr[0] && dr[1] ? `${shortDate(dr[0])} ~ ${shortDate(dr[1])}` : "--";
    $("#sideRows").textContent = m.rows_kept ? `有效行为 ${fmtW(m.rows_kept)} 条` : "";
    $("#footerMeta").textContent = [m.generated_at ? "生成于 " + m.generated_at : "", m.unique_users ? `用户 ${fmt(m.unique_users)}` : "", m.unique_items ? `商品 ${fmt(m.unique_items)}` : ""].filter(Boolean).join(" · ");
    document.title = "淘宝用户行为离线数据仓库 · 分析看板";
  }

  async function main() {
    try {
      D = await loadData();
    } catch (e) {
      document.body.innerHTML = `<div style="padding:40px;font-family:Microsoft YaHei;color:#b91c1c">
        <h2>看板数据加载失败</h2><p>请先运行 <code>python etl/run_all.py</code> 生成 dashboard/data/bundle.js，或通过本地 HTTP 服务打开。</p>
        <pre>${e}</pre></div>`;
      return;
    }
    renderMeta();
    renderOverview();
    setupNav();
    setupFilters();
    renderDashboard();
    renderFunnel();
    renderRetention();
    renderProduct();
    renderUser();
    activateView(location.hash.slice(1));
    window.addEventListener("resize", () => Object.values(charts).forEach((c) => c.resize()));
  }

  main();
})();
