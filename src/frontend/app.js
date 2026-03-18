/**
 * MoonLIT Arc - Frontend Application
 * Single-page router with live API data.
 */

const API_BASE = '/api/v1';

/* ---- State ---- */
const state = {
  authenticated: false,
  currentPage: 'dashboard',
  token: localStorage.getItem('moonlit_token') || null,
};

/* ---- API Helper ---- */
async function api(path, options = {}) {
  const headers = { 'Content-Type': 'application/json', ...options.headers };
  if (state.token) headers['Authorization'] = `Bearer ${state.token}`;
  const resp = await fetch(`${API_BASE}${path}`, { ...options, headers });
  if (resp.status === 401) {
    state.token = null;
    state.authenticated = false;
    localStorage.removeItem('moonlit_token');
    showLogin();
    throw new Error('Session expired');
  }
  if (!resp.ok) {
    const err = await resp.json().catch(() => ({ detail: 'Request failed' }));
    throw new Error(err.detail || `HTTP ${resp.status}`);
  }
  if (resp.status === 204) return null;
  return resp.json();
}

/* ---- Auth ---- */
function showLogin() {
  document.getElementById('login-page').style.display = 'grid';
  document.getElementById('app-shell').style.display = 'none';
  if (document.getElementById('login-container')) {
    document.getElementById('login-container').style.display = 'block';
    document.getElementById('register-container').style.display = 'none';
  }
  document.title = 'MoonLIT Arc - Sign In';
}

function toggleAuthView(e) {
  if (e) e.preventDefault();
  const login = document.getElementById('login-container');
  const reg = document.getElementById('register-container');
  
  if (login.style.display !== 'none') {
    login.style.display = 'none';
    reg.style.display = 'block';
    document.title = 'MoonLIT Arc - Sign Up';
  } else {
    login.style.display = 'block';
    reg.style.display = 'none';
    document.title = 'MoonLIT Arc - Sign In';
  }
}

function showApp() {
  document.getElementById('login-page').style.display = 'none';
  document.getElementById('app-shell').style.display = 'grid';
}

document.getElementById('login-form').addEventListener('submit', async (e) => {
  e.preventDefault();
  const email = document.getElementById('login-email').value;
  const password = document.getElementById('login-password').value;
  const btn = e.target.querySelector('button[type="submit"]');
  const errEl = document.getElementById('login-error');

  btn.disabled = true;
  btn.textContent = 'Signing in...';
  if (errEl) errEl.textContent = '';

  try {
    const resp = await fetch(`${API_BASE}/auth/login`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email, password }),
    });
    if (!resp.ok) {
      const err = await resp.json().catch(() => ({}));
      throw new Error(err.detail || 'Invalid credentials');
    }
    const data = await resp.json();
    state.token = data.access_token;
    localStorage.setItem('moonlit_token', data.access_token);
    state.authenticated = true;
    showApp();
    navigate('dashboard');
  } catch (err) {
    if (errEl) errEl.textContent = err.message;
  } finally {
    btn.disabled = false;
    btn.textContent = 'Sign In';
  }
});

document.getElementById('register-form')?.addEventListener('submit', async (e) => {
  e.preventDefault();
  const fullName = document.getElementById('reg-name').value;
  const bizName = document.getElementById('reg-biz').value;
  const bizType = document.getElementById('reg-type').value;
  const email = document.getElementById('reg-email').value;
  const password = document.getElementById('reg-password').value;
  const btn = e.target.querySelector('button[type="submit"]');
  const errEl = document.getElementById('register-error');

  btn.disabled = true;
  btn.textContent = 'Signing up...';
  if (errEl) errEl.textContent = '';

  try {
    const resp = await fetch(`${API_BASE}/auth/register`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ 
        full_name: fullName,
        business_name: bizName,
        business_type: bizType,
        email, 
        password 
      }),
    });
    if (!resp.ok) {
      const err = await resp.json().catch(() => ({}));
      throw new Error(err.detail || 'Registration failed. Please check your inputs.');
    }
    const data = await resp.json();
    state.token = data.access_token;
    localStorage.setItem('moonlit_token', data.access_token);
    state.authenticated = true;
    showApp();
    navigate('dashboard');
  } catch (err) {
    if (errEl) errEl.textContent = err.message;
  } finally {
    btn.disabled = false;
    btn.textContent = 'Sign Up';
  }
});

document.getElementById('btn-logout').addEventListener('click', () => {
  state.token = null;
  state.authenticated = false;
  localStorage.removeItem('moonlit_token');
  showLogin();
});

/* ---- Router ---- */
function navigate(page) {
  state.currentPage = page;
  window.location.hash = page;

  document.querySelectorAll('.sidebar-nav a').forEach((a) => {
    a.classList.toggle('active', a.dataset.page === page);
  });

  const main = document.getElementById('main-content');
  const renderers = {
    dashboard: renderDashboard,
    leads: renderLeads,
    calls: renderCalls,
    reviews: renderReviews,
    settings: renderSettings,
    billing: renderBilling,
  };

  const titles = {
    dashboard: 'Dashboard',
    leads: 'Leads',
    calls: 'Voice Calls',
    reviews: 'Reviews',
    settings: 'Settings',
    billing: 'Billing',
  };

  document.title = `MoonLIT Arc - ${titles[page] || 'Dashboard'}`;
  main.innerHTML = '<div style="display:flex;align-items:center;justify-content:center;height:200px;color:var(--text-secondary);">Loading...</div>';
  (renderers[page] || renderDashboard)(main);
}

document.querySelectorAll('.sidebar-nav a').forEach((a) => {
  a.addEventListener('click', (e) => {
    e.preventDefault();
    navigate(a.dataset.page);
  });
});

