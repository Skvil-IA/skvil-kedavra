# Security Policy

## Supported Versions

| Version | Supported |
|---------|-----------|
| 0.2.x   | ✅        |
| < 0.2   | ❌        |

## Reporting a Vulnerability

**Please do not open public GitHub issues for security vulnerabilities.**

Report security issues via email: **security@skvil.com**

Include in your report:
- Description of the vulnerability and its impact
- Steps to reproduce (proof-of-concept if applicable)
- Affected component (client scanner, backend API, or deploy config)
- Suggested fix, if any

### Response Timeline

| Stage | Target |
|-------|--------|
| Acknowledgement | 48 hours |
| Initial assessment | 7 days |
| Fix or mitigation | 30 days |
| Public disclosure | After fix is deployed |

We will keep you informed at each stage. If you do not receive an acknowledgement within 48 hours, follow up via GitHub (open a blank issue mentioning you sent a security email).

## Scope

**In scope:**
- `skvil_kedavra_scan.py`, `skvil_kedavra_check.py`, `skvil_kedavra_verify.py` — client-side scanner logic
- Pattern detection bypass (techniques not caught by the scanner)
- Backend API endpoints (`/scan`, `/verify`, `/report`, `/keys`)
- Authentication/authorization flaws in the API
- Hash integrity bypass (composite hash, file hash validation)
- Deploy configuration (Nginx, Docker, TLS setup)

**Out of scope:**
- Theoretical attacks requiring physical access to the VPS
- Denial-of-service against the public API (rate limits are already enforced)
- Vulnerabilities in third-party dependencies not under our control
- Issues already documented as known limitations in `docs/OPSEC_REPORT.md`

## Safe Harbor

We consider good-faith security research conducted under this policy to be authorized. We will not pursue legal action against researchers who:

- Report vulnerabilities promptly and in good faith
- Avoid accessing, modifying, or destroying user data
- Do not disrupt production services
- Give us reasonable time to fix issues before public disclosure

Thank you for helping keep Skvil and its users safe.
