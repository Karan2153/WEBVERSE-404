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

from functools import wraps

from jinja2 import DictLoader
from werkzeug.security import check_password_hash, generate_password_hash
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
      <form method="post" action="{{ url_for('logout') }}"><button class="btn btn-block btn-ghost" type="submit">🚪 Log out</button></form>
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
          <div><b>{{ cu.name }}</b><small>{{ role_label }}</small></div>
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

{% if water_alert and water_alert.tone in ('warn', 'bad') %}
<div class="card mt" style="border-left:5px solid var(--{{ 'red' if water_alert.tone == 'bad' else 'amber' }})"><b>💧 Water demand alert{% if water_alert.summer %} (summer ahead){% endif %}</b><div class="small muted">{{ water_alert.msg }}</div></div>
{% endif %}

{% if role == 'resident' %}<section class="journey mt">
  <a class="step" href="{{ url_for('waste') }}"><span class="n">🗑️</span><div><b>1. Report</b><small>{{ counts.Pending }} open reports</small></div></a>
  <a class="step" href="{{ url_for('resources') }}"><span class="n">💧</span><div><b>2. Track</b><small>Water &amp; electricity</small></div></a>
  <a class="step" href="{{ url_for('challenges') }}"><span class="n">🏆</span><div><b>3. Participate</b><small>{{ stats.participants }} members joined</small></div></a>
  <a class="step" href="{{ url_for('leaderboard_page') }}"><span class="n">📈</span><div><b>4. Progress</b><small>{{ stats.total_points }} community pts</small></div></a>
</section>{% endif %}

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

<section class="grid {{ 'g-form' if role == 'resident' }} mt">
  {% if role == 'resident' %}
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

  {% endif %}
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
              {% if r.sname %}<br><span class="small muted">by {{ r.sname }}</span>{% endif %}
              {% set al = age_alert(r.created_at, r.status) %}{% if al %}<br><span class="badge b-{{ al.tone }}">⏰ {{ al.label }} · {{ al.hours }}h</span>{% endif %}</td>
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

<section class="grid g3 mt">
  <div class="card kpi"><div class="lab"><span>💧</span>Water stability</div>
    <div class="val" style="font-size:22px">{{ stability.water.label }}</div>
    <div class="foot">{{ stability.water.detail }}</div>
    <span class="badge b-{{ stability.water.tone }}">{{ stability.water.warning }}</span></div>
  <div class="card kpi"><div class="lab"><span>⚡</span>Energy stability</div>
    <div class="val" style="font-size:22px">{{ stability.electricity.label }}</div>
    <div class="foot">{{ stability.electricity.detail }}</div>
    <span class="badge b-{{ stability.electricity.tone }}">{{ stability.electricity.warning }}</span></div>
  <div class="card kpi"><div class="lab"><span>🌱</span>Overall sustainability</div>
    <div class="val" style="font-size:22px">{{ stability.overall }}</div>
    <div class="foot">Based on water and energy target status.</div>
    <span class="badge b-{{ stability.overall_tone }}">Live resource assessment</span></div>
</section>

<section class="grid g3 mt">
  <div class="card kpi"><div class="lab"><span>👤</span>Water per person</div><div class="val">{{ person.water }} <small>L/day</small></div><div class="foot">{{ size }} people · benchmark {{ limits.water }} L/person/day · +{{ rules.efficient_month }} pts when within limit</div></div>
  <div class="card kpi"><div class="lab"><span>👤</span>Electricity per person</div><div class="val">{{ person.electricity }} <small>kWh/day</small></div><div class="foot">benchmark {{ limits.electricity }} kWh/person/day · +{{ rules.efficient_month }} pts when within limit</div></div>
  <div class="card kpi"><div class="lab"><span>☀️</span>Solar recommendation</div>
    {% if solar %}<div class="foot"><b>Your projected use is high.</b> A ~{{ solar_kw }} kW rooftop system could cover much of it. {{ notes[0] }}</div>
    {% else %}<div class="foot">No solar recommendation right now.</div>{% endif %}</div>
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
  <h2>Consumption records &amp; corrections</h2>
  <div class="sub">Edit an existing entry if a meter reading was incorrect. Resource totals, stability and points recalculate automatically.</div>
  <div class="table-wrap"><table>
    <thead><tr><th>Date</th><th>Resource</th><th>Current amount</th><th>Correction status</th><th>Correct value</th></tr></thead>
    <tbody>
    {% for r in recent %}
    <tr>
      <td>{{ r.day }}</td>
      <td>{{ '💧 Water' if r.rtype == 'water' else '⚡ Electricity' }}</td>
      <td>{{ '{:,.1f}'.format(r.value) }} {{ 'L' if r.rtype == 'water' else 'kWh' }}</td>
      <td>{% if r.corrected_at %}<span class="badge b-warn">Corrected</span><br><span class="small muted">{{ r.corrected_at }}</span>{% else %}<span class="muted small">Original record</span>{% endif %}</td>
      <td>
        <form method="post" action="{{ url_for('resources_correct', rid=r.id) }}" class="status-form">
          <input type="number" name="value" min="0.01" max="{{ max_daily[r.rtype] }}" step="0.01" value="{{ r.value }}" required style="width:105px">
          <input type="text" name="note" maxlength="160" placeholder="Reason (optional)" aria-label="Correction reason" style="width:150px">
          <button class="btn btn-sm" type="submit">Correct</button>
        </form>
        {% if r.corrected_at and r.original_value is not none %}<span class="small muted">Previous: {{ '%.1f'|format(r.original_value) }} {{ 'L' if r.rtype == 'water' else 'kWh' }}{% if r.correction_note %} · {{ r.correction_note }}{% endif %}</span>{% endif %}
      </td>
    </tr>
    {% else %}
    <tr><td colspan="5" class="empty">No entries yet.</td></tr>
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
        <li><span>Resource discipline (daily use within target)</span><b>+5 / day</b></li>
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