window.addEventListener('hashchange', () => {
  const page = window.location.hash.slice(1) || 'dashboard';
  if (page !== state.currentPage) navigate(page);
});

/* ---- Helpers ---- */
function el(tag, attrs, ...children) {
  const e = document.createElement(tag);
  if (attrs) Object.entries(attrs).forEach(([k, v]) => {
    if (k === 'className') e.className = v;
    else if (k === 'innerHTML') e.innerHTML = v;
    else if (k.startsWith('on')) e.addEventListener(k.slice(2).toLowerCase(), v);
    else e.setAttribute(k, v);
  });
  children.flat().forEach((c) => {
    if (typeof c === 'string') e.appendChild(document.createTextNode(c));
    else if (c) e.appendChild(c);
  });
  return e;
}

function badge(text, type) {
  return el('span', { className: `badge badge-${type}` }, text);
}

function stars(rating) {
  let html = '';
  for (let i = 1; i <= 5; i++) {
    html += `<span class="star ${i <= rating ? 'filled' : ''}">&#9733;</span>`;
  }
  return el('span', { className: 'stars', innerHTML: html });
}

function formatDate(dateStr) {
  if (!dateStr) return '--';
  const d = new Date(dateStr);
  return d.toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' });
}

function formatTime(dateStr) {
  if (!dateStr) return '--';
  const d = new Date(dateStr);
  return d.toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' });
}

function showError(container, message) {
  container.innerHTML = '';
  container.appendChild(
    el('div', { style: 'padding:40px;text-align:center;color:var(--text-secondary);' },
      el('p', { style: 'font-size:1rem;margin-bottom:12px;' }, message),
      el('button', { className: 'btn btn-secondary', onClick: () => navigate(state.currentPage) }, 'Retry'),
    )
  );
}

/* ================================================================
   PAGE RENDERERS — All async, fetching from real API
   ================================================================ */

/* ---- Dashboard ---- */
async function renderDashboard(container) {
  try {
    const stats = await api('/dashboard/stats');
    container.innerHTML = '';

    const metricsGrid = el('div', { className: 'metric-grid' },
      metricCard('Total Leads', (stats.total_leads || 0).toLocaleString(), stats.leads_change ? `+${stats.leads_change}%` : null, 'positive'),
      metricCard('Bookings', (stats.total_bookings || 0).toString(), null),
      metricCard('Voice Calls', (stats.total_calls || 0).toString(), null),
      metricCard('Avg Rating', (stats.avg_rating || 0).toFixed(1), null),
    );

    const chartsRow = el('div', { className: 'charts-row' },
      el('div', { className: 'card' },
        el('div', { className: 'chart-header' }, 'Leads and Bookings Trend'),
        el('div', { className: 'chart-container', id: 'chart-trend' }),
      ),
      el('div', { className: 'card' },
        el('div', { className: 'chart-header' }, 'Lead Sources'),
        el('div', { className: 'chart-container', id: 'chart-sources' }),
      ),
    );

    // Recent activity
    let recentLeads = [];
    try { recentLeads = await api('/dashboard/recent-leads'); } catch { /* empty */ }

    const activityCard = el('div', { className: 'card' },
      el('div', { className: 'chart-header' }, 'Recent Activity'),
      buildActivityTable(recentLeads),
    );

    container.append(
      el('div', { className: 'page-header' }, el('h2', null, 'Dashboard')),
      metricsGrid,
      chartsRow,
      activityCard,
    );

    setTimeout(() => {
      drawLineChart('chart-trend');
      drawDonutChart('chart-sources');
    }, 50);

  } catch (err) {
    showError(container, `Failed to load dashboard: ${err.message}`);
  }
}

function metricCard(label, value, change, changeType) {
  const card = el('div', { className: 'metric-card' },
    el('div', { className: 'metric-card-label' }, label),
    el('div', { className: 'metric-card-value' }, value),
  );
  if (change) {
    card.appendChild(el('div', { className: `metric-card-change ${changeType || ''}` }, change));
  }
  return card;
}

function buildActivityTable(leads) {
  const statusMap = { booked: 'green', contacted: 'blue', new: 'gray', booking_sent: 'yellow', closed: 'red' };
  const table = el('table', { className: 'data-table' });
  table.innerHTML = `
    <thead><tr>
      <th>Time</th><th>Source</th><th>Customer</th><th>Status</th><th>Action</th>
    </tr></thead>`;
  const tbody = el('tbody');

  if (leads.length === 0) {
    const tr = el('tr', null,
      el('td', { colspan: '5', style: 'text-align:center;color:var(--text-muted);padding:24px;' }, 'No recent activity'),
    );
    tbody.appendChild(tr);
  }

  leads.forEach((l) => {
    const tr = el('tr', null,
      el('td', null, formatTime(l.created_at)),
      el('td', null, (l.source || '--').replace('_', ' ')),
      el('td', null, l.customer_name || 'Unknown'),
      el('td', null, badge(l.status || 'new', statusMap[l.status] || 'gray')),
      el('td', null, el('button', { className: 'btn btn-ghost btn-sm' }, 'View')),
    );
    tbody.appendChild(tr);
  });
  table.appendChild(tbody);
  return table;
}

