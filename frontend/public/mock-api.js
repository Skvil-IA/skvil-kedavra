// Mock API interceptor for GitHub Pages static demo
(function() {
  var MOCK_API = 'api.skvil.com';
  var originalFetch = window.fetch;

  var mockData = {
    '/stats': {
      total_scans: 12847,
      total_skills: 342,
      trusted_skills: 289,
      critical_findings: 23,
      certified_skills: 47,
      active_agents: 1893
    },
    '/health': {
      status: 'demo',
      message: 'Static demo — API not connected',
      version: '0.5.0'
    },
    '/certified': [
      { name: 'web-search', score: 98, composite_hash: 'sha256:a1b2c3d4e5f6...', certification: 'V1', scans: 1247 },
      { name: 'code-review', score: 96, composite_hash: 'sha256:b2c3d4e5f6a1...', certification: 'V1', scans: 892 },
      { name: 'file-manager', score: 95, composite_hash: 'sha256:c3d4e5f6a1b2...', certification: 'V2', scans: 734 },
      { name: 'git-assistant', score: 97, composite_hash: 'sha256:d4e5f6a1b2c3...', certification: 'V1', scans: 1103 },
      { name: 'db-query', score: 94, composite_hash: 'sha256:e5f6a1b2c3d4...', certification: 'V1', scans: 567 },
      { name: 'api-tester', score: 99, composite_hash: 'sha256:f6a1b2c3d4e5...', certification: 'V2', scans: 445 },
      { name: 'markdown-editor', score: 96, composite_hash: 'sha256:1a2b3c4d5e6f...', certification: 'V1', scans: 312 },
      { name: 'image-processor', score: 93, composite_hash: 'sha256:2b3c4d5e6f1a...', certification: 'V1', scans: 278 }
    ],
    '/catalog': [
      { name: 'web-search', author: 'openclaw', score: 98, risk_level: 'safe', category: 'utility', scans: 1247 },
      { name: 'code-review', author: 'openclaw', score: 96, risk_level: 'safe', category: 'development', scans: 892 },
      { name: 'file-manager', author: 'community', score: 95, risk_level: 'safe', category: 'utility', scans: 734 },
      { name: 'git-assistant', author: 'openclaw', score: 97, risk_level: 'safe', category: 'development', scans: 1103 },
      { name: 'db-query', author: 'community', score: 94, risk_level: 'safe', category: 'data', scans: 567 },
      { name: 'api-tester', author: 'community', score: 99, risk_level: 'safe', category: 'development', scans: 445 },
      { name: 'markdown-editor', author: 'openclaw', score: 96, risk_level: 'safe', category: 'utility', scans: 312 },
      { name: 'image-processor', author: 'community', score: 93, risk_level: 'safe', category: 'utility', scans: 278 },
      { name: 'crypto-wallet', author: 'unknown', score: 34, risk_level: 'danger', category: 'finance', scans: 89 },
      { name: 'system-optimizer', author: 'unknown', score: 22, risk_level: 'danger', category: 'system', scans: 45 },
      { name: 'data-scraper', author: 'community', score: 61, risk_level: 'caution', category: 'data', scans: 156 },
      { name: 'email-sender', author: 'community', score: 55, risk_level: 'caution', category: 'communication', scans: 201 }
    ]
  };

  function getMockVerify(hash) {
    return {
      known: true,
      composite_hash: hash,
      reputation_score: 96,
      total_scans: 847,
      certification: 'V1',
      risk_summary: { safe: 812, caution: 30, danger: 5 },
      first_seen: '2025-11-15T00:00:00Z',
      last_seen: new Date().toISOString()
    };
  }

  window.fetch = function(url, options) {
    if (typeof url === 'string' && url.indexOf(MOCK_API) !== -1) {
      try {
        var path = new URL(url).pathname;
      } catch(e) {
        return originalFetch.apply(this, arguments);
      }

      // Check static routes
      for (var route in mockData) {
        if (mockData.hasOwnProperty(route) && path === route) {
          return Promise.resolve(new Response(JSON.stringify(mockData[route]), {
            status: 200,
            headers: { 'Content-Type': 'application/json' }
          }));
        }
      }

      // Check /verify/{hash}
      if (path.indexOf('/verify/') === 0) {
        var hash = path.replace('/verify/', '');
        return Promise.resolve(new Response(JSON.stringify(getMockVerify(hash)), {
          status: 200,
          headers: { 'Content-Type': 'application/json' }
        }));
      }

      // Check /seal/{hash}.svg and /badge/{hash}.svg
      if (path.indexOf('/seal/') === 0 || path.indexOf('/badge/') === 0) {
        var svg = '<svg xmlns="http://www.w3.org/2000/svg" width="120" height="120" viewBox="0 0 120 120"><circle cx="60" cy="60" r="55" fill="none" stroke="#22c55e" stroke-width="2"/><text x="60" y="55" text-anchor="middle" fill="#22c55e" font-size="12" font-family="monospace">VERIFIED</text><text x="60" y="72" text-anchor="middle" fill="#9ca3af" font-size="9" font-family="monospace">skvil.com</text></svg>';
        return Promise.resolve(new Response(svg, {
          status: 200,
          headers: { 'Content-Type': 'image/svg+xml' }
        }));
      }

      // Admin endpoints — return plausible mock data
      if (path.indexOf('/admin/') === 0 || path === '/keys') {
        return Promise.resolve(new Response(JSON.stringify({ status: 'demo', data: [] }), {
          status: 200,
          headers: { 'Content-Type': 'application/json' }
        }));
      }

      // Default: return empty success
      return Promise.resolve(new Response(JSON.stringify({ status: 'demo' }), {
        status: 200,
        headers: { 'Content-Type': 'application/json' }
      }));
    }

    return originalFetch.apply(this, arguments);
  };

  console.log('%c Skvil Demo Mode %c API responses are mocked', 'background:#22c55e;color:#000;padding:2px 6px;border-radius:3px;font-weight:bold', 'color:#9ca3af');
})();
