"""ECOTRACK - Smart Community Sustainability Platform
Flask + SQLite + Chart.js. SINGLE-FILE VERSION. Save as app.py, then:  pip install flask  &&  python app.py
   ->  http://127.0.0.1:5000
"""
import calendar
import os
import random
import sqlite3
import uuid
from datetime import date, datetime, timedelta

from jinja2 import DictLoader
from flask import (Flask, abort, flash, g, jsonify, redirect, render_template,
                   request, session, url_for)

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
DB_PATH = os.environ.get("ECOTRACK_DB", os.path.join(BASE_DIR, "ecotrack.db"))
UPLOAD_DIR = os.path.join(BASE_DIR, "static", "uploads")
ALLOWED_EXT = {"png", "jpg", "jpeg", "gif", "webp"}

# ==========================================================================
# EMBEDDED FRONT-END (templates, CSS, JS). Everything lives in this one file.
# ==========================================================================
TEMPLATES = {
    'base.html': r'''<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{% block title %}EcoTrack{% endblock %} · EcoTrack</title>
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap" rel="stylesheet">
  <link rel="stylesheet" href="{{ url_for('static', filename='css/style.css') }}">
</head>
<body>
{% set nav = [
  ('dashboard', 'Dashboard', '📊'),
  ('waste', 'Waste Management', '🗑️'),
  ('resources', 'Resource Tracker', '⚡'),
  ('challenges', 'Challenges', '🏆'),
  ('leaderboard_page', 'Leaderboard', '🥇'),
  ('profile', 'Profile & Settings', '👤')] %}
<div class="layout">
  <aside class="sidebar" id="sidebar">
    <div class="brand">
      <div class="brand-logo">🌍</div>
      <div><b>EcoTrack</b><small>Smart Community Platform</small></div>
    </div>
    <div class="nav-label">Menu</div>
    <nav class="nav">
      {% for ep, label, icon in nav %}
      <a href="{{ url_for(ep) }}" class="{{ 'active' if endpoint == ep else '' }}"><span class="ic">{{ icon }}</span>{{ label }}</a>
      {% endfor %}
    </nav>
    <div class="side-foot">
      <form method="post" action="{{ url_for('switch_user') }}">
        <label for="uid">Demo: switch user / role</label>
        <select name="uid" id="uid" onchange="this.form.submit()">
          {% for u in all_users %}
          <option value="{{ u.id }}" {{ 'selected' if u.id == cu.id }}>{{ u.name }} — {{ 'Collection Staff' if u.role == 'staff' else 'Resident' }}</option>
          {% endfor %}
        </select>
      </form>
    </div>
  </aside>

  <div class="main">
    <header class="topbar">
      <button class="menu-btn" id="menuBtn" aria-label="Menu">☰</button>
      <div>
        <h1>{% block heading %}{% endblock %}</h1>
        <div class="date">{{ today_label }}</div>
      </div>
      <div class="top-right">
        <span class="pts-chip">⭐ {{ cu_pts }} pts</span>
        <a class="user-chip" href="{{ url_for('profile') }}">
          <span class="avatar" style="background:{{ cu.color }}">{{ cu.name|initials }}</span>
          <div><b>{{ cu.name }}</b><small>{{ 'Collection Staff' if staff else 'Resident' }}</small></div>
        </a>
      </div>
    </header>

    <div class="toasts">
      {% with msgs = get_flashed_messages(with_categories=true) %}
        {% for cat, m in msgs %}
        <div class="toast {{ cat }}"><span>{{ '✅' if cat == 'success' else '⚠️' }}</span><span>{{ m }}</span><button aria-label="Close">×</button></div>
        {% endfor %}
      {% endwith %}
    </div>

    <main class="content">
      {% block content %}{% endblock %}
    </main>
  </div>
</div>

<script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.1/dist/chart.umd.min.js"></script>
<script src="{{ url_for('static', filename='js/app.js') }}"></script>
{% block scripts %}{% endblock %}
</body>
</html>
''',
    'error.html': r'''{% extends "base.html" %}
{% block title %}{{ code }}{% endblock %}
{% block heading %}Oops{% endblock %}
{% block content %}
<div class="card error-page">
  <h1>{{ code }}</h1>
  <p class="muted" style="margin:8px 0 18px">{{ msg }}</p>
  <a class="btn" href="{{ url_for('dashboard') }}">Back to Dashboard</a>
</div>
{% endblock %}
''',
    'dashboard.html': r'''{% extends "base.html" %}
{% block title %}Dashboard{% endblock %}
{% block heading %}Sustainability Dashboard{% endblock %}
{% block content %}

<section class="hero">
  <div style="position:relative;z-index:1">
    <h2>Welcome back, {{ cu.name.split()[0] }} 👋</h2>
    <p>Green Valley Society is on a mission to cut waste, save water and electricity, and build greener habits together.
       {% if me %}You are ranked <b>#{{ me.rank }}</b> of {{ members }} in the community.{% endif %}</p>
  </div>
  <div class="lvl">
    <small>Your level</small><b>{{ cu_level.name }} · {{ cu_pts }} pts</b>
    <div class="bar mt" style="margin-top:10px"><i style="width:{{ cu_level.pct }}%"></i></div>
    <small>{% if cu_level.next %}{{ cu_level.to_next }} pts to {{ cu_level.next }}{% else %}Top level reached!{% endif %}</small>
  </div>
</section>

<section class="journey mt">
  <a class="step" href="{{ url_for('waste') }}"><span class="n">🗑️</span><div><b>1. Report</b><small>{{ counts.Pending }} open reports</small></div></a>
  <a class="step" href="{{ url_for('resources') }}"><span class="n">💧</span><div><b>2. Track</b><small>Water &amp; electricity</small></div></a>
  <a class="step" href="{{ url_for('challenges') }}"><span class="n">🏆</span><div><b>3. Participate</b><small>{{ stats.participants }} members joined</small></div></a>
  <a class="step" href="{{ url_for('leaderboard_page') }}"><span class="n">📈</span><div><b>4. Progress</b><small>{{ stats.total_points }} community pts</small></div></a>
</section>

<section class="grid g4 mt">
  <div class="card kpi">
    <div class="lab"><span>🗑️</span>Waste reports</div>
    <div class="val"><span data-count="{{ total_reports }}">{{ total_reports }}</span></div>
    <div class="foot"><b>{{ counts.Pending }}</b> pending · <b>{{ counts.Assigned }}</b> assigned · <b>{{ counts.Completed }}</b> done</div>
    <div class="bar"><i style="width:{{ resolved_pct }}%"></i></div>
    <div class="foot">{{ resolved_pct }}% resolved</div>
  </div>
  {% for rt, label, icon in [('water','Water this month','💧'),('electricity','Electricity this month','⚡')] %}
  {% set p = pace[rt] %}
  <div class="card kpi">
    <div class="lab"><span>{{ icon }}</span>{{ label }}</div>
    {% if p %}
    <div class="val"><span data-count="{{ p.actual }}">{{ p.actual }}</span> <small>{{ 'L' if rt == 'water' else 'kWh' }}</small></div>
    <div class="foot">Target pace: {{ '{:,}'.format(p.expected) }} {{ 'L' if rt == 'water' else 'kWh' }}</div>
    <div><span class="badge b-{{ p.tone }}">{% if p.saving_pct >= 0 %}▼ {{ p.saving_pct }}% below target pace{% else %}▲ {{ -p.saving_pct }}% above target pace{% endif %}</span></div>
    {% else %}
    <div class="val">—</div><div class="foot">No targets set yet</div>
    {% endif %}
  </div>
  {% endfor %}
  <div class="card kpi">
    <div class="lab"><span>🏆</span>Challenge activity</div>
    <div class="val"><span data-count="{{ stats.activities }}">{{ stats.activities }}</span> <small>activities</small></div>
    <div class="foot"><b>{{ stats.participants }}</b> participants · <b>{{ stats.completed }}</b> challenges completed</div>
  </div>
</section>

<section class="grid g2 mt">
  {% for rt, title, color in [('water','Water use per household (L/day)','#0ea5e9'),('electricity','Electricity per household (kWh/day)','#f59e0b')] %}
  <div class="card">
    <h2>{{ title }}</h2><div class="sub">Community average, last 14 days vs average daily target</div>
    <div class="chart-box sm"><canvas id="trend-{{ rt }}"></canvas></div>
  </div>
  {% endfor %}
</section>

<section class="grid g3 mt">
  <div class="card">
    <h2>Waste by category</h2><div class="sub">All community reports</div>
    <div class="chart-box sm"><canvas id="catChart"></canvas></div>
  </div>
  <div class="card">
    <h2>Collection status</h2><div class="sub">Pending → Assigned → Completed</div>
    <div class="chart-box sm"><canvas id="statusChart"></canvas></div>
  </div>
  <div class="card">
    <div class="card-head"><h2>Top eco-champions</h2><a class="small up" href="{{ url_for('leaderboard_page') }}">View all →</a></div>
    {% for b in top5 %}
    <div class="legend-row" style="align-items:center;margin-bottom:10px">
      <span class="person"><span class="rank r{{ b.rank }}">{{ b.rank }}</span><span class="avatar sm" style="background:{{ b.color }}">{{ b.name|initials }}</span>{{ b.name }}</span>
      <b>{{ b.pts }} pts</b>
    </div>
    {% endfor %}
    <div class="mt small muted">Community goal: {{ stats.total_points }} / {{ goal }} pts</div>
    <div class="bar" style="margin-top:6px"><i style="width:{{ [100, (stats.total_points / goal * 100)|round|int]|min }}%"></i></div>
  </div>
</section>

<section class="grid g-side mt">
  <div class="card">
    <div class="card-head"><h2>Recent waste reports</h2><a class="btn btn-sm btn-ghost" href="{{ url_for('waste') }}">Open Waste Management</a></div>
    <div class="table-wrap"><table>
      <thead><tr><th>#</th><th>Category</th><th>Location</th><th>Reported by</th><th>Status</th></tr></thead>
      <tbody>
      {% for r in recent %}
      <tr><td>{{ r.id }}</td><td>{{ r.category }}</td><td>{{ r.location }}</td><td>{{ r.uname }}</td>
          <td><span class="badge b-{{ r.status|lower }}">{{ r.status }}</span></td></tr>
      {% endfor %}
      </tbody></table></div>
  </div>
  <div class="card">
    <h2>Latest points</h2><div class="sub">Live community activity</div>
    <ul class="feed">
      {% for f in feed %}
      <li><span class="avatar sm" style="background:{{ f.ucolor }}">{{ f.uname|initials }}</span>
          <div><b>{{ f.uname.split()[0] }}</b><br><span class="muted small">{{ f.reason }}</span></div>
          <span class="plus">+{{ f.points }}</span></li>
      {% endfor %}
    </ul>
  </div>
</section>
{% endblock %}

{% block scripts %}
<script>
const trend = {{ trend|tojson }};
const cats = {{ cats|tojson }};
const counts = {{ counts|tojson }};
const colors = {water:'#0ea5e9', electricity:'#f59e0b'};
['water','electricity'].forEach(function(rt){
  const t = trend[rt];
  const ds = [{label:'Avg usage ('+t.unit+')', data:t.values, borderColor:colors[rt], backgroundColor:colors[rt]+'22', fill:true, tension:.35, pointRadius:3, borderWidth:2.5}];
  if (t.target) ds.push({label:'Avg daily target', data:t.labels.map(()=>t.target), borderColor:'#16a34a', borderDash:[6,5], pointRadius:0, borderWidth:2, fill:false});
  new Chart(document.getElementById('trend-'+rt), {type:'line', data:{labels:t.labels, datasets:ds},
    options:{maintainAspectRatio:false, interaction:{mode:'index', intersect:false}, plugins:{legend:{position:'bottom'}},
             scales:{y:{beginAtZero:false, grid:{color:'#eef2ef'}}, x:{grid:{display:false}, ticks:{maxTicksLimit:7}}}}});
});
new Chart(document.getElementById('catChart'), {type:'doughnut',
  data:{labels:cats.map(c=>c.category), datasets:[{data:cats.map(c=>c.n), backgroundColor:['#16a34a','#0ea5e9','#f59e0b','#8b5cf6','#ef4444','#14b8a6','#ec4899'], borderWidth:2, borderColor:'#fff'}]},
  options:{maintainAspectRatio:false, cutout:'62%', plugins:{legend:{position:'right', labels:{font:{size:11}}}}}});
new Chart(document.getElementById('statusChart'), {type:'bar',
  data:{labels:['Pending','Assigned','Completed'], datasets:[{data:[counts.Pending, counts.Assigned, counts.Completed], backgroundColor:['#fbbf24','#60a5fa','#22c55e'], borderRadius:10, maxBarThickness:56}]},
  options:{maintainAspectRatio:false, plugins:{legend:{display:false}}, scales:{y:{beginAtZero:true, ticks:{precision:0}, grid:{color:'#eef2ef'}}, x:{grid:{display:false}}}}});
</script>
{% endblock %}
''',
    'waste.html': r'''{% extends "base.html" %}
{% block title %}Waste Management{% endblock %}
{% block heading %}Waste Reporting &amp; Collection{% endblock %}
{% block content %}

<section class="grid g3">
  <div class="card kpi"><div class="lab"><span>🟡</span>Pending</div><div class="val">{{ counts.Pending }}</div><div class="foot">Waiting for assignment</div></div>
  <div class="card kpi"><div class="lab"><span>🔵</span>Assigned</div><div class="val">{{ counts.Assigned }}</div><div class="foot">Collection team on the way</div></div>
  <div class="card kpi"><div class="lab"><span>🟢</span>Completed</div><div class="val">{{ counts.Completed }}</div><div class="foot">Cleaned and closed</div></div>
</section>

<section class="grid g-form mt">
  <div class="card">
    <h2>Report garbage accumulation</h2>
    <div class="sub">Earn +{{ rules.report_waste }} points for every report, +{{ rules.waste_resolved }} more when it is resolved.</div>
    <form method="post" action="{{ url_for('waste_report') }}" enctype="multipart/form-data">
      <div class="field">
        <label for="category">Waste category *</label>
        <select name="category" id="category" required>
          <option value="">Select category…</option>
          {% for c in categories %}<option>{{ c }}</option>{% endfor %}
        </select>
      </div>
      <div class="field">
        <label for="location">Location *</label>
        <input type="text" name="location" id="location" placeholder="e.g. Near Gate 2, Lake Road" required minlength="3" maxlength="120">
      </div>
      <div class="field">
        <label for="description">Description</label>
        <textarea name="description" id="description" placeholder="What did you notice? How long has it been there?" maxlength="500"></textarea>
      </div>
      <div class="field">
        <label>Photo (optional)</label>
        <label class="upload" for="image">📷 <span id="fileName">Click to upload a photo (optional)</span><input type="file" id="image" name="image" accept="image/png,image/jpeg,image/gif,image/webp"></label>
        <img id="preview" alt="Preview">
        <small>PNG, JPG, GIF or WEBP · max 5 MB</small>
      </div>
      <button class="btn btn-block" type="submit">Submit report</button>
    </form>
  </div>

  <div class="card">
    <div class="card-head">
      <div>
        <h2>Community reports</h2>
        <div class="small muted">{% if staff %}You are signed in as Collection Staff — update statuses below.{% else %}Track what happens to every report.{% endif %}</div>
      </div>
    </div>
    <div class="pills" style="margin-bottom:12px">
      <button class="pill active" data-filter="all">All ({{ reports|length }})</button>
      {% for s in statuses %}<button class="pill" data-filter="{{ s }}">{{ s }} ({{ counts[s] }})</button>{% endfor %}
    </div>
    <div style="display:flex;gap:12px;align-items:center;margin-bottom:12px;flex-wrap:wrap">
      <input type="search" id="reportSearch" placeholder="Search location, category, person…" style="max-width:300px">
      <label class="small" style="display:flex;gap:6px;align-items:center"><input type="checkbox" id="mineOnly"> Only my reports</label>
    </div>
    <div class="table-wrap">
      <table>
        <thead><tr><th>#</th><th>Photo</th><th>Report</th><th>Reporter</th><th>Status</th>{% if staff %}<th>Update</th>{% endif %}</tr></thead>
        <tbody id="reportRows">
        {% for r in reports %}
        <tr data-status="{{ r.status }}" data-mine="{{ 1 if r.user_id == cu.id else 0 }}">
          <td>{{ r.id }}</td>
          <td>{% if r.image %}<a href="{{ url_for('static', filename='uploads/' + r.image) }}" target="_blank"><img class="thumb" src="{{ url_for('static', filename='uploads/' + r.image) }}" alt="Report photo"></a>{% else %}<span class="muted">—</span>{% endif %}</td>
          <td><b>{{ r.category }}</b><br><span class="small">📍 {{ r.location }}</span>
              {% if r.description %}<br><span class="small muted">{{ r.description }}</span>{% endif %}
              <br><span class="small muted">{{ r.created_at|fmt_dt }}</span></td>
          <td>{{ r.uname }}<br><span class="small muted">{{ r.uflat }}</span></td>
          <td><span class="badge b-{{ r.status|lower }}">{{ r.status }}</span>
              {% if r.sname %}<br><span class="small muted">by {{ r.sname }}</span>{% endif %}</td>
          {% if staff %}
          <td>
            <form method="post" action="{{ url_for('waste_status', rid=r.id) }}" class="status-form">
              <select name="status" aria-label="Status for report {{ r.id }}">
                {% for s in statuses %}<option {{ 'selected' if s == r.status }}>{{ s }}</option>{% endfor %}
              </select>
              <button class="btn btn-sm" type="submit">Save</button>
            </form>
          </td>
          {% endif %}
        </tr>
        {% endfor %}
        </tbody>
      </table>
      <div class="empty" id="noRows" style="display:none">No reports match your filters.</div>
    </div>
  </div>
</section>
{% endblock %}
''',
    'resources.html': r'''{% extends "base.html" %}
{% block title %}Resource Tracker{% endblock %}
{% block heading %}Water &amp; Electricity Tracker{% endblock %}
{% block content %}

<section class="grid g2">
  <div class="card">
    <h2>Log consumption</h2>
    <div class="sub">Enter your household figure for a day (re-submitting a date updates it). +{{ rules.log_usage }} point per new day.</div>
    <form method="post" action="{{ url_for('resources_add') }}">
      <div class="field">
        <label for="rtype">Resource</label>
        <select name="rtype" id="rtype"><option value="water" {{ 'selected' if tab == 'water' }}>Water (litres)</option><option value="electricity" {{ 'selected' if tab == 'electricity' }}>Electricity (kWh)</option></select>
      </div>
      <div class="row2">
        <div class="field"><label for="day">Date</label><input type="date" id="day" name="day" value="{{ today_iso }}" min="{{ min_iso }}" max="{{ today_iso }}" required></div>
        <div class="field"><label for="value">Amount used</label><input type="number" id="value" name="value" step="0.01" min="0.01" placeholder="e.g. 420" required></div>
      </div>
      <button class="btn btn-block" type="submit">Save consumption</button>
    </form>
  </div>
  <div class="card">
    <h2>Monthly saving targets</h2>
    <div class="sub">Set how much you aim to use per month. Leave a field empty to keep it unchanged. +{{ rules.set_target }} points the first time each month.</div>
    <form method="post" action="{{ url_for('resources_target') }}">
      <div class="row2">
        <div class="field"><label for="water_target">Water target (L / month)</label>
          <input type="number" id="water_target" name="water_target" min="1" step="1" placeholder="{{ data.water.target|int if data.water.target else 'e.g. 11000' }}"></div>
        <div class="field"><label for="electricity_target">Electricity target (kWh / month)</label>
          <input type="number" id="electricity_target" name="electricity_target" min="1" step="1" placeholder="{{ data.electricity.target|int if data.electricity.target else 'e.g. 250' }}"></div>
      </div>
      <button class="btn btn-block" type="submit">Save targets</button>
    </form>
  </div>
</section>

<div class="pills mt">
  <button class="pill {{ 'active' if tab == 'water' }}" data-tab="water">💧 Water</button>
  <button class="pill {{ 'active' if tab == 'electricity' }}" data-tab="electricity">⚡ Electricity</button>
</div>

{% for rt in ['water', 'electricity'] %}
{% set d = data[rt] %}
<div class="tab-panel {{ 'active' if tab == rt }}" id="tab-{{ rt }}">
  <section class="grid g4 mt">
    <div class="card kpi"><div class="lab">Today</div>
      <div class="val">{% if d.today is not none %}{{ '{:,.1f}'.format(d.today) }}{% else %}—{% endif %} <small>{{ d.unit }}</small></div>
      <div class="foot">{% if d.daily_target %}Daily target {{ '{:,.1f}'.format(d.daily_target) }} {{ d.unit }}{% else %}Set a target to compare{% endif %}</div></div>
    <div class="card kpi"><div class="lab">Month to date</div>
      <div class="val">{{ '{:,.0f}'.format(d.mtd) }} <small>{{ d.unit }}</small></div>
      <div class="foot">Avg {{ '{:,.1f}'.format(d.avg_daily) }} {{ d.unit }} / day</div></div>
    <div class="card kpi"><div class="lab">Projected this month</div>
      <div class="val">{{ '{:,.0f}'.format(d.projected) }} <small>{{ d.unit }}</small></div>
      <div class="foot">{% if d.target %}Target {{ '{:,.0f}'.format(d.target) }} {{ d.unit }}{% else %}No target set{% endif %}</div></div>
    <div class="card kpi"><div class="lab">Target status</div>
      <div class="val" style="font-size:20px;padding-top:4px"><span class="badge b-{{ d.tone }}" style="font-size:14px">{{ d.status }}</span></div>
      <div class="foot">{% if d.saving is not none %}{% if d.saving >= 0 %}<span class="up">{{ '{:,.0f}'.format(d.saving) }} {{ d.unit }} under pace</span>{% else %}<span class="down">{{ '{:,.0f}'.format(-d.saving) }} {{ d.unit }} over pace</span>{% endif %}{% else %}—{% endif %}</div></div>
  </section>

  {% if d.target %}
  <div class="card mt">
    <div class="legend-row"><b>Monthly target used</b><span>{{ d.pct_used }}% of {{ '{:,.0f}'.format(d.target) }} {{ d.unit }}</span></div>
    <div class="bar lg {{ 'bad' if d.pct_used > 100 else ('warn' if d.tone == 'warn' else '') }}"><i style="width:{{ [d.pct_used, 100]|min }}%"></i></div>
  </div>
  {% endif %}

  <section class="grid g2 mt">
    <div class="card"><h2>Daily usage vs target</h2><div class="sub">Current month, day by day</div>
      <div class="chart-box"><canvas id="daily-{{ rt }}"></canvas></div></div>
    <div class="card"><h2>Monthly usage vs target</h2><div class="sub">Last 6 months</div>
      <div class="chart-box"><canvas id="monthly-{{ rt }}"></canvas></div></div>
  </section>

  <div class="card mt">
    <h2>Last 7 days</h2><div class="sub">Daily summary against your daily target</div>
    <div class="table-wrap"><table>
      <thead><tr><th>Day</th><th>Usage ({{ d.unit }})</th><th>Daily target</th><th>Indicator</th></tr></thead>
      <tbody>
      {% for r in d.last7 %}
      <tr><td>{{ r.day }}</td><td>{% if r.value is not none %}{{ '{:,.1f}'.format(r.value) }}{% else %}<span class="muted">not logged</span>{% endif %}</td>
        <td>{% if d.daily_target %}{{ '{:,.1f}'.format(d.daily_target) }}{% else %}—{% endif %}</td>
        <td>{% if r.flag %}<span class="dot {{ r.flag }}"></span> {{ {'good':'Within target','warn':'Slightly over','bad':'Over target'}[r.flag] }}{% else %}—{% endif %}</td></tr>
      {% endfor %}
      </tbody></table></div>
  </div>
</div>
{% endfor %}

<div class="card mt">
  <h2>Your recent entries</h2><div class="sub">Latest 10 logged values</div>
  <div class="table-wrap"><table>
    <thead><tr><th>Date</th><th>Resource</th><th>Amount</th></tr></thead>
    <tbody>
    {% for r in recent %}
    <tr><td>{{ r.day }}</td><td>{{ '💧 Water' if r.rtype == 'water' else '⚡ Electricity' }}</td><td>{{ '{:,.1f}'.format(r.value) }} {{ 'L' if r.rtype == 'water' else 'kWh' }}</td></tr>
    {% else %}
    <tr><td colspan="3" class="empty">No entries yet.</td></tr>
    {% endfor %}
    </tbody></table></div>
</div>
{% endblock %}

{% block scripts %}
<script>
const DATA = {{ data|tojson }};
const COL = {water:'#0ea5e9', electricity:'#f59e0b'};
['water','electricity'].forEach(function(rt){
  const d = DATA[rt];
  const dsDaily = [{label:'Actual ('+d.unit+')', data:d.actual, borderColor:COL[rt], backgroundColor:COL[rt]+'22', fill:true, tension:.3, pointRadius:3, borderWidth:2.5, spanGaps:false}];
  if (d.daily_target) dsDaily.push({label:'Daily target', data:d.labels.map(()=>d.daily_target), borderColor:'#16a34a', borderDash:[6,5], pointRadius:0, borderWidth:2, fill:false});
  new Chart(document.getElementById('daily-'+rt), {type:'line', data:{labels:d.labels, datasets:dsDaily},
    options:{maintainAspectRatio:false, interaction:{mode:'index', intersect:false}, plugins:{legend:{position:'bottom'}},
      scales:{y:{beginAtZero:true, grid:{color:'#eef2ef'}, title:{display:true, text:d.unit}}, x:{grid:{display:false}, title:{display:true, text:'Day of month'}}}}});

  const bg = d.mvals.map(function(v){ return (d.target && v !== null && v > d.target) ? '#f87171' : COL[rt]; });
  const dsM = [{type:'bar', label:'Actual ('+d.unit+')', data:d.mvals, backgroundColor:bg, borderRadius:8, maxBarThickness:46}];
  if (d.target) dsM.push({type:'line', label:'Monthly target', data:d.mlabels.map(()=>d.target), borderColor:'#16a34a', borderDash:[6,5], pointRadius:0, borderWidth:2});
  new Chart(document.getElementById('monthly-'+rt), {data:{labels:d.mlabels, datasets:dsM},
    options:{maintainAspectRatio:false, plugins:{legend:{position:'bottom'}},
      scales:{y:{beginAtZero:true, grid:{color:'#eef2ef'}, title:{display:true, text:d.unit}}, x:{grid:{display:false}}}}});
});
</script>
{% endblock %}
''',
    'challenges.html': r'''{% extends "base.html" %}
{% block title %}Challenges{% endblock %}
{% block heading %}Sustainability Challenges{% endblock %}
{% block content %}

<section class="grid g3">
  <div class="card kpi"><div class="lab"><span>🎯</span>Joined</div><div class="val">{{ summary.joined }}</div><div class="foot">Active and finished challenges</div></div>
  <div class="card kpi"><div class="lab"><span>✅</span>Activities completed</div><div class="val">{{ summary.activities }}</div><div class="foot">Each one earns predefined points</div></div>
  <div class="card kpi"><div class="lab"><span>🏅</span>Challenges finished</div><div class="val">{{ summary.completed }}</div><div class="foot">Bonus points on completion</div></div>
</section>

<section class="grid g-side mt">
  <div class="grid g2">
    {% for c in items %}
    <div class="card ch-card">
      <div class="ch-top">
        <div class="ch-ic">{{ c.icon }}</div>
        <div>
          <h3>{{ c.title }}</h3>
          <div class="small muted">{{ c.description }}</div>
        </div>
      </div>
      <div class="ch-meta">
        <span class="chip green">+{{ c.points_per_activity }} pts / activity</span>
        <span class="chip">🎁 +{{ c.bonus_points }} bonus</span>
        <span class="chip">Goal: {{ c.goal_count }}</span>
        <span class="chip">👥 {{ c.participants }} joined</span>
      </div>
      {% if c.joined %}
      <div>
        <div class="legend-row"><span>Progress</span><b>{{ c.progress }} / {{ c.goal_count }}</b></div>
        <div class="bar"><i style="width:{{ c.pct }}%"></i></div>
      </div>
      {% endif %}

      {% if not c.joined %}
        <form method="post" action="{{ url_for('challenge_join', cid=c.id) }}">
          <button class="btn btn-block" type="submit">Join challenge (+{{ rules.join_challenge }} pts)</button>
        </form>
      {% elif c.completed %}
        <span class="badge b-completed" style="align-self:flex-start;font-size:13px">🏆 Completed — great work!</span>
      {% elif c.done_today %}
        <button class="btn btn-block" disabled>✓ Logged today — come back tomorrow</button>
      {% else %}
        <form method="post" action="{{ url_for('challenge_complete', cid=c.id) }}" class="inline">
          <input type="text" name="note" placeholder="{{ c.activity_prompt }}" maxlength="200" aria-label="Activity note">
          <button class="btn" type="submit" style="white-space:nowrap">Complete today</button>
        </form>
      {% endif %}
    </div>
    {% endfor %}
  </div>

  <div style="display:flex;flex-direction:column;gap:18px">
    <div class="card">
      <h2>How points work</h2><div class="sub">Predefined rules, applied automatically</div>
      <ul class="rules">
        <li><span>Report waste</span><b>+{{ rules.report_waste }}</b></li>
        <li><span>Report resolved by staff</span><b>+{{ rules.waste_resolved }}</b></li>
        <li><span>Log daily water / electricity</span><b>+{{ rules.log_usage }}</b></li>
        <li><span>Set a monthly saving target</span><b>+{{ rules.set_target }}</b></li>
        <li><span>Join a challenge</span><b>+{{ rules.join_challenge }}</b></li>
        <li><span>Challenge activity (once per day)</span><b>+6 to +15</b></li>
        <li><span>Finish a challenge</span><b>+35 to +50</b></li>
      </ul>
    </div>
    <div class="card">
      <h2>My recent activities</h2>
      <ul class="feed">
        {% for h in history %}
        <li><span style="font-size:20px">{{ h.icon }}</span>
          <div><b>{{ h.title }}</b><br><span class="muted small">{{ h.day }} · {{ h.note }}</span></div>
          <span class="plus">+{{ h.points }}</span></li>
        {% else %}
        <li class="muted">No activities yet — join a challenge to start!</li>
        {% endfor %}
      </ul>
    </div>
  </div>
</section>
{% endblock %}
''',
    'leaderboard.html': r'''{% extends "base.html" %}
{% block title %}Leaderboard{% endblock %}
{% block heading %}Community Leaderboard{% endblock %}
{% block content %}

<section class="card">
  <div class="card-head"><div><h2>Community progress</h2><div class="sub" style="margin:0">Together we are working towards {{ '{:,}'.format(community.goal) }} points</div></div>
    <b style="font-size:22px;color:var(--g700)">{{ community.pct }}%</b></div>
  <div class="bar lg"><i style="width:{{ community.pct }}%"></i></div>
  <div class="grid g4 mt">
    <div><div class="muted small">Total points</div><b style="font-size:20px">{{ '{:,}'.format(community.total) }}</b></div>
    <div><div class="muted small">Activities completed</div><b style="font-size:20px">{{ community.activities }}</b></div>
    <div><div class="muted small">Challenges finished</div><b style="font-size:20px">{{ community.challenges_done }}</b></div>
    <div><div class="muted small">Waste reports resolved</div><b style="font-size:20px">{{ community.reports_resolved }}</b></div>
  </div>
</section>

{% set top = board[:3] %}
{% if top|length == 3 %}
<section class="podium mt">
  {% for idx in [1, 0, 2] %}
  {% set b = top[idx] %}
  <div class="pod {{ 'first' if idx == 0 }}">
    <div class="medal">{{ ['🥇','🥈','🥉'][idx] }}</div>
    <span class="avatar {{ 'lg' if idx == 0 }}" style="background:{{ b.color }}">{{ b.name|initials }}</span>
    <b>{{ b.name }}</b><span class="muted small">{{ b.level }}</span>
    <div class="pts">{{ b.pts }} pts</div>
  </div>
  {% endfor %}
</section>
{% endif %}

<section class="grid g-side mt">
  <div class="card">
    <h2>Rankings</h2><div class="sub">Points from reports, resource tracking and challenges</div>
    <div class="table-wrap"><table>
      <thead><tr><th>Rank</th><th>Member</th><th>Level</th><th>Reports</th><th>Activities</th><th>Challenges</th><th>Points</th></tr></thead>
      <tbody>
      {% for b in board %}
      <tr class="{{ 'me' if b.id == cu.id }}">
        <td><span class="rank {{ 'r' ~ b.rank if b.rank <= 3 }}">{{ b.rank }}</span></td>
        <td><div class="person"><span class="avatar sm" style="background:{{ b.color }}">{{ b.name|initials }}</span>
          <div>{{ b.name }}{% if b.id == cu.id %} <span class="badge b-good">You</span>{% endif %}<br>
          <span class="badge b-{{ b.role }}" style="font-size:11px">{{ 'Staff' if b.role == 'staff' else 'Resident' }}</span></div></div></td>
        <td>{{ b.level }}</td><td>{{ b.reports }}</td><td>{{ b.acts }}</td><td>{{ b.done }}</td><td><b>{{ b.pts }}</b></td>
      </tr>
      {% endfor %}
      </tbody></table></div>
  </div>
  <div style="display:flex;flex-direction:column;gap:18px">
    <div class="card"><h2>Points by member</h2><div class="chart-box sm"><canvas id="ptsChart"></canvas></div></div>
    <div class="card">
      <h2>Levels</h2><div class="sub">Reach higher levels as you earn points</div>
      <ul class="rules">{% for need, name in levels %}<li><span>{{ name }}</span><b>{{ need }}+ pts</b></li>{% endfor %}</ul>
    </div>
  </div>
</section>
{% endblock %}

{% block scripts %}
<script>
const board = {{ board|tojson }};
new Chart(document.getElementById('ptsChart'), {type:'bar',
  data:{labels:board.map(b=>b.name.split(' ')[0]), datasets:[{data:board.map(b=>b.pts), backgroundColor:board.map(b=>b.color), borderRadius:8, maxBarThickness:30}]},
  options:{indexAxis:'y', maintainAspectRatio:false, plugins:{legend:{display:false}}, scales:{x:{grid:{color:'#eef2ef'}}, y:{grid:{display:false}}}}});
</script>
{% endblock %}
''',
    'profile.html': r'''{% extends "base.html" %}
{% block title %}Profile{% endblock %}
{% block heading %}Profile &amp; Settings{% endblock %}
{% block content %}

<section class="grid g-form">
  <div style="display:flex;flex-direction:column;gap:18px">
    <div class="card" style="text-align:center">
      <span class="avatar lg" style="background:{{ cu.color }};margin:0 auto 12px">{{ cu.name|initials }}</span>
      <h2 style="font-size:19px">{{ cu.name }}</h2>
      <div class="muted small">{{ cu.flat }}</div>
      <div style="margin:10px 0"><span class="badge b-{{ cu.role }}">{{ 'Collection Staff' if staff else 'Resident' }}</span></div>
      <div class="grid g2 mt" style="gap:10px">
        <div><div class="muted small">Points</div><b style="font-size:22px;color:var(--g700)">{{ me.pts }}</b></div>
        <div><div class="muted small">Rank</div><b style="font-size:22px">#{{ me.rank }} <small class="muted">/ {{ members }}</small></b></div>
      </div>
      <div class="mt" style="text-align:left">
        <div class="legend-row"><b>{{ cu_level.name }}</b><span class="muted">{% if cu_level.next %}{{ cu_level.to_next }} pts to {{ cu_level.next }}{% else %}Max level{% endif %}</span></div>
        <div class="bar"><i style="width:{{ cu_level.pct }}%"></i></div>
      </div>
    </div>
    <div class="card">
      <h2>Role-based access</h2>
      <div class="sub">What each role can do in EcoTrack</div>
      <ul class="rules">
        <li><span>Report waste &amp; upload photos</span><b>Everyone</b></li>
        <li><span>Track usage &amp; set targets</span><b>Everyone</b></li>
        <li><span>Join challenges &amp; earn points</span><b>Everyone</b></li>
        <li><span>Update waste status</span><b>Staff only</b></li>
      </ul>
      <div class="small muted" style="margin-top:10px">Use “Switch user / role” in the sidebar to demo both roles.</div>
    </div>
  </div>

  <div style="display:flex;flex-direction:column;gap:18px">
    <div class="card">
      <h2>Account details</h2><div class="sub">Update your basic information</div>
      <form method="post" action="{{ url_for('profile') }}">
        <div class="field"><label for="name">Full name</label><input type="text" id="name" name="name" value="{{ cu.name }}" required minlength="2" maxlength="60"></div>
        <div class="row2">
          <div class="field"><label for="email">Email</label><input type="email" id="email" name="email" value="{{ cu.email or '' }}"></div>
          <div class="field"><label for="flat">Flat / Unit</label><input type="text" id="flat" name="flat" value="{{ cu.flat or '' }}" maxlength="30"></div>
        </div>
        <button class="btn" type="submit">Save changes</button>
      </form>
    </div>
    <div class="card">
      <h2>Points history</h2><div class="sub">Your 10 most recent point awards</div>
      <div class="table-wrap"><table>
        <thead><tr><th>Date</th><th>Reason</th><th>Points</th></tr></thead>
        <tbody>
        {% for h in history %}
        <tr><td class="small">{{ h.created_at|fmt_dt }}</td><td>{{ h.reason }}</td><td><b class="up">+{{ h.points }}</b></td></tr>
        {% else %}
        <tr><td colspan="3" class="empty">No points yet.</td></tr>
        {% endfor %}
        </tbody></table></div>
    </div>
  </div>
</section>
{% endblock %}
''',
}