/* ---- Leads ---- */
async function renderLeads(container) {
  try {
    const data = await api('/leads?per_page=20');
    container.innerHTML = '';

    const header = el('div', { className: 'page-header' },
      el('h2', null, 'Leads'),
      el('button', { className: 'btn btn-primary', onClick: () => openNewLeadForm(container) }, '+ New Lead'),
    );

    const filterBar = el('div', { className: 'filter-bar' },
      buildSelect('status-filter', ['All Status', 'new', 'contacted', 'booking_sent', 'booked', 'closed']),
      buildSelect('source-filter', ['All Sources', 'voice_call', 'sms', 'whatsapp', 'web', 'manual']),
      el('input', { className: 'form-input', type: 'text', placeholder: 'Search leads...', style: 'margin-left:auto;width:240px;', id: 'lead-search' }),
    );

    // Attach filter handlers
    setTimeout(() => {
      const statusEl = document.getElementById('status-filter');
      const sourceEl = document.getElementById('source-filter');
      const searchEl = document.getElementById('lead-search');
      if (statusEl) statusEl.addEventListener('change', () => reloadLeads(container));
      if (sourceEl) sourceEl.addEventListener('change', () => reloadLeads(container));
      if (searchEl) {
        let timeout;
        searchEl.addEventListener('input', () => {
          clearTimeout(timeout);
          timeout = setTimeout(() => reloadLeads(container), 400);
        });
      }
    }, 50);

    const statusMap = { booked: 'green', contacted: 'blue', booking_sent: 'yellow', new: 'gray', closed: 'red' };
    const table = el('table', { className: 'data-table' });
    table.innerHTML = '<thead><tr><th>Customer</th><th>Source</th><th>Service</th><th>Status</th><th>Date</th><th>Actions</th></tr></thead>';
    const tbody = el('tbody');

    if (data.items.length === 0) {
      tbody.appendChild(el('tr', null,
        el('td', { colspan: '6', style: 'text-align:center;color:var(--text-muted);padding:24px;' }, 'No leads found'),
      ));
    }

    data.items.forEach((l) => {
      const tr = el('tr', null,
        el('td', null,
          el('div', null,
            el('div', { style: 'font-weight:500;' }, l.customer_name || 'Unknown'),
            el('div', { style: 'font-size:0.75rem;color:var(--text-muted);' }, l.customer_phone || ''),
          ),
        ),
        el('td', null, (l.source || '--').replace('_', ' ')),
        el('td', null, l.service_requested || '--'),
        el('td', null, badge(l.status || 'new', statusMap[l.status] || 'gray')),
        el('td', null, formatDate(l.created_at)),
        el('td', null, el('button', { className: 'btn btn-ghost btn-sm' }, 'View')),
      );
      tbody.appendChild(tr);
    });
    table.appendChild(tbody);

    const totalPages = data.pages || 1;
    const currentPage = data.page || 1;
    const pagination = el('div', { className: 'pagination' },
      el('span', null, `Showing ${data.items.length} of ${data.total} leads`),
      el('div', { className: 'pagination-pages' },
        ...Array.from({ length: Math.min(totalPages, 5) }, (_, i) =>
          el('button', {
            className: i + 1 === currentPage ? 'active' : '',
            onClick: () => loadLeadsPage(container, i + 1),
          }, (i + 1).toString())
        ),
      ),
    );

    const card = el('div', { className: 'card' }, table, pagination);
    container.append(header, filterBar, card);

  } catch (err) {
    showError(container, `Failed to load leads: ${err.message}`);
  }
}

async function loadLeadsPage(container, page) {
  const status = document.getElementById('status-filter')?.value;
  const source = document.getElementById('source-filter')?.value;
  const search = document.getElementById('lead-search')?.value;
  let query = `?page=${page}&per_page=20`;
  if (status && status !== 'All Status') query += `&status=${status}`;
  if (source && source !== 'All Sources') query += `&source=${source}`;
  if (search) query += `&search=${encodeURIComponent(search)}`;
  // Re-render
  try {
    const data = await api(`/leads${query}`);
    container.innerHTML = '';
    renderLeads(container);
  } catch (err) {
    showError(container, `Failed to load leads: ${err.message}`);
  }
}

async function reloadLeads(container) {
  await loadLeadsPage(container, 1);
}

function openNewLeadForm(container) {
  const overlay = el('div', { style: 'position:fixed;inset:0;background:rgba(0,0,0,0.5);z-index:100;display:flex;align-items:center;justify-content:center;' });
  const form = el('div', { style: 'background:var(--card-bg);padding:32px;border-radius:12px;width:480px;max-width:90vw;' },
    el('h3', { style: 'font-size:1.125rem;font-weight:600;margin-bottom:24px;' }, 'New Lead'),
    el('div', { className: 'form-group' },
      el('label', { className: 'form-label' }, 'Customer Name'),
      el('input', { className: 'form-input', type: 'text', id: 'new-lead-name', required: '' }),
    ),
    el('div', { className: 'form-group' },
      el('label', { className: 'form-label' }, 'Phone'),
      el('input', { className: 'form-input', type: 'tel', id: 'new-lead-phone' }),
    ),
    el('div', { className: 'form-group' },
      el('label', { className: 'form-label' }, 'Email'),
      el('input', { className: 'form-input', type: 'email', id: 'new-lead-email' }),
    ),
    el('div', { className: 'form-group' },
      el('label', { className: 'form-label' }, 'Service Requested'),
      el('input', { className: 'form-input', type: 'text', id: 'new-lead-service' }),
    ),
    el('div', { style: 'display:flex;gap:8px;justify-content:flex-end;margin-top:24px;' },
      el('button', { className: 'btn btn-secondary', onClick: () => overlay.remove() }, 'Cancel'),
      el('button', { className: 'btn btn-primary', onClick: async () => {
        try {
          await api('/leads', {
            method: 'POST',
            body: JSON.stringify({
              customer_name: document.getElementById('new-lead-name').value,
              customer_phone: document.getElementById('new-lead-phone').value,
              customer_email: document.getElementById('new-lead-email').value,
              service_requested: document.getElementById('new-lead-service').value,
              source: 'manual',
            }),
          });
          overlay.remove();
          navigate('leads');
        } catch (err) {
          alert(`Error: ${err.message}`);
        }
      }}, 'Create Lead'),
    ),
  );
  overlay.appendChild(form);
  overlay.addEventListener('click', (e) => { if (e.target === overlay) overlay.remove(); });
  document.body.appendChild(overlay);
}