<div class="card mt"><div class="card-head"><div><h2>🎁 Month-end prizes</h2><div class="sub" style="margin:0">{{ days_left }} days left this month. Top 3 by points earned this month win.</div></div></div>
  {% for m in monthly %}<div class="legend-row"><span>{% if loop.index <= 3 %}{{ prizes[loop.index0] }}{% else %}#{{ loop.index }}{% endif %} · {{ m.name }}</span><b>{{ m.pts }} pts this month</b></div>{% endfor %}</div>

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
      <div style="margin:10px 0"><span class="badge b-{{ cu.role }}">{{ role_label }}</span></div>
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
        <li><span>Update waste status</span><b>Garbage Supervisor</b></li>
        <li><span>Resolve concerns, see insights</span><b>Higher Authority</b></li>
      </ul>
      <div class="small muted" style="margin-top:10px">Log out and pick another role on the start page to see each view.</div>
    </div>
  </div>

  <div style="display:flex;flex-direction:column;gap:18px">
    {% if role == 'resident' %}
    <div class="card">
      <h2>Go green</h2><div class="sub">Register what you have installed and earn bonus points.</div>
      <div style="display:flex;gap:10px;flex-wrap:wrap">
        <form method="post" action="{{ url_for('register_green') }}"><input type="hidden" name="item" value="rwh">
          <button class="btn btn-sm" type="submit" {{ 'disabled' if cu.has_rwh }}>🌧️ {{ 'Rainwater harvesting registered' if cu.has_rwh else 'I have rainwater harvesting (+' ~ rules.rainwater ~ ' pts)' }}</button></form>
        <form method="post" action="{{ url_for('register_green') }}"><input type="hidden" name="item" value="solar">
          <button class="btn btn-sm" type="submit" {{ 'disabled' if cu.has_solar }}>☀️ {{ 'Solar registered' if cu.has_solar else 'I have rooftop solar (+' ~ rules.solar ~ ' pts)' }}</button></form>
      </div>
      {% for n in notes %}<p class="small muted" style="margin-top:10px">💡 {{ n }}</p>{% endfor %}
    </div>
    {% endif %}
    <div class="card">
      <h2>Account details</h2><div class="sub">Update your basic information</div>
      <form method="post" action="{{ url_for('profile') }}">
        <div class="field"><label for="name">Full name</label><input type="text" id="name" name="name" value="{{ cu.name }}" required minlength="2" maxlength="60"></div>
        <div class="row2">
          <div class="field"><label for="email">Email</label><input type="email" id="email" name="email" value="{{ cu.email or '' }}"></div>
          <div class="field"><label for="flat">Flat / Unit</label><input type="text" id="flat" name="flat" value="{{ cu.flat or '' }}" maxlength="30"></div>
        </div>
        <div class="field"><label for="household_size">People in household</label><input type="number" id="household_size" name="household_size" min="1" max="20" value="{{ cu.household_size or 1 }}"></div>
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

