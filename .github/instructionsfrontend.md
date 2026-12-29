# Frontend Guidelines

## Setup

```bash
cd frontend
npm ci
```

## Environment

```bash
cp frontend/.env.example frontend/.env
# Edit frontend/.env; VITE_API_BASE_URL defaults to http://localhost:8000
```

## Running

```bash
npm run dev       # http://localhost:5173
npm run build     # Production build (tsc -b && vite build)
```

## Testing

```bash
npm run lint      # oxlint
npm run typecheck # tsc -p tsconfig.app.json --noEmit
npm test          # vitest run
```

## Code Conventions

- Use **shadcn/ui** patterns: `cn()` helper from `frontend/src/lib/utils.ts`
- Radix Nova primitives; Tailwind v4 utility-first styling
- Design tokens in `frontend/src/index.css`; refer via `var(--token-name)`
- One accent color (`--amber`) + neutrals (`--paper`, `--paper-muted`, `--paper-dim`)
- `var(--font-display)` = "Instrument Serif", `var(--font-sans)` = "Geist Sans"
- `var(--focus)` = `rgb(250 204 21)` for focus-visible outlines (2px offset 2px)
- lucide-react icons; `aria-hidden` or `aria-label` on decorative icons
- Tailwind v4: `@import "tailwindcss"` + `@tailwindcss/vite`; no `tailwind.config.js`
- New `.tsx` components: copy from `frontend/src/components/ui/` and edit

## API Integration

- Base URL from `import config from "@/services/api/config"`; `VITE_API_BASE_URL` from env
- All API calls via `frontend/src/services/api/client.ts`
- Response shape follows backend `error` envelope; check `response.data.error` first
- Request body must not contain `extra` fields (backend validates and rejects)
- Chat sends independent `POST /api/v1/chat` per turn; no conversation history sent

## Key Files

- `frontend/src/App.tsx` — page shell (skip link + main landmark)
- `frontend/src/components/ui/` — shadcn/ui components + composer + prisma-hero
- `frontend/src/context/ChatProvider.tsx` — chat state, guardrail error display
- `frontend/src/context/BackendProvider.tsx` — backend API integration
- `frontend/src/context/DocumentsProvider.tsx` — document management state
- `frontend/src/lib/index.css` — design tokens, glass opacity, responsive styles
- `frontend/src/lib/utils.ts` — `cn()` helper
- `frontend/src/pages/ChatPage.tsx` — chat conversation thread
- `frontend/src/pages/KnowledgePage.tsx` — document management

## API Reference

See the backend [`API.md`](../../backend/API.md) for all endpoints, request/response
envelopes, error codes, and example requests.
