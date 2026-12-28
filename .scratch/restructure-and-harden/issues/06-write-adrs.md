# 06: Write ADRs 0002–0008

**What to build:** Record the agreed decisions as ADRs in `docs/adr/`, in the style of ADR 0001 (decision paragraph, considered options, consequences). Use the domain-modeling skill conventions.

**Blocked by:** None

**Status:** ready-for-agent

**Requirements:** Spec §Decisions (D1–D23)

## Acceptance criteria

- [ ] 0002 App factory and layered package (domain → repositories → services → web/CLI), import rules between layers
- [ ] 0003 SQLAlchemy 2.0 (plain, not Flask-SQLAlchemy) + Alembic; ORM models separate from Pydantic schemas; portable SQL so PostgreSQL can follow (D4, D10)
- [ ] 0004 Remove Elasticsearch; the database is the only search store (D2)
- [ ] 0005 Supported deployments (local now, online later) and the security model: CSRF, CSP, uploads, rate limits, login, local single-user mode (D3, D11)
- [ ] 0006 Pydantic at the boundaries and uv as the only package manager (D5)
- [ ] 0007 Multi-user ownership: owned vs. shared tables, owner-scoped repositories, public card pages, how ownership is introduced (D9, D21)
- [ ] 0008 Compliance with the Scryfall API rules and the Wizards Fan Content Policy as hard requirements C1–C14, and how they are checked (D14)
- [ ] Each ADR links to the spec and, where relevant, to the terms document
- [ ] `uv run pytest` passes (no existing test removed unless this ticket says so)
- [ ] Docs affected by this ticket are updated in the same change (spec §Docs)
- [ ] Complies with C1–C14 (spec §Compliance); no new violation introduced

## Comments