NEW_TEMPLATES = {
    'welcome.html': r'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>EcoTrack · Choose your role</title>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap" rel="stylesheet">
<link rel="stylesheet" href="{{ url_for('static', filename='css/style.css') }}">
<style>
.gate{min-height:100vh;display:grid;place-items:center;padding:24px;background:linear-gradient(160deg,var(--g950),var(--g800))}
.gate-box{max-width:920px;width:100%;text-align:center;color:#fff}
.gate-box h1{font-size:36px;margin:8px 0}.gate-box p{opacity:.85;margin-bottom:28px}
.roles{display:grid;grid-template-columns:repeat(3,1fr);gap:18px}
.role{background:#fff;color:var(--text);border-radius:18px;padding:28px 20px;display:block;transition:.2s}
.role:hover{transform:translateY(-6px)}.role .big{font-size:46px}.role h2{margin:10px 0 6px}.role small{color:var(--muted)}
@media(max-width:700px){.roles{grid-template-columns:1fr}}
</style></head><body>
<div class="gate"><div class="gate-box">
  <div style="font-size:50px">🌍</div><h1>EcoTrack</h1>
  <p>Smart Community Sustainability Platform. Choose how you want to continue.</p>
  <div class="roles">
    <a class="role" href="{{ url_for('login', role='resident') }}"><div class="big">🏠</div><h2>Citizen</h2><small>Report issues, track usage, join challenges</small></a>
    <a class="role" href="{{ url_for('login', role='staff') }}"><div class="big">🚛</div><h2>Garbage Supervisor</h2><small>Update and close collection requests</small></a>
    <a class="role" href="{{ url_for('login', role='authority') }}"><div class="big">🏛️</div><h2>Higher Authority</h2><small>Monitor, escalate and plan for the community</small></a>
  </div>
</div></div></body></html>
''',
    'login.html': r'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{{ role_label }} login · EcoTrack</title>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap" rel="stylesheet">
<link rel="stylesheet" href="{{ url_for('static', filename='css/style.css') }}">
<style>.gate{min-height:100vh;display:grid;place-items:center;padding:24px;background:linear-gradient(160deg,var(--g950),var(--g800))}.box{max-width:420px;width:100%}</style>
</head><body>
<div class="toasts">{% with msgs = get_flashed_messages(with_categories=true) %}{% for cat, m in msgs %}
  <div class="toast {{ cat }}"><span>⚠️</span><span>{{ m }}</span><button aria-label="Close">×</button></div>{% endfor %}{% endwith %}</div>
<div class="gate"><div class="box card">
  <a class="small up" href="{{ url_for('welcome') }}">← Choose a different role</a>
  <h2 style="font-size:22px;margin:12px 0 4px">{{ 'Create citizen account' if register else role_label ~ ' login' }}</h2>
  <div class="sub">{{ 'Join Green Valley Society on EcoTrack.' if register else 'Sign in to continue.' }}</div>
  <form method="post" action="{{ url_for('register') if register else url_for('login', role=role) }}">
    {% if register %}
    <div class="field"><label for="name">Full name</label><input type="text" id="name" name="name" required minlength="2"></div>
    <div class="row2">
      <div class="field"><label for="flat">Flat / Unit</label><input type="text" id="flat" name="flat"></div>
      <div class="field"><label for="household_size">People in household</label><input type="number" id="household_size" name="household_size" min="1" max="20" value="3"></div>
    </div>
    {% endif %}
    <div class="field"><label for="email">Email</label><input type="email" id="email" name="email" required></div>
    <div class="field"><label for="password">Password</label><input type="password" id="password" name="password" required minlength="6" style="width:100%;padding:10px 12px;border:1px solid #d7e0da;border-radius:11px;font:inherit"></div>
    <button class="btn btn-block" type="submit">{{ 'Create account' if register else 'Log in' }}</button>
  </form>
  {% if role == 'resident' %}<div class="small muted" style="margin-top:14px;text-align:center">
    {% if register %}Already registered? <a class="up" href="{{ url_for('login', role='resident') }}">Log in</a>
    {% else %}New here? <a class="up" href="{{ url_for('register') }}">Create an account</a>{% endif %}</div>{% endif %}
  {% if demo_email and not register %}<div class="small muted" style="margin-top:14px;background:var(--g50);padding:10px;border-radius:10px">Demo: <b>{{ demo_email }}</b> / <b>eco123</b></div>{% endif %}
</div></div>
<script src="{{ url_for('static', filename='js/app.js') }}"></script></body></html>
''',
    'concerns.html': r'''{% extends "base.html" %}
{% block title %}Concerns{% endblock %}
{% block heading %}Water &amp; Electricity Concerns{% endblock %}
{% block content %}
<section class="grid {{ 'g-form' if role == 'resident' else '' }}">
  {% if role == 'resident' %}
  <div class="card">
    <h2>Raise a concern</h2><div class="sub">Water collection, supply or electricity usage problems. +{{ rules.report_concern }} points.</div>
    <form method="post" action="{{ url_for('concern_new') }}">
      <div class="field"><label for="kind">Type *</label>
        <select name="kind" id="kind" required><option value="">Select…</option>{% for k, label in kinds.items() %}<option value="{{ k }}">{{ label }}</option>{% endfor %}</select></div>
      <div class="field"><label for="subject">Subject *</label><input type="text" name="subject" id="subject" required minlength="3" maxlength="100"></div>
      <div class="field"><label for="description">Details</label><textarea name="description" id="description" maxlength="500"></textarea></div>
      <button class="btn btn-block" type="submit">Submit concern</button>
    </form>
  </div>
  {% endif %}
  <div class="card">
    <h2>{{ 'Your concerns' if role == 'resident' else 'All community concerns' }}</h2>
    <div class="table-wrap"><table>
      <thead><tr><th>#</th><th>Concern</th><th>By</th><th>Status</th>{% if role == 'authority' %}<th>Update</th>{% endif %}</tr></thead>
      <tbody>
      {% for r in rows %}
      <tr><td>{{ r.id }}</td>
        <td><b>{{ '💧' if r.kind == 'water' else '⚡' }} {{ r.subject }}</b><br><span class="small muted">{{ r.description }}</span><br><span class="small muted">{{ r.created_at|fmt_dt }}</span></td>
        <td>{{ r.uname }}<br><span class="small muted">{{ r.uflat }}</span></td>
        <td><span class="badge b-{{ {'Open':'pending','In Progress':'assigned','Resolved':'completed'}[r.status] }}">{{ r.status }}</span>
          {% set al = age_alert(r.created_at, r.status) %}{% if al %}<br><span class="badge b-{{ al.tone }}">⏰ {{ al.label }} · {{ al.hours }}h</span>{% endif %}</td>
        {% if role == 'authority' %}<td><form method="post" action="{{ url_for('concern_status', cid=r.id) }}" class="status-form">
          <select name="status">{% for s in statuses %}<option {{ 'selected' if s == r.status }}>{{ s }}</option>{% endfor %}</select>
          <button class="btn btn-sm" type="submit">Save</button></form></td>{% endif %}
      </tr>
      {% else %}<tr><td colspan="5" class="empty">No concerns yet.</td></tr>{% endfor %}
      </tbody></table></div>
  </div>
</section>
{% endblock %}
''',
    'alerts.html': r'''{% extends "base.html" %}
{% block title %}Alerts{% endblock %}
{% block heading %}Overdue Alerts{% if role == 'authority' %} &amp; Insights{% endif %}{% endblock %}
{% block content %}
<section class="grid g3">
  {% for lim, label in [(24, '24h+ · Delayed'), (48, '48h+ · Escalated'), (72, '72h+ · Critical')] %}
  <div class="card kpi"><div class="lab"><span>⏰</span>{{ label }}</div><div class="val">{{ tiers[lim]|length }}</div><div class="foot">open waste reports</div></div>
  {% endfor %}
</section>
<div class="card mt"><h2>Reports not completed in time</h2><div class="sub">Most critical first</div>
  <div class="table-wrap"><table>
    <thead><tr><th>#</th><th>Report</th><th>Reporter</th><th>Status</th><th>Alert</th></tr></thead><tbody>
    {% for lim in [72, 48, 24] %}{% for r, a in tiers[lim] %}
    <tr><td>{{ r.id }}</td><td><b>{{ r.category }}</b><br><span class="small">📍 {{ r.location }}</span></td><td>{{ r.uname }}</td>
      <td><span class="badge b-{{ r.status|lower }}">{{ r.status }}</span>{% if r.sname %}<br><span class="small muted">{{ r.sname }}</span>{% endif %}</td>
      <td><span class="badge b-{{ a.tone }}">⏰ {{ a.label }} · {{ a.hours }}h</span></td></tr>
    {% endfor %}{% endfor %}
    {% if not (tiers[24] or tiers[48] or tiers[72]) %}<tr><td colspan="5" class="empty">Nothing overdue. 🎉</td></tr>{% endif %}
    </tbody></table></div>
</div>
{% if forecast %}
<section class="grid g2 mt">
  <div class="card"><h2>💧 Water demand outlook</h2><div class="sub">{{ 'Summer ahead: ' if forecast.summer else '' }}simple projection from this month's pace</div>
    <div class="legend-row"><span>Projected this month</span><b>{{ '{:,}'.format(forecast.projected) }} L</b></div>
    <div class="legend-row"><span>Expected next month</span><b>{{ '{:,}'.format(forecast.next_demand) }} L</b></div>
    <div class="legend-row"><span>Community target</span><b>{{ '{:,}'.format(forecast.target) }} L</b></div>
    <span class="badge b-{{ forecast.tone }}">{{ forecast.msg }}</span></div>
  <div class="card"><h2>🌧️ Rainwater harvesting</h2><div class="sub">Households that have registered a system</div>
    <div style="font-size:28px;font-weight:800">{{ rwh.count }} / {{ rwh.total }}</div>
    {% for n in notes %}<p class="small muted" style="margin-top:8px">{{ n }}</p>{% endfor %}</div>
</section>
<div class="card mt"><h2>☀️ Solar recommendations</h2><div class="sub">High electricity users without solar</div>
  <div class="table-wrap"><table>
    <thead><tr><th>Household</th><th>kWh / month</th><th>kWh / person / day</th><th>Suggested system</th></tr></thead><tbody>
    {% for s in solar %}<tr><td>{{ s.name }}<br><span class="small muted">{{ s.flat }}</span></td><td>{{ s.monthly }}</td><td>{{ s.per_person }}</td><td>~{{ s.kw }} kW rooftop</td></tr>
    {% else %}<tr><td colspan="4" class="empty">No large consumers right now.</td></tr>{% endfor %}
    </tbody></table></div></div>
{% endif %}
{% endblock %}
''',
}
TEMPLATES.update(NEW_TEMPLATES)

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
.b-authority{background:#ccfbf1;color:#0f766e}.b-staff{background:#e2e8f0;color:#334155}.b-resident{background:var(--g50);color:var(--g700)}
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
    "report_concern": 5,   # raise a water/electricity concern
    "efficient_month": 15, # per-person usage within limit this month (once per resource)
    "rainwater": 30,       # registered a rainwater harvesting system
    "solar": 40,           # registered a rooftop solar system
    "target_bonus": 25,    # (shown on page) finishing a month under target - informational
}
COMMUNITY_GOAL_POINTS = 2500

# ---- Roles, navigation, suggestion settings (all editable) ----------------
ROLES = {"resident": "Citizen", "staff": "Garbage Supervisor", "authority": "Higher Authority"}
DEMO_PASSWORD = "eco123"   # demo accounts only - change before real use
COLORS = ["#16a34a", "#0ea5e9", "#f59e0b", "#ec4899", "#8b5cf6", "#14b8a6", "#ef4444"]
NAV = {
    "resident": [("dashboard", "Dashboard", "📊"), ("waste", "Waste Management", "🗑️"),
                 ("concerns_page", "Water/Power Concerns", "📢"), ("resources", "Resource Tracker", "⚡"),
                 ("challenges", "Challenges", "🏆"), ("leaderboard_page", "Leaderboard", "🥇"),
                 ("profile", "Profile & Settings", "👤")],
    "staff": [("dashboard", "Dashboard", "📊"), ("waste", "Collection Requests", "🗑️"),
              ("alerts", "Overdue Alerts", "⏰"), ("leaderboard_page", "Leaderboard", "🥇"),
              ("profile", "Profile", "👤")],
    "authority": [("dashboard", "Dashboard", "📊"), ("waste", "Waste Reports", "🗑️"),
                  ("concerns_page", "Concerns", "📢"), ("alerts", "Alerts & Insights", "⏰"),
                  ("leaderboard_page", "Leaderboard", "🥇"), ("profile", "Profile", "👤")],
}
PUBLIC = {"welcome", "login", "register", "static"}
CONCERN_KINDS = {"water": "Water collection / supply", "electricity": "Electricity usage"}
CONCERN_STATUSES = ["Open", "In Progress", "Resolved"]

ALERT_HOURS = [(72, "Critical", "bad"), (48, "Escalated", "warn"), (24, "Delayed", "warn")]
SOLAR_KWH_MONTH = 300              # households above this get a solar recommendation
SOLAR_KWH_PER_KW_MONTH = 120       # ~4 kWh per kW per day
PER_PERSON_LIMIT = {"water": 135, "electricity": 3.0}   # L or kWh per person per day
SUMMER_MONTHS = {3, 4, 5, 6}
SUMMER_FACTOR = 1.15               # assumed summer demand rise (plain arithmetic, no ML)
PRIZES = ["🥇 Home composter kit", "🥈 Tree sapling set", "🥉 Reusable bag set"]
SUBSIDY_NOTES = [
    "Rooftop solar: central and state schemes (e.g. PM Surya Ghar) offer subsidies for residential systems. Check current eligibility with your electricity board.",
    "Rainwater harvesting: many municipal bodies give property-tax rebates or grants. Check with your local civic office.",
]
LEVELS = [(0, "Seedling"), (50, "Sprout"), (150, "Sapling"), (300, "Young Tree"), (500, "Forest Guardian")]

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL, email TEXT,
  role TEXT NOT NULL CHECK(role IN ('resident','staff','authority')),
  flat TEXT, color TEXT DEFAULT '#16a34a',
  password_hash TEXT, household_size INTEGER DEFAULT 3,
  has_rwh INTEGER DEFAULT 0, has_solar INTEGER DEFAULT 0,
  created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS concerns(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL, kind TEXT NOT NULL CHECK(kind IN ('water','electricity')),
  subject TEXT NOT NULL, description TEXT,
  status TEXT NOT NULL DEFAULT 'Open', created_at TEXT NOT NULL);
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
        ("Dr. Neha Kapoor", "neha@greenvalley.in", "authority", "Society Office", "#0f766e"),
    ]
    pw = generate_password_hash(DEMO_PASSWORD)
    db.executemany("INSERT INTO users(name,email,role,flat,color,password_hash,household_size) VALUES(?,?,?,?,?,?,?)",
                   [u + (pw, rnd.randint(2, 5)) for u in users])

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

    for uid, kind, subj, desc, status, ago in [
            (2, "water", "Low pressure in Block A", "No water on 3rd floor 6-9am daily.", "Open", 2),
            (3, "electricity", "Frequent tripping in Block B", "Common-area MCB trips every evening.", "In Progress", 1),
            (5, "water", "Tanker delay", "Tanker arrives late twice a week.", "Open", 0)]:
        created = (datetime.now() - timedelta(days=ago)).strftime("%Y-%m-%d %H:%M")
        db.execute("INSERT INTO concerns(user_id,kind,subject,description,status,created_at) VALUES(?,?,?,?,?,?)",
                   (uid, kind, subj, desc, status, created))


def _upgrade_old_db():
    """A database from the older version has no password column: keep it as a backup and start fresh."""
    if not os.path.exists(DB_PATH):
        return
    con = sqlite3.connect(DB_PATH)
    cols = [r[1] for r in con.execute("PRAGMA table_info(users)")]
    con.close()
    if cols and "password_hash" not in cols:
        backup = DB_PATH + ".old"
        if os.path.exists(backup):
            os.remove(backup)
        os.replace(DB_PATH, backup)
        print("Old database found - saved as", backup, "and created a fresh one.")


def init_db():
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    _upgrade_old_db()
    db = sqlite3.connect(DB_PATH)
    db.row_factory = sqlite3.Row
    db.executescript(SCHEMA)
    # Safe, additive migration for editable consumption records.
    consumption_cols = {row[1] for row in db.execute("PRAGMA table_info(consumption)")}
    for col, declaration in (
        ("original_value", "REAL"),
        ("corrected_at", "TEXT"),
        ("correction_note", "TEXT"),
    ):
        if col not in consumption_cols:
            db.execute(f"ALTER TABLE consumption ADD COLUMN {col} {declaration}")
    if db.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
        seed(db)
        db.commit()
    db.close()


# ----------------------------------------------------------------------------
# Session / templating helpers
# ----------------------------------------------------------------------------
def current_user():
    if "cu" not in g:
        uid = session.get("uid")
        g.cu = q("SELECT * FROM users WHERE id=?", (uid,), one=True) if uid else None
    return g.cu


def is_staff():
    cu = current_user()
    return bool(cu and cu["role"] == "staff")


def roles_required(*roles):
    """Restrict a route to the given roles (403 otherwise)."""
    def deco(fn):
        @wraps(fn)
        def wrapper(*a, **kw):
            if current_user()["role"] not in roles:
                abort(403)
            return fn(*a, **kw)
        return wrapper
    return deco


def user_points(uid):
    return q("SELECT COALESCE(SUM(points),0) s FROM points_log WHERE user_id=?", (uid,), one=True)["s"]


def leaderboard():
    rows = q("""SELECT u.id,u.name,u.role,u.flat,u.color,COALESCE(SUM(p.points),0) pts,
                 (SELECT COUNT(*) FROM user_challenges uc WHERE uc.user_id=u.id AND uc.completed_at IS NOT NULL) done,
                 (SELECT COUNT(*) FROM activities a WHERE a.user_id=u.id) acts,
                 (SELECT COUNT(*) FROM waste_reports w WHERE w.user_id=u.id) reports
                 FROM users u LEFT JOIN points_log p ON p.user_id=u.id
                 WHERE u.role='resident'
                 GROUP BY u.id ORDER BY pts DESC, u.name""")
    out = []
    for i, r in enumerate(rows, start=1):
        d = dict(r)
        d["rank"] = i
        d["level"] = level_info(d["pts"])["name"]
        out.append(d)
    return out


@app.before_request
def require_login():
    if request.endpoint in PUBLIC or request.endpoint is None:
        return None
    if not current_user():
        session.clear()
        return redirect(url_for("welcome"))
    return None


@app.context_processor
def inject_globals():
    cu = current_user()
    if not cu:
        return {"cu": None, "roles": ROLES}
    pts = user_points(cu["id"])
    return {
        "cu": cu, "cu_pts": pts, "cu_level": level_info(pts), "staff": cu["role"] == "staff",
        "role": cu["role"], "role_label": ROLES[cu["role"]], "nav": NAV[cu["role"]],
        "today_label": date.today().strftime("%A, %d %B %Y"),
        "rules": POINT_RULES, "endpoint": request.endpoint,
    }


def age_alert(created_at, status):
    """24/48/72-hour escalation for anything not yet completed/resolved."""
    if status in ("Completed", "Resolved"):
        return None
    try:
        hrs = (datetime.now() - datetime.strptime(created_at[:16], "%Y-%m-%d %H:%M")).total_seconds() / 3600
    except (ValueError, TypeError):
        return None
    for limit, label, tone in ALERT_HOURS:
        if hrs >= limit:
            return {"label": label, "tone": tone, "hours": int(hrs), "limit": limit}
    return None


app.jinja_env.globals["age_alert"] = age_alert


def award_efficiency(db, uid, rtype):
    """Per-person points: once a month, if the per-person daily average is within the limit."""
    u = db.execute("SELECT household_size FROM users WHERE id=?", (uid,)).fetchone()
    first = date.today().replace(day=1).isoformat()
    r = db.execute("SELECT AVG(value) a, COUNT(*) n FROM consumption WHERE user_id=? AND rtype=? AND day>=?",
                   (uid, rtype, first)).fetchone()
    if r["n"] >= 7 and r["a"] / max(1, u["household_size"] or 1) <= PER_PERSON_LIMIT[rtype]:
        return award(db, uid, POINT_RULES["efficient_month"], f"Per-person {rtype} use within limit",
                     ref=f"eff:{rtype}:{date.today():%Y-%m}")
    return False


def monthly_board():
    first = date.today().replace(day=1).strftime("%Y-%m-%d")
    return q("""SELECT u.id,u.name,u.color,COALESCE(SUM(p.points),0) pts FROM users u
                LEFT JOIN points_log p ON p.user_id=u.id AND p.created_at>=?
                WHERE u.role='resident' GROUP BY u.id ORDER BY pts DESC, u.name LIMIT 5""", (first,))


def solar_candidates():
    since = (date.today() - timedelta(days=30)).isoformat()
    rows = q("""SELECT u.id,u.name,u.flat,u.household_size,SUM(c.value) kwh,COUNT(*) n FROM users u
                JOIN consumption c ON c.user_id=u.id AND c.rtype='electricity' AND c.day>=?
                WHERE u.role='resident' AND u.has_solar=0 GROUP BY u.id""", (since,))
    out = []
    for r in rows:
        monthly = r["kwh"] / r["n"] * 30
        if monthly >= SOLAR_KWH_MONTH:
            out.append({"name": r["name"], "flat": r["flat"], "monthly": round(monthly),
                        "per_person": round(monthly / 30 / max(1, r["household_size"] or 1), 1),
                        "kw": max(1, round(monthly / SOLAR_KWH_PER_KW_MONTH))})
    return sorted(out, key=lambda x: -x["monthly"])


def water_forecast():
    """Simple projection (month-to-date pace x summer factor). No sensors or ML."""
    proj = tgt = 0
    for u in q("SELECT id FROM users WHERE role='resident'"):
        v = resource_view(u["id"], "water")
        proj += v["projected"]
        tgt += v["target"] or 0
    nxt = (date.today().replace(day=28) + timedelta(days=4)).month
    summer = nxt in SUMMER_MONTHS
    demand = round(proj * (SUMMER_FACTOR if summer else 1.0))
    if not tgt:
        tone, msg = "muted", "Residents have not set water targets yet."
    elif demand > tgt * 1.10:
        tone = "bad"
        msg = (f"Next month's demand may exceed the community target by {round((demand / tgt - 1) * 100)}%. "
               "Plan tanker/storage cover and ask residents to cut use.")
    elif demand > tgt:
        tone, msg = "warn", "Next month's demand may slightly exceed the community target. Start conservation reminders."
    else:
        tone, msg = "good", "Water demand is expected to stay within the community target."
    return {"projected": round(proj), "target": round(tgt), "next_demand": demand, "summer": summer,
            "tone": tone, "msg": msg}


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
    if not current_user():
        return redirect(url_for("welcome"))
    return render_template("error.html", code=403, msg="Your role does not have access to that page."), 403


@app.errorhandler(404)
def not_found(_e):
    if not current_user():
        return redirect(url_for("welcome"))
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
@app.route("/dashboard")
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
                           members=len(board), water_alert=water_forecast())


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
@roles_required("resident")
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
@roles_required("staff")
def waste_status(rid):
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