/* ---- Voice Calls ---- */
async function renderCalls(container) {
  try {
    const data = await api('/voice/calls?per_page=20');
    container.innerHTML = '';

    const header = el('div', { className: 'page-header' }, el('h2', null, 'Voice Calls'));

    const items = data.items || data || [];
    const totalCalls = data.total || items.length;
    const avgDuration = items.length > 0
      ? Math.round(items.reduce((s, c) => s + (c.duration_seconds || 0), 0) / items.length)
      : 0;
    const booked = items.filter(c => c.outcome === 'booked').length;
    const convRate = totalCalls > 0 ? Math.round((booked / totalCalls) * 100) : 0;

    const metricsGrid = el('div', { className: 'metric-grid', style: 'grid-template-columns:repeat(3,1fr);' },
      metricCard('Total Calls', totalCalls.toString(), null),
      metricCard('Avg Duration', `${Math.floor(avgDuration / 60)}m ${avgDuration % 60}s`, null),
      metricCard('Booking Conversion', `${convRate}%`, null),
    );

    const outcomeMap = { booked: 'green', info_only: 'blue', transferred: 'yellow', missed: 'red', completed: 'green' };
    const table = el('table', { className: 'data-table' });
    table.innerHTML = '<thead><tr><th>Caller</th><th>Duration</th><th>Outcome</th><th>Summary</th><th>Date</th><th></th></tr></thead>';
    const tbody = el('tbody');

    if (items.length === 0) {
      tbody.appendChild(el('tr', null,
        el('td', { colspan: '6', style: 'text-align:center;color:var(--text-muted);padding:24px;' }, 'No calls recorded'),
      ));
    }

    items.forEach((c) => {
      const durMin = Math.floor((c.duration_seconds || 0) / 60);
      const durSec = (c.duration_seconds || 0) % 60;
      const tr = el('tr', null,
        el('td', { style: 'font-weight:500;' }, c.caller_phone || '--'),
        el('td', null, `${durMin}m ${durSec}s`),
        el('td', null, badge(c.outcome || 'unknown', outcomeMap[c.outcome] || 'gray')),
        el('td', { style: 'max-width:300px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;' }, c.summary || '--'),
        el('td', null, formatDate(c.created_at)),
        el('td', null,
          c.transcript
            ? el('button', { className: 'btn btn-ghost btn-sm', onClick: () => openTranscript(c) }, 'Transcript')
            : el('span', { style: 'font-size:0.75rem;color:var(--text-muted);' }, '--'),
        ),
      );
      tbody.appendChild(tr);
    });
    table.appendChild(tbody);

    const card = el('div', { className: 'card' }, table);
    container.append(header, metricsGrid, card);

  } catch (err) {
    showError(container, `Failed to load calls: ${err.message}`);
  }
}

function openTranscript(call) {
  const body = document.getElementById('transcript-body');
  body.innerHTML = `
    <div style="margin-bottom:20px;padding-bottom:16px;border-bottom:1px solid var(--border);">
      <div style="font-size:0.8125rem;color:var(--text-secondary);margin-bottom:4px;">Caller</div>
      <div style="font-weight:600;">${call.caller_phone || call.phone || '--'}</div>
      <div style="font-size:0.8125rem;color:var(--text-secondary);margin-top:8px;">${formatDate(call.created_at)} &middot; ${Math.floor((call.duration_seconds || 0) / 60)}m ${(call.duration_seconds || 0) % 60}s</div>
    </div>`;

  const messages = typeof call.transcript === 'string' ? JSON.parse(call.transcript) : (call.transcript || []);
  messages.forEach((msg) => {
    const bubble = document.createElement('div');
    bubble.className = `chat-bubble ${msg.role}`;
    bubble.textContent = msg.text || msg.content || '';
    body.appendChild(bubble);
  });
  document.getElementById('transcript-panel').classList.add('open');
  document.getElementById('transcript-overlay').classList.add('open');
}

document.getElementById('close-transcript').addEventListener('click', closeTranscript);
document.getElementById('transcript-overlay').addEventListener('click', closeTranscript);
function closeTranscript() {
  document.getElementById('transcript-panel').classList.remove('open');
  document.getElementById('transcript-overlay').classList.remove('open');
}

