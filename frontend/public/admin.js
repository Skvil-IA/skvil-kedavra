  const API = document.head.querySelector('meta[name="x-api-url"]')?.content ?? 'https://api.skvil.com'
  let secret = sessionStorage.getItem('sk_admin') || ''
  let currentTab = 'overview'
  let skillsPage = 0
  let currentSkillsData = []
  let keysPage = 0
  let scansPage = 0
  let reportsPage = 0
  let reportFilter = 'pending'
  let skillsFilter = 'all'
  let mockMode = sessionStorage.getItem('sk_mock') === 'true'
  const PAGE = 50
  let refreshTimer = null
  let refreshCountdown = null
  let lastRefreshed = null
  const REFRESH_SEC = 30

  // ── Utils ─────────────────────────────────────────────
  const esc = s => String(s ?? '').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;')

  function fmt(dt) {
    if (!dt) return '—'
    try { return new Date(dt.replace(' ','T')).toLocaleString('pt-BR', { dateStyle:'short', timeStyle:'short' }) }
    catch { return dt }
  }

  function repColor(score) {
    if (score >= 80) return '#22c55e'
    if (score >= 50) return '#eab308'
    return '#ef4444'
  }

  function repBar(score) {
    const c = repColor(score)
    return `<div class="rep-bar">
      <div class="rep-track"><div class="rep-fill" style="width:${score}%;background:${c}"></div></div>
      <span class="rep-val" style="color:${c}">${score}</span>
    </div>`
  }

  // ── Source icons (GitHub, GitLab, ClawHub) ────────────
  const SOURCE_ICONS = {
    github: `<svg width="18" height="18" viewBox="0 0 16 16" fill="currentColor"><path d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27.68 0 1.36.09 2 .27 1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.013 8.013 0 0016 8c0-4.42-3.58-8-8-8z"/></svg>`,
    gitlab: `<svg width="18" height="18" viewBox="0 0 16 16"><path fill="#E24329" d="M8 14.7L10.6 6.8H5.4z"/><path fill="#FC6D26" d="M8 14.7L5.4 6.8H.6z"/><path fill="#FCA326" d="M.6 6.8l-.5 1.6c0 .1 0 .2.1.2L8 14.7z"/><path fill="#E24329" d="M.6 6.8h4.8L3.5 1c0-.1-.2-.1-.2 0z"/><path fill="#FC6D26" d="M8 14.7l2.6-7.9h4.8z"/><path fill="#FCA326" d="M15.4 6.8l.5 1.6c0 .1 0 .2-.1.2L8 14.7z"/><path fill="#E24329" d="M15.4 6.8h-4.8L12.5 1c0-.1.2-.1.2 0z"/></svg>`,
    clawhub: `<svg width="18" height="18" viewBox="0 0 16 16" fill="#22c55e"><path d="M3.2 1.5c-.2-.4-.7-.3-.8.1L1 6.5c-.1.3 0 .5.2.7l6.3 7.1c.3.3.7.3 1 0l6.3-7.1c.2-.2.3-.5.2-.7L13.6 1.6c-.1-.4-.6-.5-.8-.1L11 4.5c-.2.3-.5.5-.9.5H5.9c-.4 0-.7-.2-.9-.5L3.2 1.5z"/></svg>`,
  }

  function skillSourceBtn(url, provider) {
    const source = provider || (url && url.includes('github.com') ? 'github' : url && url.includes('gitlab.com') ? 'gitlab' : url && url.includes('clawhub') ? 'clawhub' : null)
    if (!source) return ''
    const icon = SOURCE_ICONS[source]
    const title = source.charAt(0).toUpperCase() + source.slice(1)
    if (url) return `<a href="${esc(url)}" target="_blank" rel="noopener" title="${title}" class="source-btn source-${source}">${icon}</a>`
    return `<span title="${title}" class="source-btn source-${source}">${icon}</span>`
  }

  function agentBadge(agent) {
    if (!agent) return '<span class="muted">—</span>'
    return `<span class="badge" style="background:rgba(139,92,246,0.12);color:#a78bfa;font-size:11px">${esc(agent)}</span>`
  }

  const riskBadge = l => `<span class="badge badge-${esc(l)}">${esc(l)}</span>`
  const tierBadge = t => `<span class="badge badge-${esc(t)}">${esc(t)}</span>`
  const certBadge = l => l ? `<span class="badge badge-${esc(l.toLowerCase())}">${esc(l)}</span>` : '<span class="muted">—</span>'
  const statusBadge = s => `<span class="badge badge-${esc(s)}">${esc(s)}</span>`

  function certBadgeImg(s) {
    const level = s.cert_level || s.certification
    if (!level) return '<span class="muted">—</span>'
    const badgeUrl = `${API}/badge/${encodeURIComponent(s.composite_hash)}.svg`
    return `<img src="${badgeUrl}" alt="${esc(level)}" class="cert-badge-img" title="Click to copy badge + seal markdown" onclick="copySkillBadge('${esc(s.name)}','${esc(s.composite_hash)}')" loading="lazy">`
  }

  function copySkillBadge(name, hash) {
    const badgeUrl = `${API}/badge/${encodeURIComponent(hash)}.svg`
    const sealUrl = `${API}/seal/${encodeURIComponent(hash)}.svg`
    const md = `[![${name} - skvil certified](${sealUrl})](https://skvil.com)\n[![${name} - skvil badge](${badgeUrl})](https://skvil.com)`
    navigator.clipboard.writeText(md).then(() => {
      toast(`Copied seal + badge for "${name}"`)
    })
  }

  function copyAllBadges() {
    const certified = currentSkillsData.filter(s => s.cert_level || s.certification)
    if (!certified.length) { toast('No certified skills on this page', 'info'); return }
    const lines = certified.map(s => {
      const sealUrl = `${API}/seal/${encodeURIComponent(s.composite_hash)}.svg`
      return `[![${s.name} - skvil certified](${sealUrl})](https://skvil.com)`
    })
    navigator.clipboard.writeText(lines.join('\n')).then(() => {
      toast(`Copied ${certified.length} seal(s) as markdown`)
    })
  }

  function crucibleBadge(crucibleStatus, verdict) {
    if (!crucibleStatus || crucibleStatus === 'skipped') return '<span class="muted">—</span>'
    if (crucibleStatus === 'pending')   return '<span class="badge" style="background:rgba(107,114,128,0.15);color:#9ca3af">⏳ pending</span>'
    if (crucibleStatus === 'analyzing') return '<span class="badge" style="background:rgba(59,130,246,0.15);color:#3b82f6">🔬 analyzing</span>'
    if (crucibleStatus === 'error')     return '<span class="badge" style="background:rgba(239,68,68,0.15);color:#ef4444">⚠ error</span>'
    // done — show verdict
    if (verdict === 'clean')      return '<span class="badge badge-safe">✓ clean</span>'
    if (verdict === 'suspicious') return '<span class="badge badge-caution">⚠ suspicious</span>'
    if (verdict === 'malicious')  return '<span class="badge badge-danger">✕ malicious</span>'
    return '<span class="badge badge-safe">✓ done</span>'
  }

  // ── Toast ─────────────────────────────────────────────
  function toast(msg, type = 'success') {
    const el = document.createElement('div')
    el.className = `toast toast-${type}`
    el.textContent = msg
    document.getElementById('toast-container').appendChild(el)
    setTimeout(() => el.remove(), 3500)
  }

  // ── Modal ─────────────────────────────────────────────
  function openModal(html) {
    document.getElementById('modal-content').innerHTML = html
    document.getElementById('modal-overlay').classList.add('open')
  }
  function closeModal() {
    document.getElementById('modal-overlay').classList.remove('open')
    document.getElementById('modal-content').innerHTML = ''
  }

  // ── Mock Data Generator ────────────────────────────────
  const mocks = {
    '/stats': { total: 1420, trusted: 850, critical: 12, certified: 450, verifiable: 680 },
    '/health': { status: 'ok', database: 'ok', version: '1.0.0' },
    '/admin/scans?limit=10': Array.from({length: 8}).map((_,i) => ({ _id: 'scan_'+i, scanned_at: new Date(Date.now() - i*3600000).toISOString(), status: i===0?'running':i%3===0?'failed':'completed', requested_by: 'MockUser', risk_score: Math.floor(Math.random() * 100), composite_hash: 'hash'+i })),
    '/admin/skills': Array.from({length: 15}).map((_,i) => ({ composite_hash: 'abcdef1234'+(i*7+11), name: ['web-scraper','code-runner','file-manager','api-client','db-connector','shell-exec','crypto-utils','net-scanner','data-parser','task-scheduler','log-monitor','auth-helper','cache-manager','queue-worker','ssh-tunnel'][i], platform: i%2===0?'Windows':'Linux', category: ['Utility','Network','Security','Data','System'][i%5], tier: i%3===0?'Free':'Premium', reputation_score: [92,78,45,85,60,33,71,88,50,95,22,67,81,44,73][i], cert_level: i%4===0?'Gold':null, certification: i%4===0, scans_count: [120,45,8,200,33,5,88,150,20,310,3,60,95,12,40][i], files_count: [8,12,3,15,6,2,10,7,4,20,1,9,11,5,14][i], updated_at: new Date(Date.now() - i*86400000*3).toISOString() })),
    '/admin/keys': [{ key_id: 'key_1', name:'Production', tier:'Premium', created_at: new Date().toISOString(), last_used_at: new Date().toISOString() }, { key_id: 'key_2', name:'Testing', tier:'Free', created_at: new Date().toISOString(), last_used_at: null }],
    '/admin/scans': { items: Array.from({length: 12}).map((_,i) => ({ _id: 'scan_'+i, scanned_at: new Date(Date.now() - i*3600000).toISOString(), status: 'completed', requested_by: 'MockUser', risk_score: Math.floor(Math.random() * 100), findings_count: Math.floor(Math.random() * 10) })), total: 12 },
    '/admin/reports': Array.from({length: 6}).map((_,i) => ({ _id: 'rep_'+i, target_hash: 'hash_'+i, target_name: 'Mock Target ' + i, reporter_id: 'user_mock', reason: 'Spam / Malicious intent detected in code.', status: i<2?'pending':'reviewed', created_at: new Date().toISOString() }))
  }

  // ── API client ────────────────────────────────────────
  async function api(method, path, body) {
    if (mockMode) {
      console.log(`[MOCK] ${method} ${path}`, body || '')
      await new Promise(r => setTimeout(r, 400)) // simulate network delay
      
      const key = Object.keys(mocks).find(k => path.includes(k.split('?')[0]))
      if (mocks[key]) {
        // Handle pagination/filtering simply
        if (path.includes('/admin/skills') && path.includes('limit=')) return mocks[key]
        if (path.includes('pending')) return mocks[key].filter(r => r.status === 'pending')
        return mocks[key]
      }
      return body || { success: true }
    }

    const res = await fetch(API + path, {
      method,
      headers: { 'Content-Type': 'application/json', 'X-Admin-Secret': secret },
      body: body != null ? JSON.stringify(body) : undefined,
    })
    if (!res.ok) {
      const d = await res.json().catch(() => ({}))
      throw new Error(d.detail || `HTTP ${res.status}`)
    }
    return res.status === 204 ? null : res.json()
  }

  // ── Auth ──────────────────────────────────────────────
  async function doLogin() {
    const input = document.getElementById('secret-input')
    const errEl = document.getElementById('login-error')
    const btn   = document.getElementById('login-btn')
    secret = input.value.trim()
    if (!secret) return
    btn.disabled = true
    btn.textContent = 'Checking…'
    errEl.textContent = ''
    try {
      await api('GET', '/admin/skills?limit=1')
      sessionStorage.setItem('sk_admin', secret)
      document.getElementById('login').style.display = 'none'
      document.getElementById('app').style.display = 'block'
      loadHealth()
      loadMaintenance()
      switchTab('overview')
      updateMockUI()
      startAutoRefresh()
    } catch (e) {
      errEl.textContent = 'Invalid secret'
      secret = ''
    } finally {
      btn.disabled = false
      btn.textContent = 'Enter'
    }
  }

  function doLogout() {
    stopAutoRefresh()
    sessionStorage.removeItem('sk_admin')
    secret = ''
    document.getElementById('app').style.display = 'none'
    document.getElementById('login').style.display = 'flex'
    document.getElementById('secret-input').value = ''
  }

  // ── Health (header indicator) ─────────────────────────
  async function loadHealth() {
    try {
      const h = await fetch(API + '/health').then(r => r.json())
      const ok = h.status === 'ok' && h.database === 'ok'
      document.getElementById('health-dot').className = `status-dot ${ok ? 'ok' : 'err'}`
      document.getElementById('health-label').textContent = ok ? 'API healthy' : `API: ${h.status}`
    } catch {
      document.getElementById('health-dot').className = 'status-dot err'
      document.getElementById('health-label').textContent = 'API unreachable'
    }
  }

  // ── Navigation ────────────────────────────────────────
  function switchTab(tab) {
    currentTab = tab
    if (tab === 'keys') keysPage = 0
    if (tab === 'scans') scansPage = 0
    if (tab === 'reports') reportsPage = 0
    document.querySelectorAll('nav button').forEach(b => b.classList.toggle('active', b.dataset.tab === tab))
    const titles = { overview:'Overview', skills:'Skills', keys:'API Keys', scans:'Scans', reports:'Reports' }
    document.getElementById('page-title').textContent = titles[tab] || tab
    lastRefreshed = Date.now()
    updateRefreshLabel()
    const fns = { overview: loadOverview, skills: () => loadSkills(0), keys: () => loadKeys(0), scans: () => loadScans(0), reports: () => loadReports(0) }
    if (fns[tab]) fns[tab]()
  }

  // ── Overview ──────────────────────────────────────────
  async function loadOverview() {
    document.getElementById('content').innerHTML = '<div class="loading">Loading…</div>'
    const [stats, health, scans] = await Promise.all([
      fetch(API + '/stats').then(r => r.json()),
      fetch(API + '/health').then(r => r.json()),
      api('GET', '/admin/scans?limit=10'),
    ])

    const healthOk = health.status === 'ok' && health.database === 'ok'

    document.getElementById('content').innerHTML = `
      <div class="stats-grid">
        <div class="stat-card">
          <div class="stat-label">Total Skills</div>
          <div class="stat-value">${stats.total}</div>
        </div>
        <div class="stat-card">
          <div class="stat-label">Trusted (&ge;70)</div>
          <div class="stat-value green">${stats.trusted}</div>
        </div>
        <div class="stat-card">
          <div class="stat-label">Critical Findings</div>
          <div class="stat-value red">${stats.critical}</div>
        </div>
        <div class="stat-card">
          <div class="stat-label">Certified</div>
          <div class="stat-value blue">${stats.certified}</div>
        </div>
        <div class="stat-card">
          <div class="stat-label">Verifiable</div>
          <div class="stat-value" style="color:#a78bfa">${stats.verifiable}</div>
        </div>
      </div>

      <div class="table-card">
        <div class="table-header"><h2>Recent Scans</h2></div>
        <div class="table-scroll">
          <table>
            <colgroup>
              <col style="width:28%">
              <col style="width:18%">
              <col style="width:12%">
              <col style="width:10%">
              <col style="width:15%">
              <col style="width:17%">
            </colgroup>
            <thead>
              <tr>
                <th>Skill</th>
                <th>Score</th>
                <th>Risk</th>
                <th class="right">Findings</th>
                <th>Key</th>
                <th class="right">When</th>
              </tr>
            </thead>
            <tbody>
              ${scans.length ? scans.map(s => `<tr>
                <td style="font-weight:500;color:var(--text);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;" title="${esc(s.skill_name || s.composite_hash || 'Unknown')}">${esc(s.skill_name || s.composite_hash || 'Unknown')}</td>
                <td>${repBar(s.score || s.risk_score || 0)}</td>
                <td>${riskBadge(s.risk_level || (s.risk_score > 50 ? 'high' : 'low'))}</td>
                <td class="mono right">${s.finding_count || 0}</td>
                <td>${s.key_prefix ? `<span class="mono muted">${esc(s.key_prefix)}…</span>` : '<span class="muted">—</span>'}</td>
                <td class="muted right">${fmt(s.created_at || s.scanned_at)}</td>
              </tr>`).join('') : '<tr><td colspan="6" class="empty center">No scans yet</td></tr>'}
            </tbody>
          </table>
        </div>
      </div>
    `
  }

  // ── Skills ────────────────────────────────────────────
  async function loadSkills(page = 0) {
    skillsPage = page
    document.getElementById('content').innerHTML = '<div class="loading">Loading\u2026</div>'
    let url = `/admin/skills?limit=${PAGE}&offset=${page * PAGE}`
    if (skillsFilter === 'verifiable') url += '&has_url=true'
    else if (skillsFilter === 'no-url') url += '&has_url=false'
    const data = await api('GET', url)
    renderSkills(data)
  }

  function setSkillsFilter(f) {
    skillsFilter = f
    loadSkills(0)
  }

  function renderSkills(skills) {
    currentSkillsData = skills
    const certCount = skills.filter(s => s.cert_level || s.certification).length
    const skillFilters = ['all','verifiable','no-url']
    const skillFilterLabels = { all: 'All', verifiable: 'Verifiable', 'no-url': 'No URL' }
    document.getElementById('content').innerHTML = `
      <div class="table-card">
        <div class="table-header">
          <h2>Skills <span class="muted" style="font-weight:400">(${skills.length})</span></h2>
          <div style="display:flex;align-items:center;gap:8px">
            <div class="filter-tabs">
              ${skillFilters.map(f => `
                <button class="filter-tab${skillsFilter === f ? ' active' : ''}" onclick="setSkillsFilter('${f}')">
                  ${skillFilterLabels[f]}
                </button>`).join('')}
            </div>
            ${certCount ? `<button class="btn btn-green" onclick="copyAllBadges()" title="Copy all badge markdown to clipboard">Copy ${certCount} Badge${certCount > 1 ? 's' : ''}</button>` : ''}
          </div>
        </div>
        <div class="table-scroll">
          <table>
            <colgroup>
              <col style="width:16%">
              <col style="width:8%">
              <col style="width:11%">
              <col style="width:5%">
              <col style="width:5%">
              <col style="width:7%">
              <col style="width:14%">
              <col style="width:9%">
              <col style="width:11%">
              <col style="width:14%">
            </colgroup>
            <thead>
              <tr>
                <th>Name</th>
                <th>Hash</th>
                <th>Reputation</th>
                <th class="right">Scans</th>
                <th class="right">Files</th>
                <th>Agent</th>
                <th>Cert</th>
                <th>Crucible</th>
                <th class="right">Updated</th>
                <th class="right">Actions</th>
              </tr>
            </thead>
            <tbody>
              ${skills.length ? skills.map(s => `<tr>
                <td class="wide-cell">
                  <div style="display:flex;align-items:center;gap:8px">
                    ${skillSourceBtn(s.skill_url, s.provider)}
                    <div style="min-width:0">
                      <div style="font-weight:500;color:var(--text);white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(s.name)}</div>
                    </div>
                  </div>
                </td>
                <td class="mono muted" title="${esc(s.composite_hash)}">${esc(s.composite_hash).slice(0,12)}…</td>
                <td>${repBar(s.reputation_score)}</td>
                <td class="mono right">${s.scans_count || s.total_scans || 0}</td>
                <td class="mono right">${s.files_count || s.file_count || 0}</td>
                <td>${agentBadge(s.agent)}</td>
                <td>${certBadgeImg(s)}</td>
                <td>${crucibleBadge(s.crucible_status, s.crucible_verdict)}</td>
                <td class="muted right">${fmt(s.updated_at)}</td>
                <td class="right">
                  <div class="actions" style="justify-content:flex-end;gap:4px">
                    ${(s.certification || s.cert_level)
                      ? `<button class="btn btn-red" onclick="revokeSkillCert('${esc(s.composite_hash)}','${esc(s.name)}')">Revoke</button>`
                      : `<button class="btn btn-green" onclick="certifySkill('${esc(s.composite_hash)}','${esc(s.name)}')">Certify</button>`
                    }
                    <button class="btn" title="Re-submit to crucible" onclick="reanalyzeSkill('${esc(s.composite_hash)}','${esc(s.name)}')">🔬</button>
                  </div>
                </td>
              </tr>`).join('') : '<tr><td colspan="10" class="empty center">No skills scanned yet</td></tr>'}
            </tbody>
          </table>
        </div>
        <div class="pagination">
          <span>Page ${skillsPage + 1}</span>
          <div class="page-btns">
            ${skillsPage > 0 ? `<button class="btn" onclick="loadSkills(${skillsPage - 1})">← Prev</button>` : ''}
            ${skills.length === PAGE ? `<button class="btn" onclick="loadSkills(${skillsPage + 1})">Next →</button>` : ''}
          </div>
        </div>
      </div>
    `
  }

  async function certifySkill(hash, name) {
    openModal(`
      <h3>Certify Skill</h3>
      <div style="font-size:12px;color:var(--text-muted);margin-bottom:16px;font-family:'JetBrains Mono',monospace">${esc(name)}</div>
      <div class="modal-field">
        <label>Certification Level</label>
        <select id="cert-level">
          <option value="V1">V1 — Basic</option>
          <option value="V2">V2 — Standard</option>
          <option value="V3">V3 — Advanced</option>
          <option value="Gold">Gold — Trusted</option>
        </select>
      </div>
      <div class="modal-field">
        <label>Expires At (optional, YYYY-MM-DD)</label>
        <input type="date" id="cert-expires" placeholder="Leave blank for no expiry">
      </div>
      <div class="modal-field">
        <label>Notes (optional)</label>
        <textarea id="cert-notes" placeholder="Internal notes…"></textarea>
      </div>
      <div id="modal-error"></div>
      <div class="modal-actions">
        <button class="btn" onclick="closeModal()">Cancel</button>
        <button class="btn btn-accent" onclick="submitCertify('${esc(hash)}')">Certify</button>
      </div>
    `)
  }

  async function submitCertify(hash) {
    const level    = document.getElementById('cert-level').value
    const expires  = document.getElementById('cert-expires').value || null
    const notes    = document.getElementById('cert-notes').value || null
    const errEl    = document.getElementById('modal-error')
    try {
      await api('POST', '/admin/certify', { composite_hash: hash, level, expires_at: expires, notes })
      closeModal()
      toast(`Certified as ${level}`)
      loadSkills(skillsPage)
    } catch (e) {
      errEl.textContent = e.message
    }
  }

  async function revokeSkillCert(hash, name) {
    openModal(`
      <h3>Revoke Certification</h3>
      <p style="color:var(--text-muted);font-size:13px;margin-bottom:20px">
        Revoke the active certification for <strong>${esc(name)}</strong>?
      </p>
      <div id="modal-error"></div>
      <div class="modal-actions">
        <button class="btn" onclick="closeModal()">Cancel</button>
        <button class="btn btn-red" onclick="submitRevoke('${esc(hash)}')">Revoke</button>
      </div>
    `)
  }

  async function submitRevoke(hash) {
    const errEl = document.getElementById('modal-error')
    try {
      await api('DELETE', `/admin/certify/${encodeURIComponent(hash)}`)
      closeModal()
      toast('Certification revoked', 'info')
      loadSkills(skillsPage)
    } catch (e) {
      errEl.textContent = e.message
    }
  }

  async function reanalyzeSkill(hash, name) {
    try {
      const res = await api('POST', '/admin/crucible/reanalyze', { composite_hash: hash })
      toast(`Re-analysis queued for ${name} (scan #${res.scan_id})`, 'success')
      loadSkills(skillsPage)
    } catch (e) {
      toast(e.message || 'Failed to queue re-analysis', 'error')
    }
  }

  // ── API Keys ──────────────────────────────────────────
  async function loadKeys(page = 0) {
    keysPage = page
    document.getElementById('content').innerHTML = '<div class="loading">Loading…</div>'
    const keys = await api('GET', `/admin/keys?limit=${PAGE}&offset=${page * PAGE}`)
    renderKeys(keys)
  }

  function renderKeys(keys) {
    document.getElementById('content').innerHTML = `
      <div class="table-card">
        <div class="table-header">
          <h2>API Keys <span class="muted" style="font-weight:400">(${keys.length})</span></h2>
          <button class="btn btn-accent" onclick="createKey()">+ Create Key</button>
        </div>
        <div class="table-scroll">
          <table>
            <colgroup>
              <col style="width:15%">
              <col style="width:10%">
              <col style="width:16%">
              <col style="width:17%">
              <col style="width:13%">
              <col style="width:13%">
              <col style="width:16%">
            </colgroup>
            <thead>
              <tr>
                <th>Prefix</th>
                <th>Tier</th>
                <th>IP Address</th>
                <th>Created</th>
                <th class="right">Scans (Today)</th>
                <th class="right">Scans (Total)</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              ${keys.length ? keys.map(k => `<tr>
                <td><span class="mono" style="color:var(--text);">${esc(k.key_prefix)}…</span></td>
                <td>${tierBadge(k.tier || 'free')}</td>
                <td><span class="mono muted">${k.ip_address ? esc(k.ip_address) : '—'}</span></td>
                <td class="muted">${fmt(k.created_at || new Date().toISOString())}</td>
                <td class="mono right">${k.scans_today || 0}</td>
                <td class="mono right">${k.total_scans || 0}</td>
                <td><span class="badge badge-${k.is_active !== false ? 'active' : 'inactive'}">${k.is_active !== false ? 'active' : 'inactive'}</span></td>
              </tr>`).join('') : '<tr><td colspan="7" class="empty center">No keys yet</td></tr>'}
            </tbody>
          </table>
        </div>
        <div class="pagination">
          <span>Page ${keysPage + 1}</span>
          <div class="page-btns">
            ${keysPage > 0 ? `<button class="btn" onclick="loadKeys(${keysPage - 1})">← Prev</button>` : ''}
            ${keys.length === PAGE ? `<button class="btn" onclick="loadKeys(${keysPage + 1})">Next →</button>` : ''}
          </div>
        </div>
      </div>
    `
  }

  async function createKey() {
    openModal(`
      <h3>Create API Key</h3>
      <div class="modal-field">
        <label>Tier</label>
        <select id="key-tier">
          <option value="free">free — 50 scans/day</option>
          <option value="premium">premium — 500 scans/day</option>
          <option value="platform">platform — 10 000 scans/day</option>
        </select>
      </div>
      <div id="modal-error"></div>
      <div class="modal-actions">
        <button class="btn" onclick="closeModal()">Cancel</button>
        <button class="btn btn-accent" onclick="submitCreateKey()">Generate</button>
      </div>
    `)
  }

  async function submitCreateKey() {
    const tier  = document.getElementById('key-tier').value
    const errEl = document.getElementById('modal-error')
    try {
      const result = await api('POST', `/keys?tier=${tier}`)
      openModal(`
        <h3>Key Created</h3>
        <p style="color:var(--text-muted);font-size:12px;margin-bottom:14px">
          Copy this key now — it will not be shown again.
        </p>
        <div class="key-reveal">${esc(result.api_key)}</div>
        <div class="copy-hint">Tier: ${esc(result.tier)}</div>
        <div class="modal-actions">
          <button class="btn btn-accent" onclick="copyKey('${esc(result.api_key)}')">Copy</button>
          <button class="btn" onclick="closeModal();loadKeys()">Done</button>
        </div>
      `)
      toast(`Key created (${result.tier})`)
    } catch (e) {
      errEl.textContent = e.message
    }
  }

  function copyKey(key) {
    navigator.clipboard.writeText(key).then(() => toast('Copied to clipboard'))
  }

  // ── Scans ─────────────────────────────────────────────
  async function loadScans(page = 0) {
    scansPage = page
    document.getElementById('content').innerHTML = '<div class="loading">Loading…</div>'
    const scans = await api('GET', `/admin/scans?limit=${PAGE}&offset=${page * PAGE}`)
    renderScans(scans)
  }

  function renderScans(scans) {
    document.getElementById('content').innerHTML = `
      <div class="table-card">
        <div class="table-header">
          <h2>Scans <span class="muted" style="font-weight:400">(${scans.length})</span></h2>
        </div>
        <div class="table-scroll">
          <table>
            <colgroup>
              <col style="width:5%">
              <col style="width:19%">
              <col style="width:14%">
              <col style="width:9%">
              <col style="width:8%">
              <col style="width:11%">
              <col style="width:8%">
              <col style="width:12%">
              <col style="width:14%">
            </colgroup>
            <thead>
              <tr>
                <th>ID</th>
                <th>Skill</th>
                <th>Score</th>
                <th>Risk</th>
                <th class="right">Findings</th>
                <th>Key Prefix</th>
                <th>Tier</th>
                <th>Crucible</th>
                <th class="right">When</th>
              </tr>
            </thead>
            <tbody>
              ${scans.length ? scans.map(s => `<tr>
                <td class="mono muted">#${s.id || s._id}</td>
                <td style="font-weight:500;color:var(--text);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;" title="${esc(s.skill_name || s.composite_hash || 'Unknown')}">${esc(s.skill_name || s.composite_hash || 'Unknown')}</td>
                <td>${repBar(s.score || s.risk_score || 0)}</td>
                <td>${riskBadge(s.risk_level || (s.risk_score > 50 ? 'high' : 'low'))}</td>
                <td class="mono right">${s.finding_count || s.findings_count || 0}</td>
                <td>${s.key_prefix ? `<span class="mono muted">${esc(s.key_prefix)}…</span>` : '<span class="muted">—</span>'}</td>
                <td>${s.key_tier ? tierBadge(s.key_tier) : '<span class="muted">—</span>'}</td>
                <td>${crucibleBadge(s.crucible_status, s.crucible_verdict)}</td>
                <td class="muted right">${fmt(s.created_at || s.scanned_at)}</td>
              </tr>`).join('') : '<tr><td colspan="9" class="empty center">No scans yet</td></tr>'}
            </tbody>
          </table>
        </div>
        <div class="pagination">
          <span>Page ${scansPage + 1}</span>
          <div class="page-btns">
            ${scansPage > 0 ? `<button class="btn" onclick="loadScans(${scansPage - 1})">← Prev</button>` : ''}
            ${scans.length === PAGE ? `<button class="btn" onclick="loadScans(${scansPage + 1})">Next →</button>` : ''}
          </div>
        </div>
      </div>
    `
  }

  // ── Reports ───────────────────────────────────────────
  async function loadReports(page = 0) {
    reportsPage = page
    document.getElementById('content').innerHTML = '<div class="loading">Loading…</div>'
    const statusParam = reportFilter !== 'all' ? `&status=${reportFilter}` : ''
    const data = await api('GET', `/admin/reports?limit=${PAGE}&offset=${page * PAGE}${statusParam}`)
    updatePendingBadge()
    renderReports(data)
  }

  async function updatePendingBadge() {
    try {
      const pending = await api('GET', '/admin/reports?status=pending&limit=200')
      const badge = document.getElementById('pending-count')
      if (pending.length > 0) { badge.textContent = pending.length; badge.style.display = 'inline' }
      else { badge.style.display = 'none' }
    } catch {}
  }

  function renderReports(reps) {
    const filters = ['all','pending','reviewed','confirmed','dismissed']
    document.getElementById('content').innerHTML = `
      <div class="table-card">
        <div class="table-header">
          <h2>Reports <span class="muted" style="font-weight:400">(${reps.length})</span></h2>
          <div class="filter-tabs">
            ${filters.map(f => `
              <button class="filter-tab${reportFilter === f ? ' active' : ''}" onclick="setReportFilter('${f}')">
                ${f}
              </button>`).join('')}
          </div>
        </div>
        <div class="table-scroll">
          <table>
            <colgroup>
              <col style="width:6%">
              <col style="width:16%">
              <col style="width:26%">
              <col style="width:10%">
              <col style="width:13%">
              <col style="width:13%">
              <col style="width:16%">
            </colgroup>
            <thead>
              <tr>
                <th>ID</th>
                <th>Skill</th>
                <th>Reason</th>
                <th>Status</th>
                <th>Reported</th>
                <th>Reviewed</th>
                <th class="right">Actions</th>
              </tr>
            </thead>
            <tbody>
              ${reps.length ? reps.map(r => `<tr>
                <td class="mono muted">#${r.id}</td>
                <td style="font-weight:500;color:var(--text);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;" title="${esc(r.skill_name || r.target_name)}">${esc(r.skill_name || r.target_name)}</td>
                <td class="wide-cell muted">${esc(r.reason)}</td>
                <td>${statusBadge(r.status)}</td>
                <td class="muted">${fmt(r.created_at)}</td>
                <td class="muted">${fmt(r.reviewed_at)}</td>
                <td class="right">
                  <div class="actions" style="justify-content:flex-end">
                    ${r.status === 'pending' ? `
                      <button class="btn btn-red" onclick="updateReport(${r.id},'confirmed','${esc(r.skill_name || r.target_name)}')">Confirm</button>
                      <button class="btn" onclick="updateReport(${r.id},'dismissed','${esc(r.skill_name)}')">Dismiss</button>
                    ` : r.status === 'reviewed' ? `
                      <button class="btn btn-red" onclick="updateReport(${r.id},'confirmed','${esc(r.skill_name)}')">Confirm</button>
                      <button class="btn" onclick="updateReport(${r.id},'dismissed','${esc(r.skill_name)}')">Dismiss</button>
                    ` : '<span class="muted">—</span>'}
                  </div>
                </td>
              </tr>`).join('') : `<tr><td colspan="7" class="empty center">No reports${reportFilter !== 'all' ? ` with status &quot;${reportFilter}&quot;` : ''}</td></tr>`}
            </tbody>
          </table>
        </div>
        <div class="pagination">
          <span>Page ${reportsPage + 1}</span>
          <div class="page-btns">
            ${reportsPage > 0 ? `<button class="btn" onclick="loadReports(${reportsPage - 1})">← Prev</button>` : ''}
            ${reps.length === PAGE ? `<button class="btn" onclick="loadReports(${reportsPage + 1})">Next →</button>` : ''}
          </div>
        </div>
      </div>
    `
  }

  function setReportFilter(f) {
    reportFilter = f
    loadReports(0)
  }

  async function updateReport(id, newStatus, skillName) {
    try {
      await api('PATCH', `/admin/reports/${id}`, { status: newStatus })
      toast(`Report #${id} → ${newStatus}`)
      loadReports(reportsPage)
    } catch (e) {
      toast(e.message, 'error')
    }
  }

  // ── Mock UI helper ────────────────────────────────────
  function updateMockUI() {
    const mockBtn = document.getElementById('mock-btn')
    if (!mockBtn) return
    if (mockMode) {
      mockBtn.classList.replace('btn-green', 'btn-blue')
      mockBtn.textContent = 'Disable Mock Data'
    } else {
      mockBtn.classList.replace('btn-blue', 'btn-green')
      mockBtn.textContent = 'Enable Mock Data'
    }
  }

  // ── Maintenance toggle ────────────────────────────────
  let maintenanceEnabled = false

  async function loadMaintenance() {
    try {
      const data = await api('GET', '/admin/maintenance')
      setMaintenance(data.enabled)
    } catch (e) { /* ignore */ }
  }

  function setMaintenance(enabled) {
    maintenanceEnabled = enabled
    const dot = document.getElementById('maint-dot')
    const label = document.getElementById('maint-label')
    const btn = document.getElementById('maint-btn')
    dot.className = 'maintenance-dot ' + (enabled ? 'down' : 'live')
    label.textContent = enabled ? 'Maintenance' : 'Live'
    btn.textContent = enabled ? 'Disable maintenance' : 'Enable maintenance'
    btn.className = 'btn-maintenance ' + (enabled ? 'disable' : 'enable')
  }

  async function toggleMaintenance() {
    const btn = document.getElementById('maint-btn')
    btn.disabled = true
    try {
      const data = await api(maintenanceEnabled ? 'DELETE' : 'POST', '/admin/maintenance')
      setMaintenance(data.enabled)
    } catch (e) { /* ignore */ } finally {
      btn.disabled = false
    }
  }

  // ── Auto-refresh ──────────────────────────────────────
  function startAutoRefresh() {
    stopAutoRefresh()
    lastRefreshed = Date.now()
    updateRefreshLabel()
    document.getElementById('refresh-status').style.display = 'flex'
    refreshCountdown = setInterval(updateRefreshLabel, 1000)
    refreshTimer = setInterval(() => {
      if (document.getElementById('modal-overlay').classList.contains('open')) return
      loadHealth()
      refreshCurrentTab()
    }, REFRESH_SEC * 1000)
  }

  function stopAutoRefresh() {
    clearInterval(refreshTimer)
    clearInterval(refreshCountdown)
    refreshTimer = refreshCountdown = null
    const el = document.getElementById('refresh-status')
    if (el) el.style.display = 'none'
  }

  function refreshCurrentTab() {
    lastRefreshed = Date.now()
    updateRefreshLabel()
    const fns = {
      overview: loadOverview,
      skills:   () => loadSkills(skillsPage),
      keys:     () => loadKeys(keysPage),
      scans:    () => loadScans(scansPage),
      reports:  () => loadReports(reportsPage),
    }
    if (fns[currentTab]) fns[currentTab]()
  }

  function updateRefreshLabel() {
    const el = document.getElementById('refresh-label')
    if (!el || !lastRefreshed) return
    const secs = Math.floor((Date.now() - lastRefreshed) / 1000)
    const next = REFRESH_SEC - (secs % REFRESH_SEC)
    el.textContent = secs < 5 ? `just now · ${REFRESH_SEC}s` : `${secs}s ago · ${next}s`
  }

  // ── Init ──────────────────────────────────────────────
  document.addEventListener('DOMContentLoaded', () => {
    document.getElementById('login-btn').addEventListener('click', doLogin)
    document.getElementById('secret-input').addEventListener('keypress', e => e.key === 'Enter' && doLogin())
    document.getElementById('logout-btn').addEventListener('click', doLogout)
    document.getElementById('maint-btn').addEventListener('click', toggleMaintenance)

    const mockBtn = document.getElementById('mock-btn')
    if (mockBtn) {
      if (mockMode) {
        mockBtn.classList.replace('btn-green', 'btn-blue')
        mockBtn.textContent = 'Disable Mock Data'
      }
      mockBtn.addEventListener('click', () => {
        mockMode = !mockMode
        sessionStorage.setItem('sk_mock', mockMode)
        toast(mockMode ? 'Mock Data Enabled' : 'Mock Data Disabled', mockMode ? 'info' : 'success')
        
        if (mockMode) {
          mockBtn.classList.replace('btn-green', 'btn-blue')
          mockBtn.textContent = 'Disable Mock Data'
        } else {
          mockBtn.classList.replace('btn-blue', 'btn-green')
          mockBtn.textContent = 'Enable Mock Data'
        }
        switchTab(currentTab)
      })
    }

    document.querySelectorAll('nav button').forEach(b => {
      b.addEventListener('click', () => {
        if (b.id === 'nav-reports') document.getElementById('pending-count').style.display = 'none'
        switchTab(b.dataset.tab)
      })
    })

    // Modal close on backdrop
    document.getElementById('modal-overlay').addEventListener('click', e => {
      if (e.target === document.getElementById('modal-overlay')) closeModal()
    })

    // Auto-login if session exists
    if (secret) {
      document.getElementById('login').style.display = 'none'
      document.getElementById('app').style.display = 'block'
      loadHealth()
      loadMaintenance()
      switchTab('overview')
      startAutoRefresh()
    }

    document.getElementById('refresh-btn').addEventListener('click', () => {
      loadHealth()
      refreshCurrentTab()
    })
  })