def resource_stability(data):
    """Simple target-based indicators; recalculated from current consumption totals."""
    result = {}
    for rtype in ("water", "electricity"):
        d = data[rtype]
        if not d["target"]:
            result[rtype] = {"label": "No target", "detail": "Set a monthly target to assess stability.",
                             "tone": "muted", "warning": "Target needed"}
        else:
            result[rtype] = {
                "label": "Stable" if d["tone"] == "good" else ("Watch" if d["tone"] == "warn" else "At risk"),
                "detail": f"{d['pct_used']:.1f}% of monthly target used; projected {d['projected']:,.1f} {d['unit']}.",
                "tone": d["tone"],
                "warning": "Within target pace" if d["tone"] == "good" else
                           ("Usage slightly exceeds target pace" if d["tone"] == "warn" else "Usage exceeds target pace")
            }
    tones = [result["water"]["tone"], result["electricity"]["tone"]]
    if "bad" in tones:
        overall, overall_tone = "Needs attention", "bad"
    elif "warn" in tones:
        overall, overall_tone = "Moderate", "warn"
    elif all(t == "good" for t in tones):
        overall, overall_tone = "Good", "good"
    else:
        overall, overall_tone = "Not assessed", "muted"
    result["overall"], result["overall_tone"] = overall, overall_tone
    return result