/* ---- Reviews ---- */
async function renderReviews(container) {
  try {
    const data = await api('/reviews?per_page=50');
    container.innerHTML = '';

    const reviews = data.items || data || [];
    const total = reviews.length;
    const avg = total > 0 ? (reviews.reduce((s, r) => s + (r.rating || 0), 0) / total).toFixed(1) : '0.0';
    const positive = reviews.filter((r) => r.rating >= 4).length;

    const header = el('div', { className: 'page-header' },
      el('h2', null, 'Reviews'),
      el('div', { style: 'display:flex;gap:8px;' },
        el('button', { className: 'btn btn-secondary', onClick: async () => {
          try { await api('/reviews/sync', { method: 'POST' }); navigate('reviews'); } catch { /* silent */ }
        }}, 'Sync Reviews'),
        el('button', { className: 'btn btn-primary' }, 'Send Review Request'),
      ),
    );

    const metricsGrid = el('div', { className: 'metric-grid' },
      metricCard('Total Reviews', total.toString(), null),
      metricCard('Average Rating', avg, null),
      metricCard('Positive (4-5)', total > 0 ? `${Math.round(positive / total * 100)}%` : '0%', null),
      metricCard('Pending Replies', reviews.filter((r) => !r.replied).length.toString(), null),
    );

    const tabs = el('div', { className: 'tabs' },
      el('button', { className: 'tab-btn active' }, 'Google Reviews'),
      el('button', { className: 'tab-btn' }, 'Review Requests'),
    );

    const reviewsList = el('div');
    reviews.forEach((r) => {
      const card = el('div', { className: `review-card ${(r.rating || 0) < 4 ? 'negative' : ''}` },
        el('div', { style: 'display:flex;align-items:center;justify-content:space-between;margin-bottom:10px;' },
          el('div', { style: 'display:flex;align-items:center;gap:10px;' },
            el('div', { style: 'width:36px;height:36px;border-radius:50%;background:var(--gray-200);display:flex;align-items:center;justify-content:center;font-weight:600;font-size:0.875rem;color:var(--text-secondary);' }, (r.reviewer_name || r.name || '?').charAt(0)),
            el('div', null,
              el('div', { style: 'font-weight:600;font-size:0.9375rem;' }, r.reviewer_name || r.name || 'Anonymous'),
              el('div', { style: 'font-size:0.75rem;color:var(--text-muted);' }, formatDate(r.created_at || r.date)),
            ),
          ),
          stars(r.rating || 0),
        ),
        el('p', { style: 'font-size:0.875rem;color:var(--text-primary);margin-bottom:12px;line-height:1.6;' }, r.text || r.review_text || ''),
      );

      if (r.replied && r.reply_text) {
        const replyDiv = el('div', { style: 'background:var(--gray-50);border-radius:8px;padding:12px 16px;' },
          el('div', { style: 'display:flex;align-items:center;gap:6px;margin-bottom:6px;font-size:0.75rem;font-weight:600;color:var(--text-secondary);' },
            r.ai_reply ? 'AI Auto-Reply' : 'Manual Reply',
          ),
          el('p', { style: 'font-size:0.8125rem;color:var(--text-primary);line-height:1.5;' }, r.reply_text),
        );
        if (r.ai_reply) {
          replyDiv.firstChild.appendChild(badge('AI', 'blue'));
        }
        card.appendChild(replyDiv);
      } else {
        card.appendChild(el('button', { className: 'btn btn-ghost btn-sm' }, 'Reply'));
      }

      reviewsList.appendChild(card);
    });

    container.append(header, metricsGrid, tabs, reviewsList);

  } catch (err) {
    showError(container, `Failed to load reviews: ${err.message}`);
  }
}

/* ---- Settings ---- */
async function renderSettings(container) {
  try {
    const settings = await api('/settings');
    container.innerHTML = '';

    const header = el('div', { className: 'page-header' }, el('h2', null, 'Settings'));
    const settingsLayout = el('div', { className: 'settings-layout' });

    const tabsCol = el('div', { className: 'settings-tabs' },
      el('button', { className: 'settings-tab active', onClick: () => showSettingsTab('business', settings) }, 'Business Info'),
      el('button', { className: 'settings-tab', onClick: () => showSettingsTab('ai', settings) }, 'AI Configuration'),
      el('button', { className: 'settings-tab', onClick: () => showSettingsTab('integrations', settings) }, 'Integrations'),
      el('button', { className: 'settings-tab', onClick: () => showSettingsTab('notifications', settings) }, 'Notifications'),
    );

    const tabContent = el('div', { id: 'settings-content' });
    settingsLayout.append(tabsCol, tabContent);
    container.append(header, el('div', { className: 'card' }, settingsLayout));
    showSettingsTab('business', settings);

  } catch (err) {
    showError(container, `Failed to load settings: ${err.message}`);
  }
}

function showSettingsTab(tab, settings) {
  const content = document.getElementById('settings-content');
  if (!content) return;

  document.querySelectorAll('.settings-tab').forEach((t) => t.classList.remove('active'));
  document.querySelectorAll('.settings-tab').forEach((t) => {
    if (t.textContent.toLowerCase().includes(tab.substring(0, 4))) t.classList.add('active');
  });

  const renderers = {
    business: renderBusinessSettings,
    ai: renderAISettings,
    integrations: renderIntegrationSettings,
    notifications: renderNotificationSettings,
  };

  content.innerHTML = '';
  (renderers[tab] || renderBusinessSettings)(content, settings);
}

function renderBusinessSettings(container, s) {
  const hours = s.operating_hours || {};
  const days = ['monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday'];

  container.innerHTML = `
    <h3 style="font-size:1.125rem;font-weight:600;margin-bottom:24px;">Business Details</h3>
    <div class="form-group">
      <label class="form-label">Business Name</label>
      <input class="form-input" value="${s.business_name || ''}" type="text" id="s-biz-name">
    </div>
    <div style="display:grid;grid-template-columns:1fr 1fr;gap:16px;">
      <div class="form-group">
        <label class="form-label">Business Type</label>
        <select class="form-select" disabled><option>MedSpa</option><option>Dental Clinic</option></select>
      </div>
      <div class="form-group">
        <label class="form-label">Timezone</label>
        <select class="form-select"><option>US/Eastern</option><option>US/Central</option><option>US/Pacific</option></select>
      </div>
    </div>
    <div class="form-group">
      <label class="form-label">Phone Number</label>
      <input class="form-input" value="${s.notification_phone || ''}" type="tel" id="s-biz-phone">
    </div>
    <h3 style="font-size:1.125rem;font-weight:600;margin:32px 0 16px;">Business Hours</h3>
    <div style="display:grid;gap:8px;">
      ${days.map((d) => {
        const h = hours[d] || {};
        const isOpen = !!h.open;
        return `
          <div style="display:flex;align-items:center;gap:12px;padding:8px 0;">
            <label style="width:100px;font-size:0.875rem;font-weight:500;text-transform:capitalize;">${d}</label>
            <input type="checkbox" ${isOpen ? 'checked' : ''}>
            <input class="form-input" type="time" value="${h.open || ''}" style="width:120px;" ${!isOpen ? 'disabled' : ''}>
            <span style="font-size:0.8125rem;color:var(--text-muted);">to</span>
            <input class="form-input" type="time" value="${h.close || ''}" style="width:120px;" ${!isOpen ? 'disabled' : ''}>
          </div>`;
      }).join('')}
    </div>
    <div style="margin-top:24px;">
      <button class="btn btn-primary" id="save-business-btn">Save Changes</button>
    </div>`;

  setTimeout(() => {
    document.getElementById('save-business-btn')?.addEventListener('click', async () => {
      try {
        await api('/settings', {
          method: 'PATCH',
          body: JSON.stringify({
            business_name: document.getElementById('s-biz-name').value,
            notification_phone: document.getElementById('s-biz-phone').value,
          }),
        });
        navigate('settings');
      } catch (err) {
        alert(`Save failed: ${err.message}`);
      }
    });
  }, 50);
}