CSS_TEXT = r''':root{
  --g950:#052e1f;--g900:#0b3b2a;--g800:#14532d;--g700:#15803d;--g600:#16a34a;--g500:#22c55e;--g100:#dcfce7;--g50:#f0fdf4;
  --bg:#f4f7f5;--card:#fff;--text:#0f172a;--muted:#64748b;--line:#e5ebe7;
  --blue:#0ea5e9;--amber:#f59e0b;--red:#ef4444;--radius:16px;
  --shadow:0 1px 2px rgba(15,23,42,.04),0 8px 24px rgba(15,23,42,.05);
}
*{box-sizing:border-box;margin:0;padding:0}
html{scroll-behavior:smooth}
body{font-family:'Inter',system-ui,-apple-system,Segoe UI,Roboto,sans-serif;background:var(--bg);color:var(--text);font-size:14.5px;line-height:1.5;-webkit-font-smoothing:antialiased}
a{color:inherit;text-decoration:none}
h1,h2,h3{letter-spacing:-.01em}
.layout{display:flex;min-height:100vh}

/* Sidebar */
.sidebar{width:260px;flex-shrink:0;background:linear-gradient(180deg,var(--g950),var(--g900) 60%,#0f4a33);color:#d1fae5;padding:22px 16px;position:fixed;inset:0 auto 0 0;display:flex;flex-direction:column;z-index:50;transition:transform .25s ease}
.brand{display:flex;align-items:center;gap:12px;padding:4px 10px 22px}
.brand-logo{width:40px;height:40px;border-radius:12px;background:linear-gradient(135deg,#4ade80,#16a34a);display:grid;place-items:center;font-size:21px;box-shadow:0 6px 16px rgba(34,197,94,.35)}
.brand b{display:block;color:#fff;font-size:18px;letter-spacing:.02em}
.brand small{color:#86efac;font-size:11.5px}
.nav-label{font-size:11px;text-transform:uppercase;letter-spacing:.1em;color:#6ee7b7;opacity:.7;padding:10px 12px 6px}
.nav a{display:flex;align-items:center;gap:12px;padding:10px 12px;border-radius:12px;color:#bbf7d0;font-weight:500;margin-bottom:3px;transition:.15s}
.nav a .ic{width:30px;height:30px;border-radius:9px;background:rgba(255,255,255,.07);display:grid;place-items:center;font-size:15px}
.nav a:hover{background:rgba(255,255,255,.08);color:#fff;transform:translateX(2px)}
.nav a.active{background:linear-gradient(90deg,rgba(74,222,128,.28),rgba(74,222,128,.08));color:#fff;box-shadow:inset 3px 0 0 var(--g500)}
.nav a.active .ic{background:var(--g600)}
.side-foot{margin-top:auto;background:rgba(255,255,255,.06);border-radius:14px;padding:14px}
.side-foot label{font-size:11px;text-transform:uppercase;letter-spacing:.08em;color:#6ee7b7}
.side-foot select{width:100%;margin-top:6px;padding:9px 10px;border-radius:10px;border:1px solid rgba(255,255,255,.15);background:rgba(0,0,0,.25);color:#fff;font:inherit}
.side-foot select option{color:#0f172a}

/* Main */
.main{margin-left:260px;flex:1;min-width:0;display:flex;flex-direction:column}
.topbar{display:flex;align-items:center;gap:14px;padding:16px 32px;background:rgba(244,247,245,.85);backdrop-filter:blur(8px);position:sticky;top:0;z-index:30;border-bottom:1px solid var(--line)}
.menu-btn{display:none;border:0;background:#fff;border-radius:10px;width:40px;height:40px;font-size:18px;box-shadow:var(--shadow);cursor:pointer}
.topbar h1{font-size:20px}
.topbar .date{color:var(--muted);font-size:13px}
.top-right{margin-left:auto;display:flex;align-items:center;gap:12px}
.pts-chip{background:var(--g100);color:var(--g800);font-weight:700;padding:7px 12px;border-radius:999px;font-size:13px}
.user-chip{display:flex;align-items:center;gap:10px;background:#fff;padding:5px 14px 5px 5px;border-radius:999px;box-shadow:var(--shadow)}
.user-chip small{display:block;color:var(--muted);font-size:11.5px;line-height:1.1}
.user-chip b{font-size:13px;line-height:1.2}
.avatar{width:34px;height:34px;border-radius:50%;display:grid;place-items:center;color:#fff;font-weight:700;font-size:13px;flex-shrink:0}
.avatar.lg{width:84px;height:84px;font-size:30px}
.avatar.sm{width:28px;height:28px;font-size:11px}
.content{padding:26px 32px 48px;max-width:1400px;width:100%}

/* Toasts */
.toasts{position:fixed;top:78px;right:24px;z-index:100;display:flex;flex-direction:column;gap:10px}
.toast{background:#fff;border-left:5px solid var(--g500);padding:12px 16px;border-radius:12px;box-shadow:0 12px 32px rgba(15,23,42,.15);max-width:360px;animation:slide .3s ease;display:flex;gap:10px;align-items:flex-start}
.toast.error{border-color:var(--red)}
.toast button{margin-left:auto;border:0;background:none;cursor:pointer;color:var(--muted);font-size:16px}
@keyframes slide{from{opacity:0;transform:translateX(24px)}to{opacity:1;transform:none}}
@keyframes rise{from{opacity:0;transform:translateY(10px)}to{opacity:1;transform:none}}
.content>*{animation:rise .35s ease both}

/* Cards & grid */
.card{background:var(--card);border-radius:var(--radius);box-shadow:var(--shadow);padding:20px;border:1px solid rgba(229,235,231,.7)}
.card h2{font-size:16px;margin-bottom:4px}
.card .sub{color:var(--muted);font-size:13px;margin-bottom:14px}
.card-head{display:flex;align-items:center;justify-content:space-between;gap:10px;margin-bottom:14px}
.card-head h2{margin:0}
.grid{display:grid;gap:18px}
.g2{grid-template-columns:repeat(2,1fr)}.g3{grid-template-columns:repeat(3,1fr)}.g4{grid-template-columns:repeat(4,1fr)}.g5{grid-template-columns:repeat(5,1fr)}
.g-side{grid-template-columns:minmax(0,1.6fr) minmax(0,1fr)}
.g-form{grid-template-columns:minmax(0,380px) minmax(0,1fr);align-items:start}
.mt{margin-top:18px}
.hero{background:linear-gradient(120deg,var(--g800),var(--g600) 70%,#4ade80);color:#fff;border-radius:20px;padding:26px 30px;display:flex;align-items:center;justify-content:space-between;gap:20px;box-shadow:0 14px 34px rgba(22,163,74,.28);position:relative;overflow:hidden}
.hero::after{content:"🌿";position:absolute;right:-10px;bottom:-34px;font-size:150px;opacity:.12}
.hero h2{font-size:24px;margin-bottom:6px}
.hero p{opacity:.9;max-width:560px}
.hero .lvl{background:rgba(255,255,255,.16);border-radius:14px;padding:14px 18px;min-width:210px;position:relative;z-index:1}
.lvl small{opacity:.85}.lvl b{display:block;font-size:18px}
.lvl .bar{background:rgba(255,255,255,.25)}.lvl .bar i{background:#fff}

/* Journey strip */
.journey{display:grid;grid-template-columns:repeat(4,1fr);gap:14px}
.step{background:#fff;border-radius:14px;padding:14px 16px;box-shadow:var(--shadow);display:flex;gap:12px;align-items:center;position:relative;transition:.15s;border:1px solid var(--line)}
.step:hover{transform:translateY(-3px);border-color:var(--g500)}
.step .n{width:34px;height:34px;border-radius:10px;background:var(--g100);display:grid;place-items:center;font-size:17px;flex-shrink:0}
.step b{display:block;font-size:13.5px}.step small{color:var(--muted);font-size:12px}
.step:not(:last-child)::after{content:"→";position:absolute;right:-14px;top:50%;transform:translateY(-50%);color:var(--g600);font-weight:700;z-index:2;background:var(--bg);width:14px;text-align:center}

/* KPI */
.kpi{display:flex;flex-direction:column;gap:6px}
.kpi .lab{display:flex;align-items:center;gap:8px;color:var(--muted);font-size:12.5px;font-weight:500}
.kpi .lab span{width:28px;height:28px;border-radius:9px;background:var(--g50);display:grid;place-items:center}
.kpi .val{font-size:28px;font-weight:800;letter-spacing:-.02em}
.kpi .val small{font-size:13px;font-weight:600;color:var(--muted)}
.kpi .foot{font-size:12.5px;color:var(--muted)}

/* Badges & status */
.badge{display:inline-flex;align-items:center;gap:5px;padding:3px 10px;border-radius:999px;font-size:12px;font-weight:600;white-space:nowrap}
.b-pending{background:#fef3c7;color:#92400e}.b-assigned{background:#dbeafe;color:#1e40af}.b-completed{background:var(--g100);color:var(--g800)}
.b-good{background:var(--g100);color:var(--g800)}.b-warn{background:#fef3c7;color:#92400e}.b-bad{background:#fee2e2;color:#991b1b}.b-muted{background:#f1f5f9;color:#475569}
.b-staff{background:#e2e8f0;color:#334155}.b-resident{background:var(--g50);color:var(--g700)}
.dot{width:8px;height:8px;border-radius:50%;display:inline-block;background:var(--muted)}
.dot.good{background:var(--g500)}.dot.warn{background:var(--amber)}.dot.bad{background:var(--red)}
.up{color:var(--g700);font-weight:600}.down{color:var(--red);font-weight:600}

/* Progress */
.bar{height:9px;background:#e8efe9;border-radius:99px;overflow:hidden}
.bar i{display:block;height:100%;background:linear-gradient(90deg,var(--g600),var(--g500));border-radius:99px;transition:width .8s ease}
.bar.warn i{background:linear-gradient(90deg,#f59e0b,#fbbf24)}.bar.bad i{background:linear-gradient(90deg,#dc2626,#f87171)}
.bar.lg{height:14px}

/* Buttons & forms */
.btn{display:inline-flex;align-items:center;justify-content:center;gap:8px;padding:10px 18px;border-radius:12px;border:0;background:linear-gradient(135deg,var(--g600),var(--g700));color:#fff;font:inherit;font-weight:600;cursor:pointer;transition:.15s;box-shadow:0 6px 14px rgba(22,163,74,.25)}
.btn:hover{transform:translateY(-2px);box-shadow:0 10px 20px rgba(22,163,74,.3)}
.btn:disabled{background:#cbd5e1;box-shadow:none;cursor:not-allowed;transform:none}
.btn-sm{padding:6px 12px;border-radius:9px;font-size:13px}
.btn-block{width:100%}
.btn-ghost{background:#fff;color:var(--g700);border:1px solid var(--line);box-shadow:none}
.btn-ghost:hover{background:var(--g50);box-shadow:none}
.field{margin-bottom:14px}
.field label{display:block;font-size:13px;font-weight:600;margin-bottom:6px}
.field small{color:var(--muted);font-size:12px}
input[type=text],input[type=email],input[type=number],input[type=date],input[type=search],select,textarea{width:100%;padding:10px 12px;border:1px solid #d7e0da;border-radius:11px;font:inherit;background:#fff;color:var(--text);transition:.15s}
input:focus,select:focus,textarea:focus{outline:0;border-color:var(--g500);box-shadow:0 0 0 4px rgba(34,197,94,.15)}
textarea{resize:vertical;min-height:84px}
.upload{border:2px dashed #bbe5c9;border-radius:12px;padding:16px;text-align:center;background:var(--g50);cursor:pointer;display:block;transition:.15s}
.upload:hover{border-color:var(--g500)}
.upload input{display:none}
#preview{max-width:100%;max-height:150px;border-radius:10px;margin-top:10px;display:none}
.row2{display:grid;grid-template-columns:1fr 1fr;gap:12px}

/* Tables */
.table-wrap{overflow-x:auto}
table{width:100%;border-collapse:collapse}
th{text-align:left;font-size:12px;text-transform:uppercase;letter-spacing:.06em;color:var(--muted);padding:10px 12px;border-bottom:1px solid var(--line);white-space:nowrap}
td{padding:12px;border-bottom:1px solid #eff3f0;vertical-align:middle}
tbody tr:hover{background:#fafdfb}
.thumb{width:52px;height:40px;border-radius:8px;object-fit:cover;border:1px solid var(--line)}
.status-form{display:flex;gap:6px}
.status-form select{padding:6px 8px;font-size:13px;width:auto}
.muted{color:var(--muted)}.small{font-size:12.5px}
.empty{text-align:center;padding:28px;color:var(--muted)}

/* Tabs / filters */
.pills{display:flex;gap:6px;flex-wrap:wrap}
.pill{border:1px solid var(--line);background:#fff;padding:6px 14px;border-radius:999px;font:inherit;font-size:13px;font-weight:600;cursor:pointer;color:#475569;transition:.15s}
.pill:hover{border-color:var(--g500)}
.pill.active{background:var(--g600);color:#fff;border-color:var(--g600)}
.tab-panel{display:none}.tab-panel.active{display:block;animation:rise .3s ease}

/* Charts */
.chart-box{position:relative;height:270px}
.chart-box.sm{height:220px}

/* Challenges */
.ch-card{display:flex;flex-direction:column;gap:12px;transition:.2s}
.ch-card:hover{transform:translateY(-4px);box-shadow:0 14px 34px rgba(15,23,42,.1)}
.ch-top{display:flex;gap:14px;align-items:flex-start}
.ch-ic{width:52px;height:52px;border-radius:15px;background:var(--g50);display:grid;place-items:center;font-size:26px;flex-shrink:0;border:1px solid var(--g100)}
.ch-card h3{font-size:16px}
.ch-meta{display:flex;gap:8px;flex-wrap:wrap}
.chip{background:#f1f5f9;border-radius:8px;padding:3px 9px;font-size:12px;font-weight:600;color:#475569}
.chip.green{background:var(--g100);color:var(--g800)}
.ch-card form.inline{display:flex;gap:8px}

/* Leaderboard */
.podium{display:grid;grid-template-columns:1fr 1.15fr 1fr;gap:16px;align-items:end;margin-bottom:18px}
.pod{background:#fff;border-radius:18px;padding:20px 14px;text-align:center;box-shadow:var(--shadow);border:1px solid var(--line)}
.pod.first{background:linear-gradient(160deg,#fffbeb,#fff);border-color:#fde68a;padding-bottom:30px}
.pod .medal{font-size:32px}.pod .avatar{margin:8px auto}
.pod b{display:block}.pod .pts{font-size:22px;font-weight:800;color:var(--g700)}
.rank{width:30px;height:30px;border-radius:50%;background:#f1f5f9;display:inline-grid;place-items:center;font-weight:700;font-size:13px}
.rank.r1{background:#fef3c7}.rank.r2{background:#e2e8f0}.rank.r3{background:#fed7aa}
tr.me{background:var(--g50)}
.person{display:flex;align-items:center;gap:10px}
.rules{list-style:none}
.rules li{display:flex;justify-content:space-between;padding:9px 0;border-bottom:1px dashed var(--line);font-size:13.5px}
.rules li:last-child{border:0}
.rules b{color:var(--g700)}
.feed li{list-style:none;display:flex;gap:10px;align-items:center;padding:9px 0;border-bottom:1px solid #f0f4f1;font-size:13px}
.feed li:last-child{border:0}
.feed .plus{margin-left:auto;font-weight:700;color:var(--g700);white-space:nowrap}
.legend-row{display:flex;justify-content:space-between;font-size:13px;margin-bottom:6px}

.error-page{text-align:center;padding:80px 20px}.error-page h1{font-size:72px;color:var(--g600)}

/* Responsive */
@media(max-width:1200px){.g5{grid-template-columns:repeat(3,1fr)}.g4{grid-template-columns:repeat(2,1fr)}.g-side,.g-form{grid-template-columns:1fr}}
@media(max-width:900px){
  .sidebar{transform:translateX(-100%)}.sidebar.open{transform:none;box-shadow:0 0 0 100vmax rgba(0,0,0,.45)}
  .main{margin-left:0}.menu-btn{display:block}
  .topbar,.content{padding-left:16px;padding-right:16px}
  .g2,.g3,.g5,.journey{grid-template-columns:1fr 1fr}
  .journey .step::after{display:none}
  .hero{flex-direction:column;align-items:flex-start}
  .user-chip div{display:none}.user-chip{padding:5px}
}
@media(max-width:560px){.g2,.g3,.g4,.g5,.journey,.row2{grid-template-columns:1fr}.podium{grid-template-columns:1fr}.topbar .date{display:none}.pts-chip{display:none}}
'''

