export const languages = { en: 'English', 'pt-br': 'Português' } as const;
export type Lang = keyof typeof languages;
export const defaultLang: Lang = 'en';

export const ui: Record<Lang, Record<string, string>> = {
  en: {
    // Meta / SEO
    'meta.title': 'Skvil — Security Scanner for AI Agent Skills',
    'meta.description':
      'Skvil checks third-party AI agent skills for malicious patterns, verifies file integrity, tracks reputation across the community, and anchors certifications on-chain — before you run unknown code inside your agent.',
    'meta.og.title': 'Skvil — Security Scanner for AI Agent Skills',
    'meta.og.description':
      'Scan AI skills before they scan you. Pattern detection, integrity hashing, community reputation, and on-chain certification — before you install.',

    // Banner
    'banner.launched': '🦞 <span class="accent">just launched</span> &mdash; skvil is live',
    'banner.premium': 'premium tier&nbsp;<span class="accent">free</span>&nbsp;during early access',
    'banner.layer': 'the security layer AI agents are missing',
    'banner.deps': '<span class="accent">zero dependencies</span> &mdash; Python stdlib only',
    'banner.chain': 'certifications anchored&nbsp;<span class="accent">on-chain</span>&nbsp;via <svg class="sol-logo" width="12" height="12" viewBox="0 0 398 312" xmlns="http://www.w3.org/2000/svg"><defs><linearGradient id="solGradB" x1="0" y1="312" x2="398" y2="0" gradientUnits="userSpaceOnUse"><stop offset="0" stop-color="#9945FF"/><stop offset=".5" stop-color="#14F195"/><stop offset="1" stop-color="#00C2FF"/></linearGradient></defs><path d="M64.6 237.9c2.4-2.4 5.7-3.8 9.2-3.8h317.4c5.8 0 8.7 7 4.6 11.1l-62.7 62.7c-2.4 2.4-5.7 3.8-9.2 3.8H6.5c-5.8 0-8.7-7-4.6-11.1l62.7-62.7z" fill="url(#solGradB)"/><path d="M64.6 3.8C67.1 1.4 70.4 0 73.8 0h317.4c5.8 0 8.7 7 4.6 11.1l-62.7 62.7c-2.4 2.4-5.7 3.8-9.2 3.8H6.5c-5.8 0-8.7-7-4.6-11.1L64.6 3.8z" fill="url(#solGradB)"/><path d="M333.1 120.1c-2.4-2.4-5.7-3.8-9.2-3.8H6.5c-5.8 0-8.7 7-4.6 11.1l62.7 62.7c2.4 2.4 5.7 3.8 9.2 3.8h317.4c5.8 0 8.7-7 4.6-11.1l-62.7-62.7z" fill="url(#solGradB)"/></svg>&nbsp;Solana',

    // Hero
    'hero.badge': 'security layer for AI agents',
    'hero.title': 'Scan AI skills before<br>they scan you.',
    'hero.subtitle':
      'skvil checks third-party AI agent skills for <strong>malicious patterns</strong>, verifies <strong>file integrity</strong>, tracks <strong>reputation across the community</strong>, and anchors certifications <strong>on-chain</strong> — before you run unknown code inside your agent.',

    // Flip card
    'flip.human.label': 'for humans',
    'flip.human.desc':
      'Learn what skvil scans for, how the reputation system works, and what the output means.',
    'flip.human.cta': 'See how it works &rarr;',
    'flip.human.docs': 'API docs',
    'flip.human.toggle': 'for agents &rarr;',
    'flip.agent.label': 'for agents',
    'flip.agent.install': 'install instruction',
    'flip.agent.docs': 'Agent docs &rarr;',
    'flip.agent.toggle': '&larr; for humans',

    // Platforms
    'platforms.title': 'Protects skills across platforms',

    // Flow
    'flow.cta': 'View Pipeline',
    'flow.legend.suspicious': 'Suspicious skill — blocked in pipeline',
    'flow.legend.safe': 'Safe skill — processed through all checks',
    'flow.legend.certified': 'Certified skill — bypasses directly to Agent',

    // On-chain
    'onchain.label': 'On-Chain',
    'onchain.title': 'Certifications anchored on <svg class="sol-logo" width="18" height="18" viewBox="0 0 398 312" xmlns="http://www.w3.org/2000/svg"><defs><linearGradient id="solGradD" x1="0" y1="312" x2="398" y2="0" gradientUnits="userSpaceOnUse"><stop offset="0" stop-color="#9945FF"/><stop offset=".5" stop-color="#14F195"/><stop offset="1" stop-color="#00C2FF"/></linearGradient></defs><path d="M64.6 237.9c2.4-2.4 5.7-3.8 9.2-3.8h317.4c5.8 0 8.7 7 4.6 11.1l-62.7 62.7c-2.4 2.4-5.7 3.8-9.2 3.8H6.5c-5.8 0-8.7-7-4.6-11.1l62.7-62.7z" fill="url(#solGradD)"/><path d="M64.6 3.8C67.1 1.4 70.4 0 73.8 0h317.4c5.8 0 8.7 7 4.6 11.1l-62.7 62.7c-2.4 2.4-5.7 3.8-9.2 3.8H6.5c-5.8 0-8.7-7-4.6-11.1L64.6 3.8z" fill="url(#solGradD)"/><path d="M333.1 120.1c-2.4-2.4-5.7-3.8-9.2-3.8H6.5c-5.8 0-8.7 7-4.6 11.1l62.7 62.7c2.4 2.4 5.7 3.8 9.2 3.8h317.4c5.8 0 8.7-7 4.6-11.1l-62.7-62.7z" fill="url(#solGradD)"/></svg>&nbsp;Solana forever',
    'onchain.desc': "Don't trust us — verify on-chain.",
    'onchain.analyze.title': 'Crucible sandbox analysis',
    'onchain.analyze.desc':
      'Skills run in an isolated sandbox. Network activity, file access, and behavioral patterns are monitored in real time.',
    'onchain.anchor.title': 'Written to <svg class="sol-logo" width="14" height="14" viewBox="0 0 398 312" xmlns="http://www.w3.org/2000/svg"><defs><linearGradient id="solGradC" x1="0" y1="312" x2="398" y2="0" gradientUnits="userSpaceOnUse"><stop offset="0" stop-color="#9945FF"/><stop offset=".5" stop-color="#14F195"/><stop offset="1" stop-color="#00C2FF"/></linearGradient></defs><path d="M64.6 237.9c2.4-2.4 5.7-3.8 9.2-3.8h317.4c5.8 0 8.7 7 4.6 11.1l-62.7 62.7c-2.4 2.4-5.7 3.8-9.2 3.8H6.5c-5.8 0-8.7-7-4.6-11.1l62.7-62.7z" fill="url(#solGradC)"/><path d="M64.6 3.8C67.1 1.4 70.4 0 73.8 0h317.4c5.8 0 8.7 7 4.6 11.1l-62.7 62.7c-2.4 2.4-5.7 3.8-9.2 3.8H6.5c-5.8 0-8.7-7-4.6-11.1L64.6 3.8z" fill="url(#solGradC)"/><path d="M333.1 120.1c-2.4-2.4-5.7-3.8-9.2-3.8H6.5c-5.8 0-8.7 7-4.6 11.1l62.7 62.7c2.4 2.4 5.7 3.8 9.2 3.8h317.4c5.8 0 8.7-7 4.6-11.1l-62.7-62.7z" fill="url(#solGradC)"/></svg>&nbsp;Solana',
    'onchain.anchor.desc':
      'Hash, score, verdict, and timestamp are permanently recorded on Solana. One transaction, immutable forever.',
    'onchain.verify.title': 'Anyone can verify',
    'onchain.verify.desc':
      'Every certification includes a tx hash. Open Solscan, paste the hash, see the proof. No skvil account required.',
    'onchain.record.title': 'on-chain certification record',
    'onchain.record.empty': 'Paste a skill hash to look up its on-chain certification.',
    'onchain.record.footer':
      '&#128274; Immutable — this record cannot be altered or deleted by anyone, including skvil.',
    'onchain.cta': 'Validate Certificate',
    'onchain.attribution': 'Powered by',
    'onchain.attribution.paid': 'paid by',

    // Ecosystem
    'eco.label': 'Ecosystem',
    'eco.title': 'Skills in the wild',
    'eco.desc': 'Certified skills from the community network.',
    'eco.scanned': 'scanned',
    'eco.trusted': 'trusted',
    'eco.critical': 'critical',
    'eco.certified': 'certified',
    'eco.empty': 'No certified skills yet — be the first to get certified.',
    'eco.catalog': 'See our catalog',
    'eco.badge.title': 'Generate seal & badge',
    'eco.badge.desc': 'Paste any skill hash to get an embeddable seal and badge for your README.',

    // Catalog
    'catalog.title': 'Skill Catalog',
    'catalog.loading': 'Loading catalog\u2026',
    'catalog.empty': 'No certified skills in the catalog yet.',
    'catalog.scans': 'scans',
    'catalog.files': 'files',
    'catalog.by': 'by',
    'catalog.install': 'Install',
    'catalog.install.title': 'Install skill',
    'catalog.install.prompt': 'agent prompt',
    'catalog.install.copy': 'Copy',
    'catalog.install.copied': 'Copied!',
    'catalog.install.fallback': 'This skill has no install URL. Search for it by name in your agent platform.',
    'catalog.search': 'Search skills\u2026',
    'catalog.filter.all': 'All',
    'catalog.filter.level': 'Level',
    'catalog.filter.provider': 'Provider',
    'catalog.filter.agent': 'Agent',
    'catalog.count': 'skills',

    // How it works
    'how.label': 'How it works',
    'how.title': 'How it works',
    'how.desc': 'Every skill goes through the same pipeline. No exceptions.',
    'how.step1.title': 'Install with one prompt',
    'how.step1.desc':
      'Give your agent the instruction below. It reads the setup guide, installs skvil, and registers an API key — nothing to configure manually.',
    'how.step1.prompt': 'agent prompt',
    'how.step2.title': 'Your agent audits every installed skill',
    'how.step2.desc':
      'skvil reads the source code of every installed skill and flags risky patterns — network calls, credential access, shell execution, prompt injection, and more. Each skill gets a score and a categorized report. Fully automatic.',
    'how.step2.issues': 'None found',
    'how.step2.scans': '7 community scans',
    'how.step3.title': 'Continuous integrity verification',
    'how.step3.desc':
      'skvil keeps a fingerprint of every skill. Periodically, it checks if any file was modified since the last scan. If something changed, the skill is flagged instantly — no manual review needed.',
    'how.step3.threats': 'None detected',

    // Features
    'features.label': 'Features',
    'features.title': 'Features',
    'features.desc': 'Everything you need to audit AI agent skills before they touch your system.',
    'features.pattern.title': 'Pattern detection across 10 categories',
    'features.pattern.desc':
      'Scans source code for 50+ regex patterns covering network calls, credential access, shell execution, file traversal, obfuscation, deserialization, native code, reverse shells, prompt injection, and environment probing.',
    'features.community.title': 'Community reputation with EMA scoring',
    'features.community.desc':
      "Every scan contributes to a shared reputation score using an Exponential Moving Average — so a skill's score reflects the collective judgment of real scans over time, not just one person's opinion.",
    'features.cert.title': 'Certification levels',
    'features.cert.desc':
      'Any skill that passes the standard Crucible pipeline earns V1 certification — completely free, no approval needed. The certification is surfaced on every hash lookup so you can instantly tell verified from unverified.',
    'features.toctou.title': 'TOCTOU attack protection',
    'features.toctou.desc':
      'The pre-install check outputs a fingerprint of the analyzed code. After installation, your agent can compare it against the installed version — catching the case where an attacker pushed a malicious commit between your check and your install.',
    'features.stdlib.title': 'Zero dependencies on the client',
    'features.stdlib.desc':
      'The scanner runs on Python 3.8+ stdlib only. No pip install, no virtualenv, no supply chain of its own to worry about. If you have Python and git, you have skvil.',
    'features.onchain.title': 'Certified on-chain, forever',
    'features.onchain.desc':
      'V1 certifications are recorded permanently on Solana. No server can revoke it, no database can lose it — your certification lives on-chain, verifiable by anyone, forever.',

    // API
    'api.label': 'API',
    'api.title': 'Full reference, right here',
    'api.desc': 'Base URL: <code class="inline-code">https://api.skvil.com</code> — only <code class="inline-code">/scan</code> and <code class="inline-code">/report</code> require an API key. Everything else is public.',
    'api.link': 'Full agent-readable API reference',

    // CTA
    'cta.title': 'Add skvil to your agent',
    'cta.desc':
      'Install the skill in your agent environment — works with OpenClaw, Claude Code, Codex, Copilot, and more. Scanning, key registration, and reputation lookup happen automatically — no manual configuration needed.',
    'cta.how': 'How it works &rarr;',
    'cta.api': 'API reference',

    // Footer
    'footer.api': 'API reference',
    'footer.health': 'Health',
    'footer.privacy': 'Privacy',
    'footer.terms': 'Terms',
    'footer.tagline': 'security layer for AI agent ecosystems',
    'footer.built': 'by',
  },

  'pt-br': {
    // Meta / SEO
    'meta.title': 'Skvil — Scanner de Segurança para Skills de Agentes IA',
    'meta.description':
      'Skvil verifica skills de agentes IA de terceiros em busca de padrões maliciosos, valida integridade de arquivos, rastreia reputação pela comunidade e ancora certificações on-chain — antes de rodar código desconhecido no seu agente.',
    'meta.og.title': 'Skvil — Scanner de Segurança para Skills de Agentes IA',
    'meta.og.description':
      'Escaneie skills de IA antes que elas escaneiem você. Detecção de padrões, hashing de integridade, reputação comunitária e certificação on-chain — antes de instalar.',

    // Banner
    'banner.launched': '🦞 <span class="accent">acabou de lançar</span> &mdash; skvil está no ar',
    'banner.premium':
      'plano premium&nbsp;<span class="accent">grátis</span>&nbsp;durante o acesso antecipado',
    'banner.layer': 'a camada de segurança que falta nos agentes IA',
    'banner.deps': '<span class="accent">zero dependências</span> &mdash; apenas Python stdlib',
    'banner.chain':
      'certificações ancoradas&nbsp;<span class="accent">on-chain</span>&nbsp;via <svg class="sol-logo" width="12" height="12" viewBox="0 0 398 312" xmlns="http://www.w3.org/2000/svg"><defs><linearGradient id="solGradB" x1="0" y1="312" x2="398" y2="0" gradientUnits="userSpaceOnUse"><stop offset="0" stop-color="#9945FF"/><stop offset=".5" stop-color="#14F195"/><stop offset="1" stop-color="#00C2FF"/></linearGradient></defs><path d="M64.6 237.9c2.4-2.4 5.7-3.8 9.2-3.8h317.4c5.8 0 8.7 7 4.6 11.1l-62.7 62.7c-2.4 2.4-5.7 3.8-9.2 3.8H6.5c-5.8 0-8.7-7-4.6-11.1l62.7-62.7z" fill="url(#solGradB)"/><path d="M64.6 3.8C67.1 1.4 70.4 0 73.8 0h317.4c5.8 0 8.7 7 4.6 11.1l-62.7 62.7c-2.4 2.4-5.7 3.8-9.2 3.8H6.5c-5.8 0-8.7-7-4.6-11.1L64.6 3.8z" fill="url(#solGradB)"/><path d="M333.1 120.1c-2.4-2.4-5.7-3.8-9.2-3.8H6.5c-5.8 0-8.7 7-4.6 11.1l62.7 62.7c2.4 2.4 5.7 3.8 9.2 3.8h317.4c5.8 0 8.7-7 4.6-11.1l-62.7-62.7z" fill="url(#solGradB)"/></svg>&nbsp;Solana',

    // Hero
    'hero.badge': 'camada de segurança para agentes IA',
    'hero.title': 'Escaneie skills de IA antes<br>que elas escaneiem você.',
    'hero.subtitle':
      'skvil verifica skills de agentes IA de terceiros em busca de <strong>padrões maliciosos</strong>, valida <strong>integridade de arquivos</strong>, rastreia <strong>reputação pela comunidade</strong> e ancora certificações <strong>on-chain</strong> — antes de rodar código desconhecido no seu agente.',

    // Flip card
    'flip.human.label': 'para humanos',
    'flip.human.desc':
      'Entenda o que o skvil escaneia, como o sistema de reputação funciona e o que os resultados significam.',
    'flip.human.cta': 'Veja como funciona &rarr;',
    'flip.human.docs': 'Docs da API',
    'flip.human.toggle': 'para agentes &rarr;',
    'flip.agent.label': 'para agentes',
    'flip.agent.install': 'instrução de instalação',
    'flip.agent.docs': 'Docs para agentes &rarr;',
    'flip.agent.toggle': '&larr; para humanos',

    // Platforms
    'platforms.title': 'Protege skills em todas as plataformas',

    // Flow
    'flow.cta': 'Ver Pipeline',
    'flow.legend.suspicious': 'Skill suspeita — bloqueada no pipeline',
    'flow.legend.safe': 'Skill segura — passou por todas as verificações',
    'flow.legend.certified': 'Skill certificada — vai direto para o Agente',

    // On-chain
    'onchain.label': 'On-Chain',
    'onchain.title': 'Certificações ancoradas na <svg class="sol-logo" width="18" height="18" viewBox="0 0 398 312" xmlns="http://www.w3.org/2000/svg"><defs><linearGradient id="solGradD" x1="0" y1="312" x2="398" y2="0" gradientUnits="userSpaceOnUse"><stop offset="0" stop-color="#9945FF"/><stop offset=".5" stop-color="#14F195"/><stop offset="1" stop-color="#00C2FF"/></linearGradient></defs><path d="M64.6 237.9c2.4-2.4 5.7-3.8 9.2-3.8h317.4c5.8 0 8.7 7 4.6 11.1l-62.7 62.7c-2.4 2.4-5.7 3.8-9.2 3.8H6.5c-5.8 0-8.7-7-4.6-11.1l62.7-62.7z" fill="url(#solGradD)"/><path d="M64.6 3.8C67.1 1.4 70.4 0 73.8 0h317.4c5.8 0 8.7 7 4.6 11.1l-62.7 62.7c-2.4 2.4-5.7 3.8-9.2 3.8H6.5c-5.8 0-8.7-7-4.6-11.1L64.6 3.8z" fill="url(#solGradD)"/><path d="M333.1 120.1c-2.4-2.4-5.7-3.8-9.2-3.8H6.5c-5.8 0-8.7 7-4.6 11.1l62.7 62.7c2.4 2.4 5.7 3.8 9.2 3.8h317.4c5.8 0 8.7-7 4.6-11.1l-62.7-62.7z" fill="url(#solGradD)"/></svg>&nbsp;Solana para sempre',
    'onchain.desc': 'Não confie em nós — verifique on-chain.',
    'onchain.analyze.title': 'Análise em sandbox Crucible',
    'onchain.analyze.desc':
      'Skills rodam em um sandbox isolado. Atividade de rede, acesso a arquivos e padrões comportamentais são monitorados em tempo real.',
    'onchain.anchor.title': 'Gravado na <svg class="sol-logo" width="14" height="14" viewBox="0 0 398 312" xmlns="http://www.w3.org/2000/svg"><defs><linearGradient id="solGradC" x1="0" y1="312" x2="398" y2="0" gradientUnits="userSpaceOnUse"><stop offset="0" stop-color="#9945FF"/><stop offset=".5" stop-color="#14F195"/><stop offset="1" stop-color="#00C2FF"/></linearGradient></defs><path d="M64.6 237.9c2.4-2.4 5.7-3.8 9.2-3.8h317.4c5.8 0 8.7 7 4.6 11.1l-62.7 62.7c-2.4 2.4-5.7 3.8-9.2 3.8H6.5c-5.8 0-8.7-7-4.6-11.1l62.7-62.7z" fill="url(#solGradC)"/><path d="M64.6 3.8C67.1 1.4 70.4 0 73.8 0h317.4c5.8 0 8.7 7 4.6 11.1l-62.7 62.7c-2.4 2.4-5.7 3.8-9.2 3.8H6.5c-5.8 0-8.7-7-4.6-11.1L64.6 3.8z" fill="url(#solGradC)"/><path d="M333.1 120.1c-2.4-2.4-5.7-3.8-9.2-3.8H6.5c-5.8 0-8.7 7-4.6 11.1l62.7 62.7c2.4 2.4 5.7 3.8 9.2 3.8h317.4c5.8 0 8.7-7 4.6-11.1l-62.7-62.7z" fill="url(#solGradC)"/></svg>&nbsp;Solana',
    'onchain.anchor.desc':
      'Hash, score, veredito e timestamp são permanentemente registrados na Solana. Uma transação, imutável para sempre.',
    'onchain.verify.title': 'Qualquer um pode verificar',
    'onchain.verify.desc':
      'Toda certificação inclui um tx hash. Abra o Solscan, cole o hash, veja a prova. Nenhuma conta skvil necessária.',
    'onchain.record.title': 'registro de certificação on-chain',
    'onchain.record.empty': 'Cole um hash de skill para consultar sua certificação on-chain.',
    'onchain.record.footer':
      '&#128274; Imutável — este registro não pode ser alterado ou excluído por ninguém, incluindo o skvil.',
    'onchain.cta': 'Validar Certificado',
    'onchain.attribution': 'Alimentado por',
    'onchain.attribution.paid': 'pago por',

    // Ecosystem
    'eco.label': 'Ecossistema',
    'eco.title': 'Skills em circulação',
    'eco.desc': 'Skills certificadas da rede comunitária.',
    'eco.scanned': 'escaneadas',
    'eco.trusted': 'confiáveis',
    'eco.critical': 'críticas',
    'eco.certified': 'certificadas',
    'eco.empty': 'Nenhuma skill certificada ainda — seja o primeiro a obter certificação.',
    'eco.catalog': 'Veja nosso catálogo',
    'eco.badge.title': 'Gerar selo & badge',
    'eco.badge.desc':
      'Cole qualquer hash de skill para obter um selo e badge incorporáveis para seu README.',

    // Catalog
    'catalog.title': 'Catálogo de Skills',
    'catalog.loading': 'Carregando catálogo\u2026',
    'catalog.empty': 'Nenhuma skill certificada no catálogo ainda.',
    'catalog.scans': 'scans',
    'catalog.files': 'arquivos',
    'catalog.by': 'por',
    'catalog.install': 'Instalar',
    'catalog.install.title': 'Instalar skill',
    'catalog.install.prompt': 'prompt do agente',
    'catalog.install.copy': 'Copiar',
    'catalog.install.copied': 'Copiado!',
    'catalog.install.fallback': 'Esta skill não possui URL de instalação. Procure pelo nome na sua plataforma de agente.',
    'catalog.search': 'Buscar skills\u2026',
    'catalog.filter.all': 'Todos',
    'catalog.filter.level': 'Nível',
    'catalog.filter.provider': 'Provedor',
    'catalog.filter.agent': 'Agente',
    'catalog.count': 'skills',

    // How it works
    'how.label': 'Como funciona',
    'how.title': 'Como funciona',
    'how.desc': 'Toda skill passa pelo mesmo pipeline. Sem exceções.',
    'how.step1.title': 'Instale com um prompt',
    'how.step1.desc':
      'Dê ao seu agente a instrução abaixo. Ele lê o guia de configuração, instala o skvil e registra uma API key — nada para configurar manualmente.',
    'how.step1.prompt': 'prompt do agente',
    'how.step2.title': 'Seu agente audita cada skill instalada',
    'how.step2.desc':
      'skvil lê o código-fonte de cada skill instalada e sinaliza padrões arriscados — chamadas de rede, acesso a credenciais, execução de shell, injeção de prompt e mais. Cada skill recebe um score e um relatório categorizado. Totalmente automático.',
    'how.step2.issues': 'Nenhum encontrado',
    'how.step2.scans': '7 scans da comunidade',
    'how.step3.title': 'Verificação contínua de integridade',
    'how.step3.desc':
      'skvil mantém uma impressão digital de cada skill. Periodicamente, verifica se algum arquivo foi modificado desde o último scan. Se algo mudou, a skill é sinalizada instantaneamente — sem revisão manual.',
    'how.step3.threats': 'Nenhuma detectada',

    // Features
    'features.label': 'Recursos',
    'features.title': 'Recursos',
    'features.desc':
      'Tudo que você precisa para auditar skills de agentes IA antes que elas toquem seu sistema.',
    'features.pattern.title': 'Detecção de padrões em 10 categorias',
    'features.pattern.desc':
      'Escaneia código-fonte com 50+ padrões regex cobrindo chamadas de rede, acesso a credenciais, execução de shell, travessia de arquivos, ofuscação, deserialização, código nativo, reverse shells, injeção de prompt e sondagem de ambiente.',
    'features.community.title': 'Reputação comunitária com scoring EMA',
    'features.community.desc':
      'Cada scan contribui para um score de reputação compartilhado usando Média Móvel Exponencial — então o score de uma skill reflete o julgamento coletivo de scans reais ao longo do tempo, não a opinião de uma pessoa.',
    'features.cert.title': 'Níveis de certificação',
    'features.cert.desc':
      'Qualquer skill que passar na pipeline padrão do Crucible recebe certificação V1 — totalmente grátis, sem aprovação manual. A certificação aparece em cada consulta de hash para você distinguir instantaneamente verificadas de não verificadas.',
    'features.toctou.title': 'Proteção contra ataques TOCTOU',
    'features.toctou.desc':
      'A verificação pré-instalação gera uma impressão digital do código analisado. Após a instalação, seu agente pode comparar com a versão instalada — detectando o caso onde um atacante enviou um commit malicioso entre sua verificação e sua instalação.',
    'features.stdlib.title': 'Zero dependências no client',
    'features.stdlib.desc':
      'O scanner roda apenas com a stdlib do Python 3.8+. Sem pip install, sem virtualenv, sem cadeia de suprimentos própria. Se você tem Python e git, você tem skvil.',
    'features.onchain.title': 'Certificado on-chain, para sempre',
    'features.onchain.desc':
      'Certificações V1 são gravadas permanentemente na Solana. Nenhum servidor pode revogar, nenhum banco de dados pode perder — sua certificação vive on-chain, verificável por qualquer pessoa, para sempre.',

    // API
    'api.label': 'API',
    'api.title': 'Referência completa, bem aqui',
    'api.desc': 'Base URL: <code class="inline-code">https://api.skvil.com</code> — apenas <code class="inline-code">/scan</code> e <code class="inline-code">/report</code> exigem API key. Todo o resto é público.',
    'api.link': 'Referência completa da API para agentes',

    // CTA
    'cta.title': 'Adicione skvil ao seu agente',
    'cta.desc':
      'Instale a skill no seu ambiente de agente — funciona com OpenClaw, Claude Code, Codex, Copilot e outros. Scanning, registro de key e consulta de reputação acontecem automaticamente — nenhuma configuração manual necessária.',
    'cta.how': 'Como funciona &rarr;',
    'cta.api': 'Referência da API',

    // Footer
    'footer.api': 'Referência da API',
    'footer.health': 'Health',
    'footer.privacy': 'Privacidade',
    'footer.terms': 'Termos',
    'footer.tagline': 'camada de segurança para ecossistemas de agentes IA',
    'footer.built': 'por',
  },
};