def sync_resource_challenge_points(db, uid, rtype, day_text):
    """Fair rule: +5 resource-discipline points when that day's use is within daily target; otherwise 0."""
    row = db.execute("SELECT value FROM consumption WHERE user_id=? AND rtype=? AND day=?",
                     (uid, rtype, day_text)).fetchone()
    target = db.execute("SELECT monthly_target FROM targets WHERE user_id=? AND rtype=?",
                        (uid, rtype)).fetchone()
    ref = f"resource-challenge:{rtype}:{day_text}"
    if not row or not target:
        db.execute("DELETE FROM points_log WHERE user_id=? AND ref=?", (uid, ref))
        return
    year, month = map(int, day_text[:7].split("-"))
    days = calendar.monthrange(year, month)[1]
    eligible = float(row["value"]) <= float(target["monthly_target"]) / days
    points = 5 if eligible else 0
    existing = db.execute("SELECT id FROM points_log WHERE user_id=? AND ref=?", (uid, ref)).fetchone()
    reason = (f"Resource discipline challenge: {rtype} within daily target" if eligible else
              f"Resource discipline challenge: {rtype} above daily target (recalculated)")
    if existing:
        db.execute("UPDATE points_log SET points=?, reason=? WHERE id=?", (points, reason, existing["id"]))
    else:
        db.execute("INSERT INTO points_log(user_id,points,reason,ref,created_at) VALUES(?,?,?,?,?)",
                   (uid, points, reason, ref, now_str()))