JS_TEXT = r'''// EcoTrack shared UI behaviour
document.addEventListener('DOMContentLoaded', function () {
  // Mobile sidebar
  var sb = document.getElementById('sidebar');
  var mb = document.getElementById('menuBtn');
  if (mb && sb) {
    mb.addEventListener('click', function (e) { e.stopPropagation(); sb.classList.toggle('open'); });
    document.addEventListener('click', function (e) {
      if (sb.classList.contains('open') && !sb.contains(e.target)) sb.classList.remove('open');
    });
  }

  // Auto-dismiss toasts
  document.querySelectorAll('.toast').forEach(function (t) {
    setTimeout(function () { t.style.transition = '.4s'; t.style.opacity = '0'; setTimeout(function () { t.remove(); }, 400); }, 5000);
    var b = t.querySelector('button');
    if (b) b.addEventListener('click', function () { t.remove(); });
  });

  // Image preview
  var img = document.getElementById('image');
  var prev = document.getElementById('preview');
  var fname = document.getElementById('fileName');
  if (img && prev) {
    img.addEventListener('change', function () {
      var f = img.files && img.files[0];
      if (!f) { prev.style.display = 'none'; if (fname) fname.textContent = 'Click to upload a photo (optional)'; return; }
      if (fname) fname.textContent = f.name;
      var r = new FileReader();
      r.onload = function (e) { prev.src = e.target.result; prev.style.display = 'block'; };
      r.readAsDataURL(f);
    });
  }

  // Generic tabs: .pill[data-tab] controls .tab-panel#tab-<name>
  document.querySelectorAll('.pill[data-tab]').forEach(function (btn) {
    btn.addEventListener('click', function () {
      document.querySelectorAll('.pill[data-tab]').forEach(function (b) { b.classList.remove('active'); });
      document.querySelectorAll('.tab-panel').forEach(function (p) { p.classList.remove('active'); });
      btn.classList.add('active');
      var panel = document.getElementById('tab-' + btn.dataset.tab);
      if (panel) panel.classList.add('active');
      var sel = document.getElementById('rtype');
      if (sel) sel.value = btn.dataset.tab;
      window.dispatchEvent(new Event('resize'));
    });
  });

  // Waste table filters
  var filter = 'all', mineOnly = false;
  var rows = document.querySelectorAll('#reportRows tr[data-status]');
  var search = document.getElementById('reportSearch');
  function applyFilter() {
    var term = search ? search.value.toLowerCase() : '';
    var shown = 0;
    rows.forEach(function (r) {
      var ok = (filter === 'all' || r.dataset.status === filter) &&
               (!mineOnly || r.dataset.mine === '1') &&
               (!term || r.textContent.toLowerCase().indexOf(term) > -1);
      r.style.display = ok ? '' : 'none';
      if (ok) shown++;
    });
    var empty = document.getElementById('noRows');
    if (empty) empty.style.display = shown ? 'none' : 'block';
  }
  document.querySelectorAll('.pill[data-filter]').forEach(function (b) {
    b.addEventListener('click', function () {
      document.querySelectorAll('.pill[data-filter]').forEach(function (x) { x.classList.remove('active'); });
      b.classList.add('active'); filter = b.dataset.filter; applyFilter();
    });
  });
  var mine = document.getElementById('mineOnly');
  if (mine) mine.addEventListener('change', function () { mineOnly = mine.checked; applyFilter(); });
  if (search) search.addEventListener('input', applyFilter);

  // Count-up animation for KPI numbers
  document.querySelectorAll('[data-count]').forEach(function (el) {
    var end = parseFloat(el.dataset.count), dec = (el.dataset.count.split('.')[1] || '').length, t0 = null;
    if (isNaN(end)) return;
    function step(ts) {
      if (!t0) t0 = ts;
      var p = Math.min((ts - t0) / 700, 1);
      el.textContent = (end * (1 - Math.pow(1 - p, 3))).toLocaleString(undefined, { minimumFractionDigits: dec, maximumFractionDigits: dec });
      if (p < 1) requestAnimationFrame(step);
    }
    requestAnimationFrame(step);
  });

  // Chart.js defaults
  if (window.Chart) {
    Chart.defaults.font.family = "'Inter', system-ui, sans-serif";
    Chart.defaults.color = '#64748b';
    Chart.defaults.plugins.legend.labels.usePointStyle = true;
    Chart.defaults.plugins.legend.labels.boxWidth = 8;
  }
});
'''


