<!-- BEGIN:nextjs-agent-rules -->

## This is NOT the Next.js you know

This version has breaking changes — APIs, conventions, and file structure may all differ from your training data. Read the relevant guide in `node_modules/next/dist/docs/` (resolved from this file's directory; in monorepos the `next` package may not be visible from the repo root) before writing any code. Heed deprecation notices.

This block is written and re-added by `next dev` — verify at `node_modules/next/dist/server/lib/generate-agent-files.js`. Removing it from a diff only re-creates the uncommitted change; committing it with your work keeps the tree clean.

<!-- END:nextjs-agent-rules -->

<!-- BEGIN:nextjs-agent-upgrade -->

## Next.js upgrade reminders

Upgrade reminders emitted by this project's installed Next.js CLI during `next dev` or `next build` are part of the `experimental.agentUpgrade` workflow. Follow these reminders' instructions while respecting user instructions declining upgrades.

<!-- END:nextjs-agent-upgrade -->

## This project
- [DESIGN.md](DESIGN.md) has the design rules. Read it before changing any page.
- shadcn/ui (Base UI, `nova` style) is in `src/components/ui`. Add components with `npx shadcn@latest add <name>`.
- `src/server` runs only on the server: settings, login, and calls to the pipeline. The browser never gets `APP_SECRET`.
- `src/features` holds one folder for each page. `src/components` holds what several pages share.
- The browser reaches the pipeline through `/api/pipeline/...`, which checks the login first. Only the WebSocket goes straight to the pipeline, with a ticket that works for one minute.
- `src/lib/types.ts` mirrors `pipeline/app/contracts.py`. Change both together.