def sync_efficiency_points(db, uid, rtype, day_text):
    """Re-evaluate the 15-point monthly efficiency bonus after a correction."""
    year, month = map(int, day_text[:7].split("-"))
    first = date(year, month, 1).isoformat()
    next_month = (date(year + (month == 12), 1 if month == 12 else month + 1, 1)).isoformat()
    stats = db.execute(
        "SELECT AVG(value) avg_value, COUNT(*) n FROM consumption WHERE user_id=? AND rtype=? AND day>=? AND day<?",
        (uid, rtype, first, next_month)).fetchone()
    household = db.execute("SELECT household_size FROM users WHERE id=?", (uid,)).fetchone()
    ref = f"eff:{rtype}:{year:04d}-{month:02d}"
    eligible = stats["n"] >= 7 and stats["avg_value"] / max(1, household["household_size"] or 1) <= PER_PERSON_LIMIT[rtype]
    existing = db.execute("SELECT id FROM points_log WHERE user_id=? AND ref=?", (uid, ref)).fetchone()
    if eligible:
        if existing:
            db.execute("UPDATE points_log SET points=?, reason=? WHERE id=?",
                       (POINT_RULES["efficient_month"], f"Per-person {rtype} use within limit (recalculated)", existing["id"]))
        else:
            award(db, uid, POINT_RULES["efficient_month"], f"Per-person {rtype} use within limit",
                  ref=ref, when=f"{year:04d}-{month:02d}-28 12:00")
    elif existing:
        db.execute("UPDATE points_log SET points=0, reason=? WHERE id=?",
                   (f"Per-person {rtype} efficiency bonus removed after correction", existing["id"]))