def write_static_files():
    """Write CSS/JS next to this script so Flask's /static route can serve them."""
    for rel, text in (("css/style.css", CSS_TEXT), ("js/app.js", JS_TEXT)):
        path = os.path.join(BASE_DIR, "static", *rel.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)


app = Flask(__name__)
app.jinja_loader = DictLoader(TEMPLATES)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "ecotrack-hackathon-secret")
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024  # 5 MB uploads

# ----------------------------------------------------------------------------
# Predefined rules
# ----------------------------------------------------------------------------
WASTE_CATEGORIES = ["Household Garbage", "Plastic Waste", "Organic / Food Waste",
                    "E-Waste", "Construction Debris", "Hazardous Waste", "Garden Waste"]
WASTE_STATUSES = ["Pending", "Assigned", "Completed"]
UNITS = {"water": "L", "electricity": "kWh"}
MAX_DAILY = {"water": 100000, "electricity": 5000}

POINT_RULES = {
    "report_waste": 10,    # submit a waste report
    "waste_resolved": 5,   # bonus when your report is marked Completed
    "log_usage": 1,        # first log of a day for water/electricity
    "set_target": 10,      # set a saving target (once per resource per month)
    "join_challenge": 5,   # join a challenge
    "target_bonus": 25,    # (shown on page) finishing a month under target - informational
}
COMMUNITY_GOAL_POINTS = 2500
LEVELS = [(0, "Seedling"), (50, "Sprout"), (150, "Sapling"), (300, "Young Tree"), (500, "Forest Guardian")]

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL, email TEXT,
  role TEXT NOT NULL CHECK(role IN ('resident','staff')),
  flat TEXT, color TEXT DEFAULT '#16a34a',
  created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS waste_reports(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL, category TEXT NOT NULL, location TEXT NOT NULL,
  description TEXT, image TEXT,
  status TEXT NOT NULL DEFAULT 'Pending', assigned_to INTEGER,
  created_at TEXT NOT NULL, updated_at TEXT,
  FOREIGN KEY(user_id) REFERENCES users(id));