function renderAISettings(container, s) {
  const pricing = s.services_and_pricing || {};
  const pricingText = Object.entries(pricing).map(([k, v]) => `${k}: ${v}`).join('\n');
  const faqEntries = Object.entries(s.faq || {});

  container.innerHTML = `
    <h3 style="font-size:1.125rem;font-weight:600;margin-bottom:24px;">AI Configuration</h3>
    <div class="form-group">
      <label class="form-label">AI Greeting Message</label>
      <textarea class="form-textarea" id="s-ai-greeting">${s.ai_greeting || ''}</textarea>
    </div>
    <div style="display:grid;grid-template-columns:1fr 1fr;gap:16px;">
      <div class="form-group">
        <label class="form-label">AI Model</label>
        <select class="form-select" id="s-ai-model">
          <option ${s.ai_model === 'gemini-2.0-flash' ? 'selected' : ''}>gemini-2.0-flash</option>
          <option ${s.ai_model === 'gemini-2.0-pro' ? 'selected' : ''}>gemini-2.0-pro</option>
        </select>
      </div>
      <div class="form-group">
        <label class="form-label">Temperature (${s.ai_temperature || 0.7})</label>
        <input class="form-input" type="range" min="0" max="1" step="0.1" value="${s.ai_temperature || 0.7}" id="s-ai-temp">
      </div>
    </div>
    <div class="form-group">
      <label class="form-label">Pricing Information</label>
      <textarea class="form-textarea" style="min-height:120px;" id="s-ai-pricing">${pricingText}</textarea>
    </div>
    <h3 style="font-size:1.125rem;font-weight:600;margin:32px 0 16px;">FAQ Entries</h3>
    <div style="display:grid;gap:12px;" id="faq-entries">
      ${faqEntries.map(([q, a]) => `
        <div style="display:grid;grid-template-columns:1fr 2fr auto;gap:8px;align-items:start;">
          <input class="form-input" value="${q}" placeholder="Question keyword">
          <input class="form-input" value="${a}" placeholder="Answer">
          <button class="btn btn-ghost btn-sm" style="color:var(--red);">Remove</button>
        </div>`).join('')}
    </div>
    <button class="btn btn-secondary" style="margin-top:12px;">+ Add FAQ</button>
    <div style="margin-top:24px;">
      <button class="btn btn-primary" id="save-ai-btn">Save Changes</button>
    </div>`;

  setTimeout(() => {
    document.getElementById('save-ai-btn')?.addEventListener('click', async () => {
      try {
        await api('/settings', {
          method: 'PATCH',
          body: JSON.stringify({
            ai_greeting: document.getElementById('s-ai-greeting').value,
            ai_model: document.getElementById('s-ai-model').value,
            ai_temperature: parseFloat(document.getElementById('s-ai-temp').value),
          }),
        });
        navigate('settings');
      } catch (err) {
        alert(`Save failed: ${err.message}`);
      }
    });
  }, 50);
}

function renderIntegrationSettings(container) {
  const integrations = [
    { name: 'Calendly', status: 'Connected', connected: true, desc: 'Appointment scheduling' },
    { name: 'Google Calendar', status: 'Not Connected', connected: false, desc: 'Calendar sync' },
    { name: 'Google Business', status: 'Connected', connected: true, desc: 'Review management' },
    { name: 'Twilio', status: 'Connected', connected: true, desc: 'Voice and SMS' },
    { name: 'Vapi', status: 'Connected', connected: true, desc: 'AI voice agent' },
    { name: 'Stripe', status: 'Connected', connected: true, desc: 'Payment processing' },
  ];

  const grid = el('div', { className: 'integration-grid' });
  integrations.forEach((int) => {
    const card = el('div', { className: 'integration-card' },
      el('div', { className: 'integration-icon', innerHTML: '<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><path d="M12 6v6l4 2"/></svg>' }),
      el('div', { className: 'integration-info' },
        el('div', { className: 'integration-name' }, int.name),
        el('div', { className: 'integration-status' }, int.desc),
      ),
      badge(int.status, int.connected ? 'green' : 'gray'),
      el('button', { className: `btn btn-sm ${int.connected ? 'btn-ghost' : 'btn-primary'}` }, int.connected ? 'Configure' : 'Connect'),
    );
    grid.appendChild(card);
  });

  container.innerHTML = '';
  container.appendChild(el('h3', { style: 'font-size:1.125rem;font-weight:600;margin-bottom:24px;' }, 'Integrations'));
  container.appendChild(grid);
}