# ----------------------------------------------------------------------------
# Routes: resources
# ----------------------------------------------------------------------------
@app.route("/resources")
@roles_required("resident")
def resources():
    uid = current_user()["id"]
    data = {"water": resource_view(uid, "water"), "electricity": resource_view(uid, "electricity")}
    recent = q("SELECT * FROM consumption WHERE user_id=? ORDER BY day DESC, rtype LIMIT 10", (uid,))
    stability = resource_stability(data)
    cu = current_user()
    size = max(1, cu["household_size"] or 1)
    person = {rt: round(data[rt]["avg_daily"] / size, 1) for rt in data}
    proj = data["electricity"]["projected"]
    solar = (not cu["has_solar"]) and proj >= SOLAR_KWH_MONTH
    solar_kw = max(1, round(proj / SOLAR_KWH_PER_KW_MONTH))
    return render_template("resources.html", data=data, recent=recent, today_iso=date.today().isoformat(),
                           min_iso=(date.today() - timedelta(days=60)).isoformat(),
                           tab=request.args.get("tab", "water"), person=person, size=size,
                           limits=PER_PERSON_LIMIT, solar=solar, solar_kw=solar_kw, notes=SUBSIDY_NOTES, stability=stability, max_daily=MAX_DAILY)


@app.post("/resources/add")
@roles_required("resident")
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
    sync_resource_challenge_points(db, uid, rtype, d.isoformat())
    sync_efficiency_points(db, uid, rtype, d.isoformat())
    db.commit()
    return redirect(url_for("resources", tab=tab))


@app.post("/resources/<int:rid>/correct")
@roles_required("resident")
def resources_correct(rid):
    uid = current_user()["id"]
    db = get_db()
    record = db.execute("SELECT * FROM consumption WHERE id=? AND user_id=?", (rid, uid)).fetchone()
    if not record:
        abort(404)
    try:
        value = float(request.form.get("value", ""))
    except (TypeError, ValueError):
        flash("Enter a valid corrected amount.", "error")
        return redirect(url_for("resources"))
    rtype, day_text = record["rtype"], record["day"]
    if value <= 0 or value > MAX_DAILY[rtype]:
        flash("Corrected amount must be a realistic positive value.", "error")
        return redirect(url_for("resources", tab=rtype))
    if abs(value - float(record["value"])) < 0.000001:
        flash("The corrected amount is unchanged; no update was needed.", "info")
        return redirect(url_for("resources", tab=rtype))
    note = request.form.get("note", "").strip()[:160]
    old_value = float(record["value"])
    original_value = record["original_value"] if record["original_value"] is not None else old_value
    db.execute("""UPDATE consumption
                  SET original_value=?, value=?, corrected_at=?, correction_note=?
                  WHERE id=? AND user_id=?""",
               (original_value, value, now_str(), note, rid, uid))
    sync_resource_challenge_points(db, uid, rtype, day_text)
    sync_efficiency_points(db, uid, rtype, day_text)
    db.commit()
    flash(f"Record corrected: {old_value:g} → {value:g} {UNITS[rtype]}. Totals, target progress, challenge points and rankings have been recalculated.",
          "success")
    return redirect(url_for("resources", tab=rtype))


@app.post("/resources/target")
@roles_required("resident")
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
        year_month = date.today().strftime("%Y-%m")
        usage_days = db.execute("SELECT day FROM consumption WHERE user_id=? AND rtype=? AND substr(day,1,7)=?",
                                (uid, rtype, year_month)).fetchall()
        for usage_day in usage_days:
            sync_resource_challenge_points(db, uid, rtype, usage_day["day"])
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
@roles_required("resident")
def challenges():
    uid = current_user()["id"]
    items = challenges_for(uid)
    history = q("""SELECT a.day, a.note, a.points, c.title, c.icon FROM activities a JOIN challenges c ON c.id=a.challenge_id
                   WHERE a.user_id=? ORDER BY a.day DESC, a.id DESC LIMIT 8""", (uid,))
    summary = {"joined": sum(1 for i in items if i["joined"]), "completed": sum(1 for i in items if i["completed"]),
               "activities": q("SELECT COUNT(*) n FROM activities WHERE user_id=?", (uid,), one=True)["n"]}
    return render_template("challenges.html", items=items, history=history, summary=summary)


@app.post("/challenges/<int:cid>/join")
@roles_required("resident")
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
@roles_required("resident")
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
    today = date.today()
    days_left = calendar.monthrange(today.year, today.month)[1] - today.day
    return render_template("leaderboard.html", board=board, community=community, levels=LEVELS,
                           monthly=monthly_board(), prizes=PRIZES, days_left=days_left)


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
        try:
            size = max(1, min(20, int(request.form.get("household_size") or 1)))
        except ValueError:
            size = cu["household_size"]
        db.execute("UPDATE users SET name=?, email=?, flat=?, household_size=? WHERE id=?",
                   (name, email, flat, size, cu["id"]))
        db.commit()
        flash("Profile updated.", "success")
        return redirect(url_for("profile"))
    history = q("SELECT * FROM points_log WHERE user_id=? ORDER BY created_at DESC, id DESC LIMIT 10", (cu["id"],))
    board = leaderboard()
    me = next((b for b in board if b["id"] == cu["id"]), {"pts": user_points(cu["id"]), "rank": "–"})
    return render_template("profile.html", history=history, me=me, members=len(board), levels=LEVELS,
                           notes=SUBSIDY_NOTES)