CREATE TABLE IF NOT EXISTS consumption(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL,
  rtype TEXT NOT NULL CHECK(rtype IN ('water','electricity')),
  day TEXT NOT NULL, value REAL NOT NULL,
  UNIQUE(user_id, rtype, day),
  FOREIGN KEY(user_id) REFERENCES users(id));
CREATE TABLE IF NOT EXISTS targets(
  user_id INTEGER NOT NULL,
  rtype TEXT NOT NULL CHECK(rtype IN ('water','electricity')),
  monthly_target REAL NOT NULL,
  PRIMARY KEY(user_id, rtype));
CREATE TABLE IF NOT EXISTS challenges(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  title TEXT NOT NULL, description TEXT, category TEXT, icon TEXT,
  goal_count INTEGER NOT NULL, points_per_activity INTEGER NOT NULL,
  bonus_points INTEGER NOT NULL, activity_prompt TEXT);
CREATE TABLE IF NOT EXISTS user_challenges(
  user_id INTEGER NOT NULL, challenge_id INTEGER NOT NULL,
  joined_at TEXT NOT NULL, completed_at TEXT,
  PRIMARY KEY(user_id, challenge_id));
CREATE TABLE IF NOT EXISTS activities(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL, challenge_id INTEGER NOT NULL,
  day TEXT NOT NULL, note TEXT, points INTEGER NOT NULL,
  UNIQUE(user_id, challenge_id, day));
