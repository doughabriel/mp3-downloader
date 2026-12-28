## Repository Graph Guidance

- Before opening any source file, run the Graphify knowledge‑graph.
- Use the generated `graphify-out/graph.json` (or the HTML report) to locate symbols, entry points, and dependencies.
- This reduces token consumption: ask Claude Code to query the graph instead of loading whole files.
- Keep the graph up‑to‑date by re‑running `graphify extract . --code-only` after structural changes.
