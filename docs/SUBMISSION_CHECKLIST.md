# Submission checklist (tick only after verifying)

## Repository
- [ ] Created after the competition brief unlocked
- [ ] Public before submission
- [ ] Genuine, descriptive commits across five development days; none backdated
- [ ] No secrets in current files (gitleaks)
- [ ] No secrets in Git history (gitleaks)
- [ ] Dataset excluded unless redistribution is explicitly permitted

## Application
- [ ] Public URL works in an incognito window
- [ ] Demo login works (seeded accounts, no personal credentials)
- [ ] All mandatory functionality tested

## Contract
- [x] `POST /api/eval/token` preserved and verified locally (re-check on deployment)
- [ ] `/mcp` preserved and verified
- [ ] search_restaurants
- [ ] get_menu
- [ ] add_to_cart
- [ ] view_cart
- [ ] preview_order
- [ ] place_order
- [ ] track_order
- [ ] cancel_order

## Documentation
- [ ] README complete
- [ ] `.env.example` has placeholders only
- [ ] AI usage log complete with human review
- [ ] ARCHITECTURE.md diagrams, data model and trade-offs match the code
- [ ] Actual evaluation results documented

## Phase 2 status
- README, DATABASE.md, ARCHITECTURE.md: updated, awaiting human review
- Tests: 45 passed in Claude's environment with the official dataset; not yet run by the team
- Dataset import: 120 restaurants and 3,000 dishes verified in Claude's environment
- Secret hygiene: ignore rules and placeholders in place; Gitleaks not yet run

## Phase 3 status
- Commerce API, carts, tracking, simulator: implemented; 116 tests passed in Claude's environment,
  not yet run by the team
- MCP tools, order confirmation and placement: not implemented
- Documentation updated, awaiting human review
- Secret hygiene: only placeholders added; Gitleaks not yet run

## Phase 4 status
- [x] Safety engine, budgets, preview, approval, placement and tests written
- [ ] Migration 0004 applied and suite passing on PostgreSQL 16
- [ ] Concurrent placement verified on PostgreSQL
- [ ] Delivery fee confirmed
- [ ] Human review
