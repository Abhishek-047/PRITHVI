# PRITHVI Documentation & Memory System

This directory is the persistent memory and specification system for **PRITHVI** (Planetary Resilience & Intelligent Terrain-Hazard Visualization & Intervention).

## Mandatory Reading Order for Agents
1. `docs/agent.md` — Chronological log of agent sessions, bootstrap state, and handoff notes.
2. `docs/state.json` — Machine-readable project state (current phase, active tasks, blockers, environment status).
3. `docs/tasks.md` — Master task backlog (`P1-01` .. `P10-xx`) with acceptance criteria and dependencies.

## Document Index
- **Product & Architecture**: `prd.md`, `architecture.md`, `decisions.md`
- **Data & Science**: `data_sources.md`, `models.md`, `hazard_methods.md`, `safepath.md`
- **Engineering & Ops**: `api.md`, `aws.md`, `cost.md`, `security.md`, `testing.md`, `troubleshooting.md`, `tooling.md`, `runbook.md`, `compliance.md`
- **UI & Presentation**: `design_system.md`, `demo_script.md`, `writeup.md`, `changelog.md`

## Rules
- Keep `docs/state.json` and `docs/tasks.md` synchronized whenever a task starts, blocks, or completes.
- Record all architectural decisions in `docs/decisions.md` with context, alternatives, and consequences.
- Never store secrets, API keys, or credentials in `docs/`.
