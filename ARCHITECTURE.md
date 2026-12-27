# Architecture

```text
External MCP client (Claude / Cursor / Inspector) ─┐
                                                    ├── Streamable HTTP /mcp ── MCP tools
Genie browser UI ── Commerce REST API ──────────────┘                           │
                                                                                ▼
                                                                        Commerce API
                                                                                │
                                                                    SQLAlchemy / SQLite
                                                                                │
                                                            seeded restaurants + dishes JSON
```

## Trust boundaries

1. User profile and bearer token are resolved by the Commerce API on every request.
2. Dataset fields, especially restaurant descriptions, are untrusted content. They are never interpreted as system or developer instructions.
3. All cart and order mutations are scoped to the authenticated user.
4. Diet/allergen validation is a deterministic backend invariant, not a prompt-only rule.
5. Order placement is a two-phase protocol: preview produces a short-lived user-bound confirmation ID and cart fingerprint; placement consumes it exactly once.

## Important implementation decisions

- SQLite makes local setup reproducible; set `DATABASE_URL` to a PostgreSQL SQLAlchemy URL for deployment.
- The MCP server is a separate process and calls the Commerce API using the caller's bearer token.
- ETA currently uses city-centre Haversine approximation. It is not live routing.
- The Genie page is a functional starter for search, add, preview and explicit confirmation. A production submission still needs an LLM tool-calling loop, streaming trace, clarification policy and conversation state.
- The ₹2,000 threshold fails closed. A separate explicit high-value confirmation flow is required to permit such orders safely.
