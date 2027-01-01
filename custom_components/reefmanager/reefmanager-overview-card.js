// SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
// Required Notice: Copyright 2026 mariohaas (https://github.com/mariohaas/reefmanager-homeassistant)
// https://polyformproject.org/licenses/noncommercial/1.0.0
/*
 * ReefManager Overview Card 1.1.0
 * Read-only dashboard for the local ReefManager HA integration.
 * Uses only the HA state snapshot; no HTTP requests, services or device writes.
 */
(() => {
  "use strict";
  const TAG = "reefmanager-overview-card";
  if (customElements.get(TAG)) return;

  const CSS = `
    :host {
      display: block;
      --rm-text: var(--primary-text-color, #202b30);
      --rm-muted: var(--secondary-text-color, #687881);
      --rm-surface: var(--card-background-color, var(--ha-card-background, #fff));
      --rm-line: var(--divider-color, rgba(122,140,151,.21));
      --rm-primary: #269b88;
      --rm-temp: #d78a42;
      --rm-ph: #459cc8;
      --rm-track: color-mix(in srgb, var(--rm-muted) 20%, transparent);
      color: var(--rm-text);
      font-family: var(--paper-font-body1_-_font-family, Roboto, system-ui, sans-serif);
      -webkit-font-smoothing: antialiased;
    }
    * { box-sizing: border-box; }
    ha-card { display:block; overflow:hidden; background:var(--rm-surface); }
    .card { padding:18px 15px 16px; container-type:inline-size; }
    .header { display:flex; align-items:center; justify-content:space-between; gap:8px; margin:0 2px 15px; }
    .heading { margin:0; font-size:20px; font-weight:650; letter-spacing:-.4px; line-height:1.2; overflow-wrap:anywhere; }
    .connection { background:none; border:0; padding:4px; cursor:pointer; display:flex; align-items:center; gap:6px; font-size:12px; color:var(--rm-muted); white-space:nowrap; }
    .dot { width:8px; height:8px; border-radius:50%; background:var(--rm-muted); flex-shrink:0; }
    .connection.on .dot { background:var(--success-color, #2f9d76); }
    .connection.off .dot { background:var(--error-color, #d55d5d); }
    .metrics { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:10px; }
    .metric {
      display:block; position:relative; background:color-mix(in srgb, var(--accent) 4%, var(--rm-surface));
      border:1px solid var(--rm-line); border-radius:14px; padding:12px 11px 11px;
      text-align:left; color:var(--rm-text); min-width:0; width:100%;
      font:inherit; appearance:none; cursor:pointer; outline:none;
    }
    .metric:disabled { cursor:default; opacity:1; }
    .metric:focus-visible, .tank:focus-visible { outline:2px solid var(--primary-color, #459cc8); outline-offset:2px; }
    .metric-label { font-size:12px; color:var(--rm-muted); font-weight:600; line-height:1.3; }
    .value-line { display:flex; align-items:baseline; gap:4px; margin:5px 0 2px; white-space:nowrap; }
    .metric-value { font-size:clamp(23px, 8cqw, 34px); font-weight:650; font-variant-numeric:tabular-nums; letter-spacing:-1.3px; line-height:1.12; }
    .unit { font-size:12px; color:var(--rm-muted); font-weight:500; letter-spacing:0; }
    .detail { color:var(--rm-muted); font-size:11px; line-height:1.3; min-height:15px; overflow-wrap:anywhere; }
    .detail.ok { color:var(--success-color,#268c72); }
    .detail.bad { color:var(--warning-color,#bb8a21); }
    .chart-label { font-size:10px; color:var(--rm-muted); margin:7px 0 0; line-height:1.15; }
    .chart { position:relative; width:100%; height:53px; margin:7px 0 5px; }
    canvas { display:block; width:100%; height:100%; }
    .no-history { position:absolute; inset:0; display:grid; place-items:center; color:var(--rm-muted); font-size:11px; text-align:center; }
    .avg { border-top:1px solid var(--rm-line); padding-top:7px; display:grid; grid-template-columns:1fr 1fr; gap:6px; }
    .avg > div { min-width:0; }
    .avg-label { font-size:10px; color:var(--rm-muted); line-height:1.2; white-space:nowrap; }
    .avg-value { font-variant-numeric:tabular-nums; font-size:13px; font-weight:600; margin-top:2px; }
    .section { margin:20px 2px 10px; display:flex; align-items:baseline; justify-content:space-between; gap:8px; }
    .section h2 { font-size:15px; font-weight:650; margin:0; letter-spacing:-.2px; }
    .count { color:var(--rm-muted); font-size:11px; white-space:nowrap; }
    .tanks { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:9px; }
    .tank {
      min-width:0; padding:11px 5px 10px; text-align:center; border-radius:13px;
      color:var(--rm-text); background:color-mix(in srgb, var(--rm-muted) 3%, var(--rm-surface));
      border:1px solid var(--rm-line); appearance:none; font:inherit; cursor:pointer;
      display:flex; flex-direction:column; align-items:center; justify-content:flex-start; gap:5px;
      transition:background 120ms ease;
    }
    .tank:hover { background:color-mix(in srgb, var(--rm-muted) 8%, var(--rm-surface)); }
    .ring { width:min(100%, 83px); aspect-ratio:1; border-radius:50%; position:relative; display:grid; place-items:center;
      padding:6px; background:conic-gradient(var(--level-color) 0%, var(--level-color) var(--fill), var(--rm-track) var(--fill), var(--rm-track) 100%);
      font-variant-numeric:tabular-nums;
    }
    .ring-hole { background:var(--rm-surface); border-radius:50%; width:100%; height:100%; display:flex; align-items:center; justify-content:center; flex-direction:column; gap:0; }
    .ring-number { font-weight:700; font-size:18px; letter-spacing:-.7px; line-height:1.1; }
    .ring-unit { color:var(--rm-muted); font-size:10px; line-height:1.15; margin-top:2px; }
    .tank-name { font-size:12px; font-weight:650; line-height:1.2; max-width:100%; overflow-wrap:anywhere; margin-top:2px; }
    .amount { font-size:11px; font-weight:550; color:var(--rm-text); font-variant-numeric:tabular-nums; line-height:1.25; max-width:100%; overflow-wrap:anywhere; }
    .amount span { color:var(--rm-muted); font-weight:400; }
    .days { font-size:11px; font-weight:400; color:var(--rm-muted); line-height:1.2; }
    .unknown .ring { background:var(--rm-track); }
    .unknown .ring-number { color:var(--rm-muted); }
    .empty { color:var(--rm-muted); text-align:center; font-size:13px; padding:20px 6px; }
    .tank-tap { color:inherit; }
    @container (max-width:278px) {
      .metrics { grid-template-columns:1fr; }
      .tanks { grid-template-columns:repeat(2,minmax(0,1fr)); }
    }
    @container (min-width:500px) {
      .tanks { grid-template-columns:repeat(4,minmax(0,1fr)); }
      .tank { padding:13px 10px; }
      .ring { width:min(100%,100px); }
      .ring-number { font-size:23px; }
      .tank-name { font-size:14px; }
      .amount, .days { font-size:12px; }
      .metric { padding:15px; }
      .chart { height:70px; }
    }
    @media (prefers-reduced-motion: reduce) { .tank { transition:none; } }
  `;

  const own = (o,k) => Object.prototype.hasOwnProperty.call(o || {},k);
  const number = value => {
    if (typeof value !== "number" && (typeof value !== "string" || !value.trim())) return null;
    const n = Number(value);
    return Number.isFinite(n) ? n : null;
  };
  const usable = s => !!s && !["unknown","unavailable"].includes(s.state);
  const val = s => usable(s) ? number(s.state) : null;
  const fmt = (n, decimals=1) => n === null ? "–" : new Intl.NumberFormat("de-DE", {
    minimumFractionDigits:decimals, maximumFractionDigits:decimals
  }).format(n);
  const amountfmt = n => n === null ? "–" : fmt(n, Number.isInteger(n) ? 0 : 1);
  function node(tag, cls, content) {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (content !== undefined && content !== null) n.textContent = content;
    return n;
  }
  const attr = s => (s && s.attributes) || {};
  const nameOf = s => String(attr(s).name || attr(s).friendly_name || s.entity_id)
    .replace(/^ReefManager\s+/i, "");
  const idIs = (s,suffix) => !!s && s.entity_id.toLowerCase().endsWith(suffix);

  function discover(hass, deviceId) {
    const all = Object.values(hass.states || {}).filter(s =>
      hass.entities?.[s.entity_id]?.platform === "reefmanager");
    const parents = new Map();
    for (const state of all) {
      const group = attr(state).reefmanager_devices;
      if (group?.root && group.root === hass.entities[state.entity_id].device_id) {
        for (const id of Object.values(group)) parents.set(id, group.root);
      }
    }
    const root = id => parents.get(id) || hass.devices?.[id]?.parent_device_id || hass.devices?.[id]?.via_device_id || id;
    const controller = s => root(hass.entities[s.entity_id].device_id);
    const roots = new Set(all.map(controller).filter(Boolean));
    if (!deviceId && roots.size > 1) return {ambiguous:true, containers:[]};
    const states = all.filter(s => !deviceId || controller(s) === root(deviceId));
    const isContainer = s => {
      const a = attr(s);
      return a.container === true || (a.unit_of_measurement === "%" && own(a,"port") && own(a,"current_ml") && own(a,"max_ml"));
    };
    const isPh = s => own(attr(s),"stable") && own(attr(s),"rawADC") ||
      attr(s).icon === "mdi:ph" && attr(s).state_class === "measurement";
    const isTemp = s => own(attr(s),"controls") && own(attr(s),"currentTemp") ||
      attr(s).device_class === "temperature" && attr(s).state_class === "measurement";
    const recognized = states.filter(s => s.entity_id.startsWith("sensor."));
    const containers = recognized.filter(s => isContainer(s)).sort((a,b) =>
      (number(attr(a).port) ?? 999) - (number(attr(b).port) ?? 999) || a.entity_id.localeCompare(b.entity_id));
    const find = (matcher,fallback) => recognized.find(s => matcher(s) && usable(s)) ||
      recognized.find(matcher) || recognized.find(fallback) || null;
    const ph = find(isPh,s=>idIs(s,"_ph"));
    const temp = find(isTemp,s=>idIs(s,"_temperatur"));
    const isHistory = s => Array.isArray(attr(s).samples) && attr(s).sample_format === "[unix_utc_seconds, value]";
    const phHistory = find(s=>isHistory(s) && (attr(s).icon==="mdi:ph" || idIs(s,"_ph_verlauf")),s=>idIs(s,"_ph_verlauf"));
    const tempHistory = find(s=>isHistory(s) && (attr(s).device_class==="temperature" || idIs(s,"_temperatur_verlauf")),s=>idIs(s,"_temperatur_verlauf"));
    const conn = states.find(s=>s.entity_id.startsWith("binary_sensor.") &&
      (own(attr(s),"api_errors") || idIs(s,"_verfuegbar"))) || null;
    return {ph,temp,phHistory,tempHistory,conn,containers};
  }

  function samplesOf(s,kind,now) {
    if (!usable(s) || !Array.isArray(attr(s).samples)) return [];
    const byTime = new Map(), conflicts = new Set();
    for (const row of attr(s).samples) {
      if (!Array.isArray(row) || row.length < 2) continue;
      const t=number(row[0]),v=number(row[1]);
      if (t===null || v===null || t<946684800 || t>now+120) continue;
      if (kind==="ph" ? v<=0 || v>14 : v<-5 || v>60) continue;
      if (byTime.has(t) && byTime.get(t)!==v) conflicts.add(t);
      byTime.set(t,v);
    }
    return [...byTime].filter(([t])=>!conflicts.has(t)).sort((a,b)=>a[0]-b[0]);
  }
  function average(samples,seconds,now) {
    const values=samples.filter(([t])=>t>=now-seconds && t<=now).map(([,v])=>v);
    return values.length ? values.reduce((a,b)=>a+b,0)/values.length : null;
  }

  class ReefManagerOverviewCard extends HTMLElement {
    constructor() {
      super();
      this.attachShadow({mode:"open"});
      const style=node("style"); style.textContent=CSS;
      this._card=node("ha-card");
      this._content=node("div","card"); this._card.append(this._content);
      this.shadowRoot.append(style,this._card);
      this._charts=[];
      this._previous=[];
      this._pending=false;
      this._resize=new ResizeObserver(()=>this._drawAll());
      this._force=true;
    }
    setConfig(config) {
      if (!config || typeof config!=="object") throw new Error("ReefManager: ungültige Konfiguration");
      const history=number(config.history_hours) ?? 24;
      const warn=number(config.warn_below) ?? 40;
      const critical=number(config.critical_below) ?? 15;
      if (history<1 || history>168 || critical<0 || warn>100 || critical>=warn)
        throw new Error("ReefManager: history_hours muss 1–168 sein; 0 ≤ critical_below < warn_below ≤ 100.");
      this._config={ title:config.title ?? "ReefManager", history_hours:history, warn_below:warn, critical_below:critical,
        show_averages:config.show_averages!==false, show_days:config.show_days!==false, device_id:config.device_id || null };
      this._force=true; this._queue();
    }
    set hass(hass) { this._hass=hass; this._queue(); }
    connectedCallback() { this._resize.observe(this._content); this._force=true; this._queue(); }
    disconnectedCallback() { this._resize.disconnect(); if (this._frame) cancelAnimationFrame(this._frame); this._pending=false; }
    getCardSize() { return Math.ceil((this._content.getBoundingClientRect().height||650)/50); }
    getGridOptions() { return {columns:12,rows:"auto",min_columns:6}; }
    static getStubConfig() { return {type:"custom:"+TAG}; }
    _queue() {
      if (this._pending || !this._config || !this._hass || !this.isConnected) return;
      this._pending=true;
      this._frame=requestAnimationFrame(()=>{
        this._pending=false;
        if (this.isConnected) this._render();
      });
    }
    _openDevice(state, info=false) {
      if (!state) return;
      const id = info ? attr(state).reefmanager_devices?.info : this._hass.entities?.[state.entity_id]?.device_id;
      if (!id || !this._hass.user?.is_admin || !/^[a-zA-Z0-9_-]+$/.test(id)) {
        this._moreInfo(state);
        return;
      }
      window.history.pushState(null, "", "/config/devices/device/" + id);
      window.dispatchEvent(new CustomEvent("location-changed", {detail:{replace:false}}));
    }
    _moreInfo(state) {
      if (!state) return;
      this.dispatchEvent(new CustomEvent("hass-more-info",{detail:{entityId:state.entity_id},bubbles:true,composed:true}));
    }
    _render() {
      const data=discover(this._hass, this._config.device_id);
      if (data.ambiguous) {
        this._content.replaceChildren(node("div","header","Mehrere ReefManager gefunden. Bitte device_id in der Karte angeben."));
        this._previous=[]; this._force=true; this._charts=[];
        return;
      }
      const refs=[data.ph,data.temp,data.phHistory,data.tempHistory,data.conn,...data.containers];
      if (!this._force && refs.length===this._previous.length && refs.every((s,i)=>s===this._previous[i])) return;
      this._force=false; this._previous=refs;
      const focusId=this.shadowRoot.activeElement?.dataset?.entityId;
      this._charts=[];
      const now=Date.now()/1000, fragment=document.createDocumentFragment();
      const header=node("div","header");
      header.append(node("h2","heading",this._config.title));
      if (data.conn) {
        const on=data.conn.state==="on", off=data.conn.state==="off";
        const status=node("button","connection "+(on?"on":off?"off":""));
        status.type="button";
        status.title="Geräteinfos öffnen";
        status.setAttribute("aria-label","Geräteinfos öffnen");
        status.addEventListener("click",()=>this._openDevice(data.conn,true));
        status.append(node("span","dot"),node("span","",on?"Verbunden":off?"Getrennt":"Unbekannt"));
        header.append(status);
      }
      fragment.append(header);
      const metrics=node("section","metrics"); metrics.setAttribute("aria-label","Wasserwerte");
      metrics.append(this._metric("ph",data.ph,data.phHistory,now),this._metric("temperature",data.temp,data.tempHistory,now));
      fragment.append(metrics);
      const section=node("div","section");
      section.append(node("h2","","Dosierkanister"),node("span","count",data.containers.length+" erkannt"));
      fragment.append(section);
      if (data.containers.length) {
        const tanks=node("section","tanks"); tanks.setAttribute("aria-label","Füllstände der Dosierkanister");
        for (const s of data.containers) tanks.append(this._tank(s));
        fragment.append(tanks);
      } else {
        fragment.append(node("div","empty","Keine Kanister verfügbar"));
      }
      this._content.replaceChildren(fragment);
      if (focusId) {
        [...this._content.querySelectorAll("button[data-entity-id]")].find(b=>b.dataset.entityId===focusId)?.focus({preventScroll:true});
      }
      this._drawAll();
    }
    _metric(kind,state,history,now) {
      const ph=kind==="ph", title=ph?"pH":"Wassertemperatur", unit=ph?"":"°C";
      const color=ph?"#459cc8":"#d78a42";
      const metric=node("button","metric");
      metric.type="button"; metric.disabled=!state;
      if (state) metric.dataset.entityId=state.entity_id;
      metric.style.setProperty("--accent",color);
      metric.addEventListener("click",()=>this._openDevice(state));
      const v=val(state), a=attr(state), suffix=v===null?"nicht verfügbar":fmt(v,ph?3:2)+(unit?" "+unit:"");
      metric.setAttribute("aria-label",title+" "+suffix+" – Details öffnen");
      metric.append(node("div","metric-label",title));
      const value=node("div","value-line"); value.append(node("span","metric-value",fmt(v,ph?3:2)));
      if (v!==null && unit) value.append(node("span","unit",unit));
      metric.append(value);
      let detail=v===null?"Nicht verfügbar":"";
      let detailClass="";
      if (v!==null && ph && typeof a.stable==="boolean") {detail=a.stable?"Stabil":"Instabil";detailClass=a.stable?"ok":"bad";}
      if (v!==null && !ph && number(a.targetTemp)!==null) detail="Soll "+fmt(number(a.targetTemp),1)+" °C";
      const detailEl=node("div","detail "+detailClass,detail || " ");
      metric.append(detailEl);
      const chart=node("div","chart");
      const series=samplesOf(history,kind,now);
      const seconds=this._config.history_hours*3600;
      const visible=series.filter(([t])=>t>=now-seconds && t<=now);
      const newest=series.at(-1)?.[0];
      const stale=attr(history).fresh===false || (newest!==undefined && now-newest>1800);
      if (visible.length<2) chart.append(node("div","no-history","Kein Verlauf verfügbar"));
      else {
        const canvas=node("canvas");
        canvas.setAttribute("aria-hidden","true");
        chart.append(canvas);
        canvas.title=fmt(Math.min(...visible.map(p=>p[1])),2)+" – "+fmt(Math.max(...visible.map(p=>p[1])),2)+(unit?" "+unit:"");
        this._charts.push({canvas,points:visible,color,start:now-seconds,end:now});
      }
      metric.append(node("div","chart-label", "Verlauf "+(this._config.history_hours===168?"7 Tage":fmt(this._config.history_hours,0)+" h")),chart);
      if (stale) metric.append(node("div","detail bad","Verlauf veraltet"));
      if (this._config.show_averages) {
        const avg=node("div","avg");
        for (const [label,sec] of [["Ø 24 h",86400],["Ø 7 d",604800]]) {
          const group=node("div");
          const mean=average(series,sec,now);
          group.append(node("div","avg-label",label),node("div","avg-value",mean===null?"–":fmt(mean,2)+(ph?"":" °C")));
          avg.append(group);
        }
        metric.append(avg);
      }
      return metric;
    }
    _tank(state) {
      const a=attr(state);
      const current=number(a.current_ml),capacity=number(a.max_ml),candidate=val(state);
      const valid=usable(state)&&candidate!==null&&candidate>=0&&candidate<=100&&current!==null&&capacity!==null&&capacity>0&&current>=0&&current<=capacity;
      const percent=valid?candidate:null;
      const tile=node("button","tank"+(valid?"":" unknown"));
      tile.type="button";
      tile.dataset.entityId=state.entity_id;
      tile.addEventListener("click",()=>this._openDevice(state));
      const name=nameOf(state);
      tile.setAttribute("aria-label",name+(valid?", "+fmt(percent,1)+" Prozent, "+amountfmt(current)+" von "+amountfmt(capacity)+" Milliliter":", nicht verfügbar")+" – Details öffnen");
      const ring=node("div","ring");
      const color=percent===null?"var(--rm-muted)":percent<this._config.critical_below?"var(--error-color,#db6565)":percent<this._config.warn_below?"var(--warning-color,#d7a93e)":"var(--rm-primary)";
      ring.style.setProperty("--level-color",color); ring.style.setProperty("--fill",percent===null?"0%":percent+"%");
      const hole=node("div","ring-hole");
      hole.append(node("div","ring-number",percent===null?"–":fmt(percent,1)),node("div","ring-unit","%"));
      ring.append(hole); tile.append(ring,node("div","tank-name",name));
      const quantity=node("div","amount");
      if (valid) {
        quantity.append(document.createTextNode(amountfmt(current)),node("span",""," / "+amountfmt(capacity)+" ml"));
      } else quantity.textContent="Nicht verfügbar";
      tile.append(quantity);
      const days=number(a.days_left);
      if (this._config.show_days && valid && days!==null && days>=0) tile.append(node("div","days",fmt(days,1)+" Tage"));
      return tile;
    }
    _drawAll() { for (const chart of this._charts || []) this._draw(chart); }
    _draw({canvas,points,color,start,end}) {
      const rect=canvas.getBoundingClientRect();
      if (rect.width<1 || rect.height<1) return;
      const dpr=Math.min(window.devicePixelRatio || 1,3);
      canvas.width=Math.round(rect.width*dpr); canvas.height=Math.round(rect.height*dpr);
      const ctx=canvas.getContext("2d"); if (!ctx) return;
      ctx.scale(dpr,dpr);
      const w=rect.width,h=rect.height,pad=3;
      let min=Math.min(...points.map(p=>p[1])),max=Math.max(...points.map(p=>p[1]));
      const scale=Math.max(max-min,0.02);
      min-=scale*.18; max+=scale*.18;
      const x=t=>pad+(w-2*pad)*(t-start)/(end-start);
      const y=v=>pad+(h-2*pad)*(max-v)/(max-min||1);
      const grad=ctx.createLinearGradient(0,0,0,h); grad.addColorStop(0,color+"25");grad.addColorStop(1,color+"00");
      // Separate visible runs: missing historical readings must not be joined.
      const segments=[];
      for (const point of points) {
        const last=segments.at(-1);
        if (!last || point[0]-last.at(-1)[0]>1800) segments.push([point]);
        else last.push(point);
      }
      ctx.lineWidth=2;ctx.strokeStyle=color;ctx.lineJoin="round";ctx.lineCap="round";
      for (const seg of segments) {
        if(seg.length===1){ctx.fillStyle=color;ctx.beginPath();ctx.arc(x(seg[0][0]),y(seg[0][1]),1.8,0,Math.PI*2);ctx.fill();continue;}
        ctx.beginPath();
        seg.forEach(([t,v],i)=>i?ctx.lineTo(x(t),y(v)):ctx.moveTo(x(t),y(v)));
        ctx.stroke();
        ctx.lineTo(x(seg.at(-1)[0]),h-pad);ctx.lineTo(x(seg[0][0]),h-pad);ctx.closePath();
        ctx.fillStyle=grad;ctx.fill();
      }
    }
  }
  customElements.define(TAG,ReefManagerOverviewCard);
  window.customCards=window.customCards||[];
  if(!window.customCards.some(card=>card.type===TAG)) window.customCards.push({
    type:TAG,name:"ReefManager Übersicht",description:"Dynamische Wasserwerte, Verläufe und Kanister der lokalen ReefManager-Integration."
  });
})();