function renderNotificationSettings(container, s) {
  const notifications = [
    ['New Lead', 'Get notified when a new lead is captured', true],
    ['Booking Confirmed', 'Notification when an appointment is booked', true],
    ['Missed Call', 'Alert when a call goes unanswered', true],
    ['New Review', 'Notification for new Google reviews', s?.notify_email ?? true],
    ['Low Rating Alert', 'Alert for reviews with 1-3 stars', true],
    ['Weekly Report', 'Weekly summary email with key metrics', false],
  ];

  container.innerHTML = `
    <h3 style="font-size:1.125rem;font-weight:600;margin-bottom:24px;">Notification Preferences</h3>
    <div style="display:grid;gap:16px;">
      ${notifications.map(([title, desc, checked]) => `
        <div style="display:flex;align-items:center;justify-content:space-between;padding:12px 0;border-bottom:1px solid var(--border);">
          <div>
            <div style="font-weight:500;font-size:0.9375rem;">${title}</div>
            <div style="font-size:0.8125rem;color:var(--text-secondary);">${desc}</div>
          </div>
          <label style="position:relative;width:44px;height:24px;cursor:pointer;">
            <input type="checkbox" ${checked ? 'checked' : ''} style="opacity:0;width:0;height:0;">
            <span style="position:absolute;inset:0;background:${checked ? 'var(--blue)' : 'var(--gray-300)'};border-radius:12px;transition:0.3s;">
              <span style="position:absolute;top:2px;left:${checked ? '22px' : '2px'};width:20px;height:20px;background:white;border-radius:50%;transition:0.3s;"></span>
            </span>
          </label>
        </div>`).join('')}
    </div>
    <div style="margin-top:24px;"><button class="btn btn-primary">Save Changes</button></div>`;
}

/* ---- Billing ---- */
async function renderBilling(container) {
  try {
    const [plansData, subData] = await Promise.all([
      api('/billing/plans'),
      api('/billing/subscription').catch(() => null),
    ]);

    container.innerHTML = '';
    const header = el('div', { className: 'page-header' }, el('h2', null, 'Billing'));

    // Current plan card
    const currentPlanName = subData?.plan || 'None';
    const currentPlan = el('div', { className: 'card', style: 'margin-bottom:24px;' },
      el('div', { style: 'display:flex;align-items:center;justify-content:space-between;margin-bottom:16px;' },
        el('div', null,
          el('div', { style: 'font-size:0.8125rem;color:var(--text-secondary);margin-bottom:4px;' }, 'Current Plan'),
          el('div', { style: 'font-size:1.25rem;font-weight:700;text-transform:capitalize;' }, currentPlanName),
        ),
        el('div', { style: 'text-align:right;' },
          badge(subData?.status || 'inactive', subData?.status === 'active' || subData?.status === 'trialing' ? 'green' : 'gray'),
          subData?.current_period_end
            ? el('div', { style: 'font-size:0.8125rem;color:var(--text-secondary);margin-top:6px;' }, `Renews ${formatDate(subData.current_period_end)}`)
            : null,
        ),
      ),
      subData ? el('div', { style: 'margin-bottom:16px;' },
        el('div', { style: 'display:flex;justify-content:space-between;margin-bottom:4px;font-size:0.8125rem;' },
          el('span', null, 'Calls used this month'),
          el('span', { style: 'font-weight:600;' }, `${subData.monthly_calls || 0} / ${subData.max_calls || 0}`),
        ),
        el('div', { style: 'background:var(--gray-200);height:8px;border-radius:4px;overflow:hidden;' },
          el('div', { style: `background:var(--blue);height:100%;width:${subData.max_calls ? Math.min(100, (subData.monthly_calls / subData.max_calls) * 100) : 0}%;border-radius:4px;` }),
        ),
      ) : null,
      el('div', { style: 'display:flex;gap:12px;' },
        el('button', { className: 'btn btn-secondary', onClick: async () => {
          try {
            const resp = await api('/billing/portal', { method: 'POST' });
            if (resp.url) window.open(resp.url, '_blank');
          } catch { /* silent */ }
        }}, 'Manage Subscription'),
        el('button', { className: 'btn btn-ghost', style: 'color:var(--red);' }, 'Cancel Plan'),
      ),
    );

    // Pricing cards from API
    const pricingGrid = el('div', { className: 'pricing-grid' });
    (plansData || []).forEach((p) => {
      const isPopular = p.plan === 'professional';
      const isCurrent = p.plan === currentPlanName;
      const card = el('div', { className: `pricing-card ${isPopular ? 'popular' : ''}` });
      if (isPopular) card.appendChild(el('div', { className: 'popular-tag' }, 'Most Popular'));
      card.append(
        el('div', { className: 'pricing-card-name', style: 'text-transform:capitalize;' }, p.plan),
        el('div', { className: 'pricing-card-price', innerHTML: `$${p.price}<span>/month</span>` }),
        el('div', { className: 'pricing-card-desc' }, `Everything in ${p.plan}`),
      );
      const ul = el('ul', { className: 'feature-list' });
      (p.features || []).forEach((f) => ul.appendChild(el('li', null, f)));
      card.appendChild(ul);
      card.appendChild(el('button', {
        className: `btn ${isCurrent ? 'btn-secondary' : 'btn-primary'}`,
        style: 'width:100%;justify-content:center;',
        onClick: isCurrent ? null : async () => {
          try {
            const resp = await api('/billing/checkout', {
              method: 'POST',
              body: JSON.stringify({
                plan: p.plan,
                success_url: `${window.location.origin}/#billing`,
                cancel_url: `${window.location.origin}/#billing`,
              }),
            });
            if (resp.checkout_url) window.location.href = resp.checkout_url;
          } catch (err) {
            alert(`Checkout error: ${err.message}`);
          }
        },
      }, isCurrent ? 'Current Plan' : 'Upgrade'));
      pricingGrid.appendChild(card);
    });

    container.append(header, currentPlan, pricingGrid);

  } catch (err) {
    showError(container, `Failed to load billing: ${err.message}`);
  }
}