# ----------------------------------------------------------------------------
# Routes: role chooser, login, register, logout
# ----------------------------------------------------------------------------
@app.route("/")
def welcome():
    if session.get("uid") and current_user():
        return redirect(url_for("dashboard"))
    return render_template("welcome.html")


@app.route("/login/<role>", methods=["GET", "POST"])
def login(role):
    if role not in ROLES:
        abort(404)
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        u = q("SELECT * FROM users WHERE lower(email)=? AND role=?", (email, role), one=True)
        if u and u["password_hash"] and check_password_hash(u["password_hash"], request.form.get("password", "")):
            session.clear()
            session["uid"] = u["id"]
            return redirect(url_for("dashboard"))
        flash("Invalid email or password for this role.", "error")
    demo = q("SELECT email FROM users WHERE role=? ORDER BY id LIMIT 1", (role,), one=True)
    return render_template("login.html", role=role, role_label=ROLES[role],
                           demo_email=demo["email"] if demo else "", register=False)


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        f = request.form
        name, email, pw = f.get("name", "").strip(), f.get("email", "").strip().lower(), f.get("password", "")
        try:
            size = max(1, min(20, int(f.get("household_size", "3"))))
        except ValueError:
            size = 3
        if len(name) < 2 or "@" not in email or len(pw) < 6:
            flash("Enter your name, a valid email and a password of 6+ characters.", "error")
        elif q("SELECT 1 FROM users WHERE lower(email)=?", (email,), one=True):
            flash("That email is already registered.", "error")
        else:
            db = get_db()
            cur = db.execute("INSERT INTO users(name,email,role,flat,color,password_hash,household_size) "
                             "VALUES(?,?,'resident',?,?,?,?)",
                             (name, email, f.get("flat", "").strip(), random.choice(COLORS),
                              generate_password_hash(pw), size))
            db.commit()
            session.clear()
            session["uid"] = cur.lastrowid
            return redirect(url_for("dashboard"))
    return render_template("login.html", role="resident", role_label="Citizen", demo_email="", register=True)


@app.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("welcome"))


# ----------------------------------------------------------------------------
# Routes: water / electricity concerns
# ----------------------------------------------------------------------------
@app.route("/concerns")
@roles_required("resident", "authority")
def concerns_page():
    cu = current_user()
    base = "SELECT c.*, u.name uname, u.flat uflat FROM concerns c JOIN users u ON u.id=c.user_id"
    if cu["role"] == "resident":
        rows = q(base + " WHERE c.user_id=? ORDER BY c.created_at DESC, c.id DESC", (cu["id"],))
    else:
        rows = q(base + " ORDER BY c.created_at DESC, c.id DESC")
    return render_template("concerns.html", rows=rows, kinds=CONCERN_KINDS, statuses=CONCERN_STATUSES)


@app.post("/concerns/new")
@roles_required("resident")
def concern_new():
    kind = request.form.get("kind", "")
    subject = request.form.get("subject", "").strip()[:100]
    desc = request.form.get("description", "").strip()[:500]
    if kind not in CONCERN_KINDS or len(subject) < 3:
        flash("Choose a type and enter a short subject.", "error")
        return redirect(url_for("concerns_page"))
    db = get_db()
    uid = current_user()["id"]
    cur = db.execute("INSERT INTO concerns(user_id,kind,subject,description,created_at) VALUES(?,?,?,?,?)",
                     (uid, kind, subject, desc, now_str()))
    award(db, uid, POINT_RULES["report_concern"], f"Raised {kind} concern", ref=f"concern:{cur.lastrowid}")
    db.commit()
    flash(f"Concern submitted. +{POINT_RULES['report_concern']} points.", "success")
    return redirect(url_for("concerns_page"))


@app.post("/concerns/<int:cid>/status")
@roles_required("authority")
def concern_status(cid):
    status = request.form.get("status")
    if status not in CONCERN_STATUSES:
        abort(400)
    db = get_db()
    db.execute("UPDATE concerns SET status=? WHERE id=?", (status, cid))
    db.commit()
    flash(f"Concern #{cid} marked {status}.", "success")
    return redirect(url_for("concerns_page"))


# ----------------------------------------------------------------------------
# Routes: 24/48/72h alerts + authority insights, green installs
# ----------------------------------------------------------------------------
@app.route("/alerts")
@roles_required("staff", "authority")
def alerts():
    rows = q("""SELECT w.*, u.name uname, s.name sname FROM waste_reports w JOIN users u ON u.id=w.user_id
                LEFT JOIN users s ON s.id=w.assigned_to WHERE w.status!='Completed' ORDER BY w.created_at""")
    tiers = {72: [], 48: [], 24: []}
    for r in rows:
        a = age_alert(r["created_at"], r["status"])
        if a:
            tiers[a["limit"]].append((r, a))
    extra = {}
    if current_user()["role"] == "authority":
        extra = {"forecast": water_forecast(), "solar": solar_candidates(),
                 "rwh": {"count": q("SELECT COUNT(*) n FROM users WHERE role='resident' AND has_rwh=1", one=True)["n"],
                         "total": q("SELECT COUNT(*) n FROM users WHERE role='resident'", one=True)["n"]},
                 "notes": SUBSIDY_NOTES}
    return render_template("alerts.html", tiers=tiers, **extra)


@app.post("/profile/green")
@roles_required("resident")
def register_green():
    item = request.form.get("item")
    if item == "rwh":
        col, pts, label = "has_rwh", POINT_RULES["rainwater"], "rainwater harvesting"
    elif item == "solar":
        col, pts, label = "has_solar", POINT_RULES["solar"], "rooftop solar"
    else:
        abort(400)
    db = get_db()
    uid = current_user()["id"]
    db.execute(f"UPDATE users SET {col}=1 WHERE id=?", (uid,))
    if award(db, uid, pts, f"Installed {label}", ref=f"green:{item}"):
        flash(f"Thanks for going green with {label}! +{pts} points.", "success")
    db.commit()
    return redirect(url_for("profile"))


write_static_files()
init_db()

if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1")
