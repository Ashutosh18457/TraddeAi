# TradeKavach AI — Project Structure

```text
tradekavach-ai/
├── .github/
│   └── workflows/
│       └── devsecops.yml               # Bandit, pip-audit, pytest, npm audit & Trivy
├── backend/
│   ├── alembic/                        # Versioned schema migrations (0001..0006)
│   ├── app/
│   │   ├── adapters/                   # Broker & market-data capability adapters
│   │   ├── api/
│   │   │   ├── deps.py                 # Auth & tenant-isolation dependencies
│   │   │   └── routes/                 # /api/v1 REST endpoints by module
│   │   ├── core/                       # Config, SQLAlchemy DB, Fernet encryption, JWT, rate limits
│   │   ├── models/                     # ORM entities
│   │   ├── schemas/                    # Pydantic validation schemas
│   │   ├── services/
│   │   │   ├── behaviour/              # Phase 2: TradingMirror AI
│   │   │   ├── options/                # Phase 4: OptionLens AI
│   │   │   ├── reports/                # Phase 5: TradeReport AI
│   │   │   ├── risk/                   # Phase 3: RiskKavach
│   │   │   ├── audit.py                # Security & compliance audit trails
│   │   │   ├── charge_rules.py         # Effective-date statutory schedules
│   │   │   ├── parsers.py              # Multi-broker CSV/XLSX parser
│   │   │   ├── pdf_report.py           # ReportLab PDF builder
│   │   │   └── trueprofit.py           # Phase 1: FIFO matching & charges engine
│   │   ├── workers/                    # Background scheduled tasks
│   │   └── main.py                     # FastAPI ASGI entrypoint
│   ├── tests/
│   │   ├── conftest.py                 # Isolated SQLite & TestClient fixtures
│   │   ├── api/                        # Authenticated API & isolation tests
│   │   ├── security/                   # Upload hardening, lockout & privacy tests
│   │   └── unit/                       # TrueProfit, Risk, Options, Behaviour, Reports unit tests
│   ├── uploads/                        # Runtime user uploads (ignored except .gitkeep)
│   ├── alembic.ini
│   ├── Dockerfile
│   └── requirements.txt
├── docs/
│   ├── architecture/
│   │   └── PROJECT_STRUCTURE.md        # Directory layout guide
│   ├── operations/
│   │   └── BACKUP_AND_DISASTER_RECOVERY.md
│   ├── phases/
│   │   ├── PHASE2_REPORT.md
│   │   ├── PHASE3_REPORT.md
│   │   ├── PHASE4_REPORT.md
│   │   └── PHASE5_REPORT.md
│   └── security/
│       └── SECURITY_AUDIT_REPORT.md
├── frontend/
│   └── src/
│       ├── app/                        # Next.js 15 App Router pages
│       │   ├── ai-intelligence/        # AI Signals, Attribution & Risk Scoring
│       │   ├── dashboard/              # Overview & TrueProfit Dashboard
│       │   ├── login/
│       │   ├── option-lens/            # Black-Scholes Greeks, Payoff & Scenarios
│       │   ├── register/
│       │   ├── reset-password/
│       │   ├── risk-kavach/            # Risk Rules, Loss Limits & Cooldown Timer
│       │   ├── terminal/               # Trading Terminal & Pre-Trade Simulator
│       │   ├── trade-report/           # Executive Reports & PDF/CSV/XLSX Exports
│       │   └── trading-mirror/         # Behavioural Diagnostics & Journal
│       ├── components/
│       │   ├── charts/                 # CandlestickChart, EquityCurveChart, PayoffChart
│       │   ├── dashboard/              # KpiCard, ChargesBreakdown, TradesTable, Journal, UploadModal
│       │   └── layout/                 # AppShell, Navbar, DisclaimerBanner
│       └── lib/
│           ├── api.ts                  # Typed REST client
│           └── types.ts                # Shared TypeScript interfaces
├── scripts/
│   ├── run-tests.ps1                   # Full Windows verification runner
│   └── start-dev.ps1                   # Windows dual-server dev launcher
├── .env.example
├── .gitignore
├── docker-compose.prod.yml
├── docker-compose.yml
└── README.md
```