/* ---- Chart Helpers (Simple SVG) ---- */
function drawLineChart(containerId) {
  const c = document.getElementById(containerId);
  if (!c) return;
  const w = c.offsetWidth || 500;
  const h = 240;

  const leadsData = [30, 35, 28, 42, 38, 45, 50, 48, 55, 52, 60, 58, 65, 62, 68, 70, 72, 68, 75, 78, 80, 76, 82, 85, 88, 90, 85, 92, 95, 98];
  const bookingsData = [10, 12, 8, 15, 14, 18, 20, 16, 22, 20, 24, 22, 26, 25, 28, 27, 30, 26, 32, 30, 34, 32, 35, 34, 36, 38, 35, 40, 38, 42];

  function toPath(data, maxVal) {
    const padding = 40;
    const usableW = w - padding * 2;
    const usableH = h - 40;
    return data.map((v, i) => {
      const x = padding + (i / (data.length - 1)) * usableW;
      const y = 20 + usableH - (v / maxVal) * usableH;
      return `${i === 0 ? 'M' : 'L'}${x},${y}`;
    }).join(' ');
  }

  const maxVal = 100;
  const svg = `
    <svg width="${w}" height="${h}" viewBox="0 0 ${w} ${h}">
      <defs>
        <linearGradient id="leadsFill" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stop-color="#3b82f6" stop-opacity="0.15"/>
          <stop offset="100%" stop-color="#3b82f6" stop-opacity="0"/>
        </linearGradient>
      </defs>
      ${[0, 25, 50, 75, 100].map(v => {
        const y = 20 + (h - 40) - (v / maxVal) * (h - 40);
        return `<line x1="40" y1="${y}" x2="${w-40}" y2="${y}" stroke="#e2e8f0" stroke-width="1"/>
                <text x="4" y="${y + 4}" fill="#94a3b8" font-size="10" font-family="Inter">${v}</text>`;
      }).join('')}
      <path d="${toPath(leadsData, maxVal)}" fill="none" stroke="#3b82f6" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/>
      <path d="${toPath(bookingsData, maxVal)}" fill="none" stroke="#93c5fd" stroke-width="2" stroke-dasharray="6,4" stroke-linecap="round" stroke-linejoin="round"/>
    </svg>
    <div style="display:flex;gap:20px;justify-content:center;margin-top:8px;font-size:0.75rem;color:var(--text-secondary);">
      <span><span style="display:inline-block;width:12px;height:3px;background:#3b82f6;border-radius:2px;margin-right:6px;vertical-align:middle;"></span>Leads</span>
      <span><span style="display:inline-block;width:12px;height:3px;background:#93c5fd;border-radius:2px;margin-right:6px;vertical-align:middle;border-top:1px dashed #93c5fd;"></span>Bookings</span>
    </div>`;
  c.innerHTML = svg;
}

function drawDonutChart(containerId) {
  const c = document.getElementById(containerId);
  if (!c) return;

  const data = [
    { label: 'Voice Call', value: 42, color: '#3b82f6' },
    { label: 'SMS', value: 28, color: '#22c55e' },
    { label: 'WhatsApp', value: 20, color: '#8b5cf6' },
    { label: 'Web', value: 10, color: '#f97316' },
  ];
  const total = data.reduce((s, d) => s + d.value, 0);
  const size = 200;
  const cx = size / 2, cy = size / 2, r = 70, inner = 45;

  let startAngle = -Math.PI / 2;
  let paths = '';
  data.forEach((d) => {
    const angle = (d.value / total) * 2 * Math.PI;
    const endAngle = startAngle + angle;
    const largeArc = angle > Math.PI ? 1 : 0;
    const x1 = cx + r * Math.cos(startAngle);
    const y1 = cy + r * Math.sin(startAngle);
    const x2 = cx + r * Math.cos(endAngle);
    const y2 = cy + r * Math.sin(endAngle);
    const ix1 = cx + inner * Math.cos(endAngle);
    const iy1 = cy + inner * Math.sin(endAngle);
    const ix2 = cx + inner * Math.cos(startAngle);
    const iy2 = cy + inner * Math.sin(startAngle);
    paths += `<path d="M${x1},${y1} A${r},${r} 0 ${largeArc},1 ${x2},${y2} L${ix1},${iy1} A${inner},${inner} 0 ${largeArc},0 ${ix2},${iy2} Z" fill="${d.color}"/>`;
    startAngle = endAngle;
  });

  const legend = data.map((d) =>
    `<div style="display:flex;align-items:center;gap:8px;font-size:0.8125rem;">
      <span style="width:10px;height:10px;border-radius:50%;background:${d.color};flex-shrink:0;"></span>
      <span style="color:var(--text-secondary);">${d.label}</span>
      <span style="margin-left:auto;font-weight:600;">${d.value}%</span>
    </div>`
  ).join('');

  c.innerHTML = `
    <div style="display:flex;align-items:center;gap:24px;justify-content:center;">
      <svg width="${size}" height="${size}" viewBox="0 0 ${size} ${size}">${paths}</svg>
      <div style="display:grid;gap:10px;min-width:140px;">${legend}</div>
    </div>`;
}

/* ---- Utility ---- */
function buildSelect(id, options) {
  const sel = el('select', { className: 'form-select', id });
  options.forEach((o) => sel.appendChild(el('option', null, o)));
  return sel;
}

/* ---- Init ---- */
(function init() {
  if (state.token) {
    state.authenticated = true;
    showApp();
    const page = window.location.hash.slice(1) || 'dashboard';
    navigate(page);
  } else {
    showLogin();
  }
})();
