# Car Rental Management System

CENG454 Database Applications · Fall 2026–2027

A planned PyQt6 desktop application for a multi-branch car rental company. The proposed workflows cover vehicle availability, reservations, pickup, return, maintenance, extras, receipts, reporting and administration.

**Phase 02 is complete.** The reviewed design is documented. There is no runnable desktop entry point, deployed schema, seed loader or authentication implementation yet. Phase 03 requires explicit approval.

Start with [project status](docs/PROJECT_STATUS.md), [decisions](docs/DESIGN_DECISIONS.md), [relational schema](docs/RELATIONAL_SCHEMA.md) and the [Turkish review report](docs/PHASE_02_REPORT.md). Open the [editable diagram](docs/ER_DIAGRAM.drawio) in diagrams.net or [view the SVG](docs/ER_DIAGRAM.svg).

## Project guide

- Read the [proposal](docs/project-proposal.pdf) and [mandatory Admin addendum](docs/ADDITIONAL_REQUIREMENTS.md). The shared proposal uses team labels and omits student IDs. Keep the original in the ignored local docs/private/ directory.
- Review the [requirements and decisions](docs/REQUIREMENTS.md), [architecture](docs/ARCHITECTURE.md), [database design](docs/DATABASE_DESIGN.md) and [phased plan](docs/IMPLEMENTATION_PLAN.md).
- Follow [engineering instructions](AGENTS.md). The team uses VS Code, Git and GitHub, diagrams.net for the ER model and PostgreSQL 17 psql for future handwritten setup scripts.

| Path | Purpose |
|---|---|
| `app/ui/` | PyQt6 views and controllers |
| `app/services/` | Use cases, authorization and transaction boundaries |
| `app/repositories/` | Handwritten parameterized queries and row mapping |
| `app/db/` | Psycopg 3 infrastructure |
| `sql/` and `sql/migrations/` | Future baseline SQL and ordered upgrades |
| `scripts/` | Future setup, bootstrap and synthetic data utilities |
| `tests/` | Python unittest and PostgreSQL integration tests |
| `docs/` | Source documents and technical design |

## Existing Windows environment

Use PowerShell at the repository root with the existing Python 3.14 virtual environment. No installation or database access is needed for the design checks below. [requirements.txt](requirements.txt) pins the observed direct dependencies, including the Psycopg binary extra, Faker and Ruff. Python provides unittest. The planned Argon2id implementation needs `argon2-cffi`. It is absent from the environment and the pins. Review and approve it before installation in the authentication phase.

[.env.example](.env.example) describes the future environment contract. When database work is approved, use process environment variables or copy the template to an ignored local `.env` if one does not exist. Supply `DB_USER` and `DB_PASSWORD` privately. An empty value is a placeholder and must fail validation. Never put credentials in tracked files.

| Purpose | Host | Port | Database variable | Database | User |
|---|---|---|---|---|---|
| Development | localhost | 5433 | DB_NAME | car_rental_dev | DB_USER |
| Tests | localhost | 5433 | TEST_DB_NAME | car_rental_test | DB_USER |

Both targets use PostgreSQL 17. Do not use or reconfigure PostgreSQL 14. Test setup must reject any other database. Application roles are separate from the PostgreSQL user.

## Local checks

```powershell
.\.venv\Scripts\python.exe -B --version
.\.venv\Scripts\ruff.exe check --no-cache .
.\.venv\Scripts\ruff.exe format --check --no-cache .
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
git status --short --untracked-files=all
```

The Phase 02 skeleton contains no executable tests. Empty discovery is expected only for the skeleton. Functional and database tests belong to later phases. Do not run setup or migration scripts during initialization.