CREATE TABLE IF NOT EXISTS points_log(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL, points INTEGER NOT NULL,
  reason TEXT NOT NULL, ref TEXT, created_at TEXT NOT NULL);
"""


# ----------------------------------------------------------------------------
# Database helpers
# ----------------------------------------------------------------------------
def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys=ON")
    return g.db


@app.teardown_appcontext
def close_db(_exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def q(sql, args=(), one=False):
    cur = get_db().execute(sql, args)
    rows = cur.fetchall()
    cur.close()
    if one:
        return rows[0] if rows else None
    return rows


def now_str():
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def award(db, uid, pts, reason, ref=None, when=None):
    """Insert a points entry. If ref is given it is only awarded once."""
    if ref and db.execute("SELECT 1 FROM points_log WHERE user_id=? AND ref=?", (uid, ref)).fetchone():
        return False
    db.execute("INSERT INTO points_log(user_id,points,reason,ref,created_at) VALUES(?,?,?,?,?)",
               (uid, pts, reason, ref, when or now_str()))
    return True


def level_info(pts):
    idx = 0
    for i, (need, _name) in enumerate(LEVELS):
        if pts >= need:
            idx = i
    name = LEVELS[idx][1]
    if idx + 1 < len(LEVELS):
        nxt_need, nxt_name = LEVELS[idx + 1]
        span = nxt_need - LEVELS[idx][0]
        pct = round((pts - LEVELS[idx][0]) / span * 100)
        return {"name": name, "next": nxt_name, "to_next": nxt_need - pts, "pct": pct}
    return {"name": name, "next": None, "to_next": 0, "pct": 100}


# ----------------------------------------------------------------------------
# Sample data
# ----------------------------------------------------------------------------
def make_placeholder_svg(filename, label, color):
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" width="480" height="320" viewBox="0 0 480 320">'
           f'<rect width="480" height="320" fill="{color}"/>'
           '<circle cx="240" cy="130" r="54" fill="#ffffff" fill-opacity=".25"/>'
           '<rect x="212" y="100" width="56" height="64" rx="8" fill="#ffffff" fill-opacity=".7"/>'
           f'<text x="240" y="238" font-family="Arial" font-size="26" fill="#ffffff" text-anchor="middle">{label}</text>'
           '<text x="240" y="270" font-family="Arial" font-size="15" fill="#ffffff" fill-opacity=".8" text-anchor="middle">Sample photo</text>'
           '</svg>')
    with open(os.path.join(UPLOAD_DIR, filename), "w", encoding="utf-8") as f:
        f.write(svg)


def seed(db):
    rnd = random.Random(42)
    today = date.today()
    os.makedirs(UPLOAD_DIR, exist_ok=True)

    users = [
        ("Aarav Sharma", "aarav@greenvalley.in", "resident", "A-101", "#16a34a"),
        ("Priya Patil", "priya@greenvalley.in", "resident", "A-203", "#0ea5e9"),
        ("Rohan Deshmukh", "rohan@greenvalley.in", "resident", "B-102", "#f59e0b"),
        ("Sneha Kulkarni", "sneha@greenvalley.in", "resident", "B-305", "#ec4899"),
        ("Vikram Joshi", "vikram@greenvalley.in", "resident", "C-201", "#8b5cf6"),
        ("Ananya Iyer", "ananya@greenvalley.in", "resident", "C-404", "#14b8a6"),
        ("Meera Nair", "meera@greenvalley.in", "resident", "D-110", "#ef4444"),
        ("Suresh Pawar", "suresh@greenvalley.in", "staff", "Staff Qtrs 1", "#334155"),
        ("Kavita More", "kavita@greenvalley.in", "staff", "Staff Qtrs 2", "#475569"),
    ]
    db.executemany("INSERT INTO users(name,email,role,flat,color) VALUES(?,?,?,?,?)", users)

    challenges = [
        ("Plastic-Free Week", "Skip single-use plastic: carry a bag, bottle and container for 7 days.",
         "plastic", "🛍️", 7, 10, 50, "Avoided single-use plastic today"),
        ("Switch Off & Save", "Turn off lights and idle appliances. Log every day you cut standby power.",
         "electricity", "💡", 10, 8, 40, "Switched off unused lights and appliances"),
        ("Water Warrior", "Shorter showers, fix leaks, reuse water. Build a 7-day conservation streak.",
         "water", "💧", 7, 8, 40, "Saved water (short shower / reused water)"),
        ("Segregate at Source", "Separate wet, dry and hazardous waste at home for 10 days.",
         "waste", "♻️", 10, 6, 35, "Segregated household waste correctly"),
        ("Green Commute", "Walk, cycle, carpool or use public transport instead of driving alone.",
         "transport", "🚲", 5, 12, 50, "Used a low-carbon commute today"),
        ("Plant & Nurture", "Plant or care for a plant or tree in the community garden.",
         "green", "🌱", 3, 15, 40, "Planted or watered a plant today"),
    ]
    db.executemany("INSERT INTO challenges(title,description,category,icon,goal_count,points_per_activity,"
                   "bonus_points,activity_prompt) VALUES(?,?,?,?,?,?,?,?)", challenges)

    # Consumption + targets (75 days of history for every user)
    base = {1: (430, 9.0, 0.88), 2: (400, 8.2, 0.90), 3: (520, 11.5, 1.08), 4: (360, 7.4, 0.86),
            5: (480, 10.2, 1.02), 6: (390, 8.0, 0.84), 7: (450, 9.6, 0.97), 8: (330, 6.8, 0.93), 9: (350, 7.1, 0.99)}
    for uid, (bw, be, eff) in base.items():
        for back in range(75, -1, -1):
            d = today - timedelta(days=back)
            weekend = 1.12 if d.weekday() >= 5 else 1.0
            trend = 1.0 - 0.06 * (75 - back) / 75  # households slowly improve
            w = bw * eff * weekend * trend * (1 + rnd.uniform(-0.15, 0.15))
            e = be * eff * weekend * trend * (1 + rnd.uniform(-0.15, 0.15))
            db.execute("INSERT INTO consumption(user_id,rtype,day,value) VALUES(?,?,?,?)",
                       (uid, "water", d.isoformat(), round(w, 1)))
            db.execute("INSERT INTO consumption(user_id,rtype,day,value) VALUES(?,?,?,?)",
                       (uid, "electricity", d.isoformat(), round(e, 2)))
        db.execute("INSERT INTO targets VALUES(?,?,?)", (uid, "water", round(bw * 30 * 0.92, -1)))
        db.execute("INSERT INTO targets VALUES(?,?,?)", (uid, "electricity", round(be * 30 * 0.92, 0)))
        award(db, uid, 14, "Logged resource usage (sample history)", when=(today - timedelta(days=10)).strftime("%Y-%m-%d 09:00"))
        award(db, uid, 20, "Set saving targets", when=(today - timedelta(days=20)).strftime("%Y-%m-%d 10:00"))

    # Waste reports: (user, category, location, description, status, days_ago, image_label)
    reports = [
        (1, "Household Garbage", "Near Gate 2, Green Valley Society", "Overflowing bins since two days, strong smell.", "Pending", 0, None),
        (2, "Plastic Waste", "Lake Road bus stop", "Plastic bottles and bags piled behind the bench.", "Assigned", 1, ("Plastic Waste", "#0ea5e9")),
        (3, "Construction Debris", "Plot 14, Sector B", "Bricks and cement bags left on the footpath.", "Assigned", 2, None),
        (4, "Organic / Food Waste", "Community Market, Lane 3", "Vegetable waste dumped outside the market.", "Completed", 4, ("Organic Waste", "#16a34a")),
        (5, "E-Waste", "Tower C basement", "Old monitors and cables dumped near parking.", "Pending", 1, None),
        (6, "Garden Waste", "Park Avenue, Block D", "Tree cuttings blocking the walkway.", "Completed", 6, None),
        (7, "Hazardous Waste", "Clinic Road", "Broken tube lights and paint cans on roadside.", "Assigned", 3, ("Hazardous Waste", "#f59e0b")),
        (1, "Plastic Waste", "Riverside Walkway", "Food wrappers and plastic cups scattered.", "Completed", 8, None),
        (2, "Household Garbage", "Block A, behind water tank", "Unsegregated garbage bags piling up.", "Pending", 0, None),
        (4, "Construction Debris", "Sector B service lane", "Sand heap spilling onto the drain.", "Completed", 10, None),
        (3, "Organic / Food Waste", "Temple Street", "Festival leftovers not collected.", "Completed", 12, None),
        (5, "Household Garbage", "School Road corner", "Bins damaged, garbage spreading on road.", "Pending", 2, None),
    ]
    for i, (uid, cat, loc, desc, status, ago, img) in enumerate(reports, start=1):
        created = (datetime.now() - timedelta(days=ago, hours=rnd.randint(0, 5))).strftime("%Y-%m-%d %H:%M")
        image = None
        if img:
            image = f"sample_{i}.svg"
            make_placeholder_svg(image, img[0], img[1])
        assigned = (8 if i % 2 else 9) if status != "Pending" else None
        db.execute("INSERT INTO waste_reports(user_id,category,location,description,image,status,assigned_to,"
                   "created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?)",
                   (uid, cat, loc, desc, image, status, assigned, created, created))
        award(db, uid, POINT_RULES["report_waste"], f"Reported waste: {cat}", ref=f"report:{i}", when=created)
        if status == "Completed":
            award(db, uid, POINT_RULES["waste_resolved"], f"Report #{i} resolved", ref=f"resolved:{i}", when=created)

    # Challenge participation: user -> [(challenge_id, n_activities)]
    plan = {1: [(1, 4), (2, 3)], 2: [(1, 7), (3, 5), (4, 6)], 3: [(2, 10), (5, 2)], 4: [(3, 7), (1, 5), (6, 1)],
            5: [(4, 4), (5, 5)], 6: [(1, 7), (2, 6), (3, 4), (6, 3)], 7: [(4, 10), (3, 2)], 8: [(5, 3)], 9: [(2, 5)]}
    ch = {r["id"]: r for r in db.execute("SELECT * FROM challenges")}
    for uid, items in plan.items():
        for cid, n in items:
            c = ch[cid]
            joined = (today - timedelta(days=n + 2)).strftime("%Y-%m-%d 08:00")
            db.execute("INSERT INTO user_challenges(user_id,challenge_id,joined_at) VALUES(?,?,?)", (uid, cid, joined))
            award(db, uid, POINT_RULES["join_challenge"], f"Joined challenge: {c['title']}", ref=f"join:{cid}", when=joined)
            for k in range(n):
                day = (today - timedelta(days=n - k)).isoformat()  # starts yesterday, never today
                db.execute("INSERT INTO activities(user_id,challenge_id,day,note,points) VALUES(?,?,?,?,?)",
                           (uid, cid, day, c["activity_prompt"], c["points_per_activity"]))
                award(db, uid, c["points_per_activity"], f"{c['title']}: activity logged", when=day + " 19:00")
            if n >= c["goal_count"]:
                done = (today - timedelta(days=1)).strftime("%Y-%m-%d 20:00")
                db.execute("UPDATE user_challenges SET completed_at=? WHERE user_id=? AND challenge_id=?", (done, uid, cid))
                award(db, uid, c["bonus_points"], f"Completed challenge: {c['title']}", ref=f"complete:{cid}", when=done)


def init_db():
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    db = sqlite3.connect(DB_PATH)
    db.row_factory = sqlite3.Row
    db.executescript(SCHEMA)
    if db.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
        seed(db)
        db.commit()
    db.close()


# ----------------------------------------------------------------------------
# Session / templating helpers
# ----------------------------------------------------------------------------
def current_user():
    if "cu" not in g:
        uid = session.get("uid", 1)
        user = q("SELECT * FROM users WHERE id=?", (uid,), one=True) or q("SELECT * FROM users ORDER BY id LIMIT 1", one=True)
        g.cu = user
    return g.cu


def is_staff():
    return current_user()["role"] == "staff"


def user_points(uid):
    return q("SELECT COALESCE(SUM(points),0) s FROM points_log WHERE user_id=?", (uid,), one=True)["s"]


def leaderboard():
    rows = q("""SELECT u.id,u.name,u.role,u.flat,u.color,COALESCE(SUM(p.points),0) pts,
                 (SELECT COUNT(*) FROM user_challenges uc WHERE uc.user_id=u.id AND uc.completed_at IS NOT NULL) done,
                 (SELECT COUNT(*) FROM activities a WHERE a.user_id=u.id) acts,
                 (SELECT COUNT(*) FROM waste_reports w WHERE w.user_id=u.id) reports
                 FROM users u LEFT JOIN points_log p ON p.user_id=u.id
                 GROUP BY u.id ORDER BY pts DESC, u.name""")
    out = []
    for i, r in enumerate(rows, start=1):
        d = dict(r)
        d["rank"] = i
        d["level"] = level_info(d["pts"])["name"]
        out.append(d)
    return out


@app.context_processor
def inject_globals():
    cu = current_user()
    pts = user_points(cu["id"])
    return {
        "cu": cu, "cu_pts": pts, "cu_level": level_info(pts), "staff": cu["role"] == "staff",
        "all_users": q("SELECT id,name,role FROM users ORDER BY role DESC, id"),
        "today_label": date.today().strftime("%A, %d %B %Y"),
        "rules": POINT_RULES, "endpoint": request.endpoint,
    }


@app.template_filter("fmt_dt")
def fmt_dt(value):
    try:
        return datetime.strptime(value[:16], "%Y-%m-%d %H:%M").strftime("%d %b, %H:%M")
    except (ValueError, TypeError):
        return value or ""


@app.template_filter("initials")
def initials(name):
    parts = (name or "?").split()
    return (parts[0][0] + (parts[-1][0] if len(parts) > 1 else "")).upper()


@app.errorhandler(403)
def forbidden(_e):
    return render_template("error.html", code=403, msg="Only collection staff can do that."), 403


@app.errorhandler(404)
def not_found(_e):
    return render_template("error.html", code=404, msg="Page not found."), 404


@app.errorhandler(413)
def too_large(_e):
    flash("Image is too large (max 5 MB).", "error")
    return redirect(url_for("waste"))


# ----------------------------------------------------------------------------
# Resource calculations
# ----------------------------------------------------------------------------
def community_pace(rtype):
    today = date.today()
    first = today.replace(day=1).isoformat()
    dim = calendar.monthrange(today.year, today.month)[1]
    tt = q("SELECT COALESCE(SUM(monthly_target),0) s FROM targets WHERE rtype=?", (rtype,), one=True)["s"]
    act = q("""SELECT COALESCE(SUM(c.value),0) s FROM consumption c
               JOIN targets t ON t.user_id=c.user_id AND t.rtype=c.rtype
               WHERE c.rtype=? AND c.day>=? AND c.day<=?""", (rtype, first, today.isoformat()), one=True)["s"]
    expected = tt * today.day / dim
    if expected <= 0:
        return None
    saving = (expected - act) / expected * 100
    tone = "good" if saving >= 0 else ("warn" if saving >= -10 else "bad")
    return {"expected": round(expected), "actual": round(act), "saving_pct": round(saving, 1), "tone": tone}


def resource_view(uid, rtype):
    today = date.today()
    dim = calendar.monthrange(today.year, today.month)[1]
    first = today.replace(day=1)
    trow = q("SELECT monthly_target FROM targets WHERE user_id=? AND rtype=?", (uid, rtype), one=True)
    target = trow["monthly_target"] if trow else None
    daily_target = round(target / dim, 2) if target else None

    month_rows = q("SELECT day,value FROM consumption WHERE user_id=? AND rtype=? AND day>=? AND day<=?",
                   (uid, rtype, first.isoformat(), today.isoformat()))
    by_day = {r["day"]: r["value"] for r in month_rows}
    labels = [str(d) for d in range(1, dim + 1)]
    actual = [by_day.get(first.replace(day=d).isoformat()) if d <= today.day else None for d in range(1, dim + 1)]
    mtd = round(sum(by_day.values()), 1)
    avg_daily = round(mtd / today.day, 1)
    projected = round(avg_daily * dim, 1)
    today_val = by_day.get(today.isoformat())
    best = min(by_day.values()) if by_day else None
    worst = max(by_day.values()) if by_day else None

    status, tone, saving, pct_used = "No target set", "muted", None, None
    if target:
        expected = target * today.day / dim
        ratio = mtd / expected if expected else 0
        saving = round(expected - mtd, 1)
        pct_used = round(mtd / target * 100, 1)
        if ratio <= 1:
            status, tone = "On track", "good"
        elif ratio <= 1.10:
            status, tone = "Slightly over pace", "warn"
        else:
            status, tone = "Over target pace", "bad"

    months = []
    for i in range(5, -1, -1):
        y, m = today.year, today.month - i
        while m <= 0:
            m += 12
            y -= 1
        months.append((y, m))
    mlabels, mvals = [], []
    for y, m in months:
        key = f"{y:04d}-{m:02d}"
        s = q("SELECT COALESCE(SUM(value),0) s, COUNT(*) n FROM consumption WHERE user_id=? AND rtype=? AND substr(day,1,7)=?",
              (uid, rtype, key), one=True)
        mlabels.append(calendar.month_abbr[m] + (" (MTD)" if (y, m) == (today.year, today.month) else ""))
        mvals.append(round(s["s"], 1) if s["n"] else None)

    last7 = []
    for i in range(6, -1, -1):
        d = today - timedelta(days=i)
        v = q("SELECT value FROM consumption WHERE user_id=? AND rtype=? AND day=?", (uid, rtype, d.isoformat()), one=True)
        val = v["value"] if v else None
        flag = None
        if val is not None and daily_target:
            flag = "good" if val <= daily_target else ("warn" if val <= daily_target * 1.1 else "bad")
        last7.append({"day": d.strftime("%a %d %b"), "value": val, "flag": flag})

    return {"rtype": rtype, "unit": UNITS[rtype], "target": target, "daily_target": daily_target,
            "labels": labels, "actual": actual, "mtd": mtd, "avg_daily": avg_daily, "projected": projected,
            "today": today_val, "best": best, "worst": worst, "status": status, "tone": tone, "saving": saving,
            "pct_used": pct_used, "mlabels": mlabels, "mvals": mvals, "last7": last7, "days_in_month": dim}


# ----------------------------------------------------------------------------
# Routes: dashboard
# ----------------------------------------------------------------------------
@app.route("/")
def dashboard():
    today = date.today()
    counts = {s: 0 for s in WASTE_STATUSES}
    for r in q("SELECT status, COUNT(*) n FROM waste_reports GROUP BY status"):
        counts[r["status"]] = r["n"]
    total_reports = sum(counts.values())
    resolved_pct = round(counts["Completed"] / total_reports * 100) if total_reports else 0
    cats = q("SELECT category, COUNT(*) n FROM waste_reports GROUP BY category ORDER BY n DESC")
    recent = q("""SELECT w.*, u.name uname FROM waste_reports w JOIN users u ON u.id=w.user_id
                  ORDER BY w.created_at DESC, w.id DESC LIMIT 5""")

    start = (today - timedelta(days=13)).isoformat()
    dim = calendar.monthrange(today.year, today.month)[1]
    trend = {}
    for rtype in ("water", "electricity"):
        rows = q("SELECT day, AVG(value) v FROM consumption WHERE rtype=? AND day>=? GROUP BY day", (rtype, start))
        m = {r["day"]: round(r["v"], 1) for r in rows}
        avg_t = q("SELECT AVG(monthly_target) a FROM targets WHERE rtype=?", (rtype,), one=True)["a"]
        labels, vals = [], []
        for i in range(13, -1, -1):
            d = today - timedelta(days=i)
            labels.append(d.strftime("%d %b"))
            vals.append(m.get(d.isoformat()))
        trend[rtype] = {"labels": labels, "values": vals,
                        "target": round(avg_t / dim, 1) if avg_t else None, "unit": UNITS[rtype]}

    board = leaderboard()
    me = next((b for b in board if b["id"] == current_user()["id"]), None)
    feed = q("""SELECT p.*, u.name uname, u.color ucolor FROM points_log p JOIN users u ON u.id=p.user_id
                ORDER BY p.created_at DESC, p.id DESC LIMIT 6""")
    stats = {
        "participants": q("SELECT COUNT(DISTINCT user_id) n FROM user_challenges", one=True)["n"],
        "activities": q("SELECT COUNT(*) n FROM activities", one=True)["n"],
        "completed": q("SELECT COUNT(*) n FROM user_challenges WHERE completed_at IS NOT NULL", one=True)["n"],
        "total_points": q("SELECT COALESCE(SUM(points),0) s FROM points_log", one=True)["s"],
    }
    return render_template("dashboard.html", counts=counts, total_reports=total_reports, resolved_pct=resolved_pct,
                           cats=[dict(c) for c in cats], recent=recent, trend=trend,
                           pace={"water": community_pace("water"), "electricity": community_pace("electricity")},
                           top5=board[:5], me=me, feed=feed, stats=stats, goal=COMMUNITY_GOAL_POINTS,
                           members=len(board))


# ----------------------------------------------------------------------------
# Routes: waste
# ----------------------------------------------------------------------------
@app.route("/waste")
def waste():
    rows = q("""SELECT w.*, u.name uname, u.flat uflat, s.name sname FROM waste_reports w
                JOIN users u ON u.id=w.user_id LEFT JOIN users s ON s.id=w.assigned_to
                ORDER BY w.created_at DESC, w.id DESC""")
    counts = {s: 0 for s in WASTE_STATUSES}
    for r in rows:
        counts[r["status"]] += 1
    return render_template("waste.html", reports=rows, counts=counts, categories=WASTE_CATEGORIES,
                           statuses=WASTE_STATUSES)


@app.post("/waste/report")
def waste_report():
    cu = current_user()
    cat = request.form.get("category", "").strip()
    loc = request.form.get("location", "").strip()
    desc = request.form.get("description", "").strip()[:500]
    if cat not in WASTE_CATEGORIES:
        flash("Please choose a waste category.", "error")
        return redirect(url_for("waste"))
    if len(loc) < 3:
        flash("Please enter a location (at least 3 characters).", "error")
        return redirect(url_for("waste"))
    image = None
    f = request.files.get("image")
    if f and f.filename:
        ext = f.filename.rsplit(".", 1)[-1].lower() if "." in f.filename else ""
        if ext not in ALLOWED_EXT:
            flash("Image must be PNG, JPG, GIF or WEBP.", "error")
            return redirect(url_for("waste"))
        os.makedirs(UPLOAD_DIR, exist_ok=True)
        image = uuid.uuid4().hex + "." + ext
        f.save(os.path.join(UPLOAD_DIR, image))
    db = get_db()
    ts = now_str()
    cur = db.execute("INSERT INTO waste_reports(user_id,category,location,description,image,status,created_at,updated_at)"
                     " VALUES(?,?,?,?,?,'Pending',?,?)", (cu["id"], cat, loc, desc, image, ts, ts))
    rid = cur.lastrowid
    award(db, cu["id"], POINT_RULES["report_waste"], f"Reported waste: {cat}", ref=f"report:{rid}")
    db.commit()
    flash(f"Report #{rid} submitted. You earned +{POINT_RULES['report_waste']} points!", "success")
    return redirect(url_for("waste"))


@app.post("/waste/<int:rid>/status")
def waste_status(rid):
    if not is_staff():
        abort(403)
    status = request.form.get("status")
    if status not in WASTE_STATUSES:
        flash("Invalid status.", "error")
        return redirect(url_for("waste"))
    report = q("SELECT * FROM waste_reports WHERE id=?", (rid,), one=True)
    if not report:
        abort(404)
    db = get_db()
    assigned = None if status == "Pending" else (report["assigned_to"] or current_user()["id"])
    db.execute("UPDATE waste_reports SET status=?, assigned_to=?, updated_at=? WHERE id=?",
               (status, assigned, now_str(), rid))
    msg = f"Report #{rid} marked {status}."
    if status == "Completed":
        if award(db, report["user_id"], POINT_RULES["waste_resolved"], f"Report #{rid} resolved", ref=f"resolved:{rid}"):
            msg += f" Reporter earned +{POINT_RULES['waste_resolved']} points."
    db.commit()
    flash(msg, "success")
    return redirect(url_for("waste"))


# ----------------------------------------------------------------------------
# Routes: resources
# ----------------------------------------------------------------------------
@app.route("/resources")
def resources():
    uid = current_user()["id"]
    data = {"water": resource_view(uid, "water"), "electricity": resource_view(uid, "electricity")}
    recent = q("SELECT * FROM consumption WHERE user_id=? ORDER BY day DESC, rtype LIMIT 10", (uid,))
    return render_template("resources.html", data=data, recent=recent, today_iso=date.today().isoformat(),
                           min_iso=(date.today() - timedelta(days=60)).isoformat(),
                           tab=request.args.get("tab", "water"))


@app.post("/resources/add")
def resources_add():
    uid = current_user()["id"]
    rtype = request.form.get("rtype", "")
    day = request.form.get("day", "")
    tab = rtype if rtype in UNITS else "water"
    try:
        value = float(request.form.get("value", ""))
        d = datetime.strptime(day, "%Y-%m-%d").date()
    except ValueError:
        flash("Enter a valid date and number.", "error")
        return redirect(url_for("resources", tab=tab))
    if rtype not in UNITS or value <= 0 or value > MAX_DAILY[rtype]:
        flash("Enter a realistic positive value for the selected resource.", "error")
        return redirect(url_for("resources", tab=tab))
    if d > date.today() or d < date.today() - timedelta(days=60):
        flash("Date must be within the last 60 days and not in the future.", "error")
        return redirect(url_for("resources", tab=tab))
    db = get_db()
    existing = db.execute("SELECT id FROM consumption WHERE user_id=? AND rtype=? AND day=?",
                          (uid, rtype, d.isoformat())).fetchone()
    if existing:
        db.execute("UPDATE consumption SET value=? WHERE id=?", (value, existing["id"]))
        flash(f"Updated {rtype} usage for {d.strftime('%d %b')} to {value:g} {UNITS[rtype]}.", "success")
    else:
        db.execute("INSERT INTO consumption(user_id,rtype,day,value) VALUES(?,?,?,?)", (uid, rtype, d.isoformat(), value))
        award(db, uid, POINT_RULES["log_usage"], f"Logged {rtype} usage", ref=f"usage:{rtype}:{d.isoformat()}")
        flash(f"Saved {value:g} {UNITS[rtype]} of {rtype} for {d.strftime('%d %b')}. +{POINT_RULES['log_usage']} point.", "success")
    db.commit()
    return redirect(url_for("resources", tab=tab))


@app.post("/resources/target")
def resources_target():
    uid = current_user()["id"]
    db = get_db()
    month = date.today().strftime("%Y-%m")
    saved, earned = [], 0
    for rtype in UNITS:
        raw = request.form.get(f"{rtype}_target", "").strip()
        if not raw:
            continue
        try:
            val = float(raw)
        except ValueError:
            flash(f"Invalid {rtype} target.", "error")
            return redirect(url_for("resources", tab=rtype))
        if val <= 0 or val > MAX_DAILY[rtype] * 31:
            flash(f"Please enter a realistic monthly {rtype} target.", "error")
            return redirect(url_for("resources", tab=rtype))
        db.execute("INSERT INTO targets(user_id,rtype,monthly_target) VALUES(?,?,?) "
                   "ON CONFLICT(user_id,rtype) DO UPDATE SET monthly_target=excluded.monthly_target", (uid, rtype, val))
        if award(db, uid, POINT_RULES["set_target"], f"Set {rtype} saving target", ref=f"target:{rtype}:{month}"):
            earned += POINT_RULES["set_target"]
        saved.append(rtype)
    db.commit()
    if not saved:
        flash("Enter at least one target value.", "error")
    else:
        flash("Saving targets updated" + (f" (+{earned} points)." if earned else "."), "success")
    return redirect(url_for("resources", tab=saved[0] if saved else "water"))


@app.route("/api/resources")
def api_resources():
    uid = current_user()["id"]
    return jsonify({"water": resource_view(uid, "water"), "electricity": resource_view(uid, "electricity")})


# ----------------------------------------------------------------------------
# Routes: challenges
# ----------------------------------------------------------------------------
def challenges_for(uid):
    today = date.today().isoformat()
    out = []
    for c in q("SELECT * FROM challenges ORDER BY id"):
        d = dict(c)
        uc = q("SELECT * FROM user_challenges WHERE user_id=? AND challenge_id=?", (uid, c["id"]), one=True)
        d["joined"] = uc is not None
        d["completed"] = bool(uc and uc["completed_at"])
        d["progress"] = q("SELECT COUNT(*) n FROM activities WHERE user_id=? AND challenge_id=?", (uid, c["id"]), one=True)["n"]
        d["done_today"] = q("SELECT 1 FROM activities WHERE user_id=? AND challenge_id=? AND day=?",
                            (uid, c["id"], today), one=True) is not None
        d["participants"] = q("SELECT COUNT(*) n FROM user_challenges WHERE challenge_id=?", (c["id"],), one=True)["n"]
        d["finishers"] = q("SELECT COUNT(*) n FROM user_challenges WHERE challenge_id=? AND completed_at IS NOT NULL",
                           (c["id"],), one=True)["n"]
        d["pct"] = min(100, round(d["progress"] / c["goal_count"] * 100))
        out.append(d)
    return out


@app.route("/challenges")
def challenges():
    uid = current_user()["id"]
    items = challenges_for(uid)
    history = q("""SELECT a.day, a.note, a.points, c.title, c.icon FROM activities a JOIN challenges c ON c.id=a.challenge_id
                   WHERE a.user_id=? ORDER BY a.day DESC, a.id DESC LIMIT 8""", (uid,))
    summary = {"joined": sum(1 for i in items if i["joined"]), "completed": sum(1 for i in items if i["completed"]),
               "activities": q("SELECT COUNT(*) n FROM activities WHERE user_id=?", (uid,), one=True)["n"]}
    return render_template("challenges.html", items=items, history=history, summary=summary)


@app.post("/challenges/<int:cid>/join")
def challenge_join(cid):
    uid = current_user()["id"]
    c = q("SELECT * FROM challenges WHERE id=?", (cid,), one=True)
    if not c:
        abort(404)
    db = get_db()
    if db.execute("SELECT 1 FROM user_challenges WHERE user_id=? AND challenge_id=?", (uid, cid)).fetchone():
        flash("You have already joined this challenge.", "error")
        return redirect(url_for("challenges"))
    db.execute("INSERT INTO user_challenges(user_id,challenge_id,joined_at) VALUES(?,?,?)", (uid, cid, now_str()))
    award(db, uid, POINT_RULES["join_challenge"], f"Joined challenge: {c['title']}", ref=f"join:{cid}")
    db.commit()
    flash(f"You joined “{c['title']}”! +{POINT_RULES['join_challenge']} points.", "success")
    return redirect(url_for("challenges"))


@app.post("/challenges/<int:cid>/complete")
def challenge_complete(cid):
    uid = current_user()["id"]
    c = q("SELECT * FROM challenges WHERE id=?", (cid,), one=True)
    if not c:
        abort(404)
    db = get_db()
    uc = db.execute("SELECT * FROM user_challenges WHERE user_id=? AND challenge_id=?", (uid, cid)).fetchone()
    if not uc:
        flash("Join the challenge first.", "error")
        return redirect(url_for("challenges"))
    if uc["completed_at"]:
        flash("You already completed this challenge. Great job!", "error")
        return redirect(url_for("challenges"))
    today = date.today().isoformat()
    if db.execute("SELECT 1 FROM activities WHERE user_id=? AND challenge_id=? AND day=?", (uid, cid, today)).fetchone():
        flash("You already logged this challenge today. Come back tomorrow!", "error")
        return redirect(url_for("challenges"))
    note = request.form.get("note", "").strip()[:200] or c["activity_prompt"]
    db.execute("INSERT INTO activities(user_id,challenge_id,day,note,points) VALUES(?,?,?,?,?)",
               (uid, cid, today, note, c["points_per_activity"]))
    award(db, uid, c["points_per_activity"], f"{c['title']}: activity logged")
    done = db.execute("SELECT COUNT(*) FROM activities WHERE user_id=? AND challenge_id=?", (uid, cid)).fetchone()[0]
    msg = f"Activity logged! +{c['points_per_activity']} points ({done}/{c['goal_count']})."
    if done >= c["goal_count"]:
        db.execute("UPDATE user_challenges SET completed_at=? WHERE user_id=? AND challenge_id=?", (now_str(), uid, cid))
        award(db, uid, c["bonus_points"], f"Completed challenge: {c['title']}", ref=f"complete:{cid}")
        msg = f"🎉 Challenge complete! +{c['points_per_activity']} + {c['bonus_points']} bonus points."
    db.commit()
    flash(msg, "success")
    return redirect(url_for("challenges"))


# ----------------------------------------------------------------------------
# Routes: leaderboard / profile / user switch
# ----------------------------------------------------------------------------
@app.route("/leaderboard")
def leaderboard_page():
    board = leaderboard()
    total = sum(b["pts"] for b in board)
    community = {
        "total": total, "goal": COMMUNITY_GOAL_POINTS, "pct": min(100, round(total / COMMUNITY_GOAL_POINTS * 100)),
        "activities": q("SELECT COUNT(*) n FROM activities", one=True)["n"],
        "reports_resolved": q("SELECT COUNT(*) n FROM waste_reports WHERE status='Completed'", one=True)["n"],
        "challenges_done": q("SELECT COUNT(*) n FROM user_challenges WHERE completed_at IS NOT NULL", one=True)["n"],
    }
    return render_template("leaderboard.html", board=board, community=community, levels=LEVELS)


@app.route("/profile", methods=["GET", "POST"])
def profile():
    cu = current_user()
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip()
        flat = request.form.get("flat", "").strip()
        if len(name) < 2:
            flash("Name must be at least 2 characters.", "error")
            return redirect(url_for("profile"))
        if email and ("@" not in email or "." not in email):
            flash("Enter a valid email address.", "error")
            return redirect(url_for("profile"))
        db = get_db()
        db.execute("UPDATE users SET name=?, email=?, flat=? WHERE id=?", (name, email, flat, cu["id"]))
        db.commit()
        flash("Profile updated.", "success")
        return redirect(url_for("profile"))
    history = q("SELECT * FROM points_log WHERE user_id=? ORDER BY created_at DESC, id DESC LIMIT 10", (cu["id"],))
    board = leaderboard()
    me = next(b for b in board if b["id"] == cu["id"])
    return render_template("profile.html", history=history, me=me, members=len(board), levels=LEVELS)


@app.post("/switch")
def switch_user():
    try:
        uid = int(request.form.get("uid", ""))
    except ValueError:
        return redirect(url_for("dashboard"))
    if q("SELECT 1 FROM users WHERE id=?", (uid,), one=True):
        session["uid"] = uid
        flash("Switched user.", "success")
    return redirect(request.referrer or url_for("dashboard"))


write_static_files()
init_db()

if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1")