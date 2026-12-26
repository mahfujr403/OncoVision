<div align="center">

# 🖥️ OncoVision AI — Frontend
### React 19 SPA • TypeScript • Vite • Tailwind CSS • shadcn/ui • AI Clinical Assistant

[![React](https://img.shields.io/badge/React-19.0-61DAFB?style=for-the-badge&logo=react&logoColor=black)](https://react.dev)
[![TypeScript](https://img.shields.io/badge/TypeScript-5.0+-3178C6?style=for-the-badge&logo=typescript&logoColor=white)](https://www.typescriptlang.org/)
[![Vite](https://img.shields.io/badge/Vite-6.x-646CFF?style=for-the-badge&logo=vite&logoColor=white)](https://vitejs.dev)
[![Tailwind CSS](https://img.shields.io/badge/Tailwind_CSS-3.x-06B6D4?style=for-the-badge&logo=tailwindcss&logoColor=white)](https://tailwindcss.com)
[![shadcn/ui](https://img.shields.io/badge/shadcn%2Fui-Radix%20Primitives-000000?style=for-the-badge&logo=radix-ui&logoColor=white)](https://ui.shadcn.com)
[![TanStack Query](https://img.shields.io/badge/TanStack%20Query-v5-FF4154?style=for-the-badge&logo=react-query&logoColor=white)](https://tanstack.com/query)
[![Deployed on Netlify](https://img.shields.io/badge/Deployed%20on-Netlify-00C7B7?style=for-the-badge&logo=netlify&logoColor=white)](https://oncovision-live.netlify.app/)

</div>

Enterprise-oriented AI-assisted histopathology image analysis platform for
Lung & Colon Cancer classification and AI Clinical Knowledge Assistant. React 19 + TypeScript frontend, built
against a real FastAPI backend.

> **Status: live.** Deployed as a free-tier demo on Netlify — see
> [Deployment (Netlify)](#deployment-netlify). Not clinically validated,
> not a diagnostic tool. See [Backend integration
> status](#backend-integration-status) below for exactly what is and isn't
> wired to real data.

📄 See also: [Project README](../README.md) · [Backend README](../backend/README.md)

---

## Table of contents

- [Tech stack](#tech-stack)
- [Getting started](#getting-started)
- [Project structure](#project-structure)
- [Docker](#docker)
- [Deployment (Netlify)](#deployment-netlify)
- [Backend integration status](#backend-integration-status)
- [AI Clinical Assistant & LLM Chat Interface](#ai-clinical-assistant--llm-chat-interface)
- [Adding a new backend-integrated feature](#adding-a-new-backend-integrated-feature)
- [Medical / UX copy discipline](#medical--ux-copy-discipline)

---

## Tech stack

- React 19, TypeScript, Vite
- Tailwind CSS, shadcn/ui (Radix primitives), Framer Motion
- TanStack Query (server state), Axios (HTTP)
- React Router (client-side routing)
- React Hook Form + Zod
- Lucide React (clinical & UI icons), Sonner (toasts), React Dropzone
- Interactive AI Chat components with word-by-word streaming effect, markdown link parsing, and bilingual support (EN/BN)

No Redux, no additional external state-management library.

---

## Getting started

### Prerequisites

- Node.js 18+
- The OncoVision AI backend running locally (FastAPI, default
  `http://localhost:8000`) — this frontend has no standalone/offline mode
  for real data; pages backed by the backend will show error/empty states
  without it.

### Install & run

```bash
npm install
echo "VITE_API_URL=http://localhost:8000/api/v1" > .env   # no .env.example is checked in yet — create .env directly
npm run dev
```

The dev server runs on `0.0.0.0:5173` (see `vite.config.ts`; `npm run preview` serves the production build on `0.0.0.0:4173`).

### Environment variables

| Variable | Default | Description |
|---|---|---|
| `VITE_API_URL` | `http://localhost:8000/api/v1` | Base URL for all backend API calls |

### Scripts

| Command | Purpose |
|---|---|
| `npm run dev` | Start the Vite dev server |
| `npm run build` | Production build |
| `npm run preview` | Preview a production build locally |
| `npm run format` | Format source with oxfmt |

---

## Project structure

```
src/
├── api/               # Axios instance, interceptors, envelope unwrap helper,
│                       # api/services/* (auth, prediction, history, reports, chatService, admin)
├── components/         # Shared UI primitives (shadcn-style) + navigation
├── constants/          # api.ts (endpoint map), app.ts, roles.ts, routes.ts
├── contexts/            # AuthContext (real session state)
├── features/            # Feature-scoped code:
│   ├── auth/           # Login & registration forms
│   ├── chat/           # ChatPanel, ChatBubble, ChatInput, OncoVisionIcon
│   └── prediction/     # Image dropzone, results breakdown, AISummaryCard
├── hooks/               # useAuth, usePagination, useSearch, queries/*
├── layouts/              # AuthLayout, LandingLayout, DashboardLayout
├── pages/                # Route-level page components:
│   ├── auth/           # Login, Register
│   ├── dashboard/      # Predict, History, Reports, AIChatPage, PredictionChatPage
│   └── admin/          # AdminUsers, AdminHistory, AdminSystemHealth, AdminModels
├── providers/            # App-wide providers (QueryClient, Theme, Auth)
├── routes/               # Route table + guards (ProtectedRoute, AdminRoute, PublicRoute)
├── types/                # index.ts — backend-contract types (Chat, Summary, Prediction, History)
└── utils/                # formatters, validation schemas, permissions
```

Feature-specific UI lives inside its feature folder (`features/auth`,
`features/prediction`, `features/chat`); avoid dumping feature logic into generic
`components/`.

---

## Docker

The frontend ships a multi-stage `Dockerfile`: a `node:20-alpine` stage runs
`npm ci && npm run build`, and only the resulting static `dist/` output is
copied into a lean `nginx:alpine` runtime stage (`nginx.conf` handles gzip,
long-lived caching for hashed assets, and the SPA fallback to `index.html`
so client-side routing survives a hard refresh).

### Build & run directly

```bash
cd Frontend
docker build -t oncovision-frontend .
docker run -p 3000:80 oncovision-frontend
```

The app is served at `http://localhost:3000`. Because `VITE_API_URL` is
baked in at **build time** (Vite inlines `import.meta.env.*` into the
bundle), point it at the backend URL the container will actually reach
before building:

```bash
docker build --build-arg VITE_API_URL=http://localhost:8000/api/v1 -t oncovision-frontend .
```

> The current `Dockerfile` doesn't declare that `ARG`/`ENV` yet — add
> `ARG VITE_API_URL` and `ENV VITE_API_URL=$VITE_API_URL` before the
> `RUN npm run build` line if you need a non-default API URL baked into a
> standalone image build.

### Docker Compose (full stack)

For local development, run this alongside the backend and database via the
`docker-compose.yml` at the **repository root** — see the [root
README](../README.md#docker-recommended) for the one-command version:

```bash
# from the repository root
docker compose up --build
```

This builds the frontend image, serves it on `http://localhost:3000`
(mapped to container port 80), and starts it only after the `backend`
service is up (`depends_on`). The compose frontend service doesn't
currently pass a `VITE_API_URL` build arg, so it uses the Vite default
baked into the image — override it as shown above if the backend isn't
reachable at `http://localhost:8000` from wherever the browser is running.

---

## Deployment (Netlify)

The live frontend is deployed on **Netlify's free plan**, building directly
from this repository. Configuration lives in [`netlify.toml`](../netlify.toml)
at the repository root:

```toml
[build]
  base = "Frontend"
  command = "npm run build"
  publish = "dist"

[build.environment]
  VITE_API_URL = "https://oncovision-backend-mp8n.onrender.com/api/v1"
```

Because `VITE_API_URL` is inlined into the bundle at **build time** (same
constraint as the [Docker build above](#docker)), it's set as a Netlify
build environment variable rather than something the app reads at runtime.
`netlify.toml` also declares a SPA fallback (`/* -> /index.html`, status
200) so client-side routes survive a hard refresh or direct link, and sets
explicit `Content-Type` headers for `.js`/`.mjs`/`.css` assets.

### Deploying your own copy

1. Push/fork the repo to your own GitHub account.
2. In Netlify: **Add new site → Import an existing project**, pick the
   repo. Netlify picks up `base`, `command`, and `publish` from
   `netlify.toml` automatically — no manual build settings needed.
3. Set `VITE_API_URL` (Site settings → Environment variables, or via
   `netlify.toml`) to point at your own backend deployment.
4. Trigger a deploy. Netlify's free plan is more than sufficient for this
   static SPA build (no server-side rendering, no functions in use here).

> **Note:** a `vercel.json` also exists in this directory from an earlier
> deployment option. It isn't used by the current live deployment — Netlify
> (via `netlify.toml`) is the one actually serving the app — but it's kept
> in case Vercel is used as an alternative host later.

Because the live backend is on Render's free plan, it can go idle after
inactivity — see the [root README's live-demo note](../README.md#-live-demo)
for what that means for first-load latency.

---

## Backend integration status

Every API call in this codebase is verified against the actual backend
source (routers, Pydantic schemas, the model manifest) rather than
assumed. `src/types/index.ts` documents the exact backend schema each type
mirrors. Two tiers:

### ✅ Real — wired to live backend endpoints

| Feature | Endpoint(s) |
|---|---|
| Register / Login / Session restore / Logout / Logout-all | `POST /auth/register`, `/login`, `GET /auth/me`, `POST /auth/logout(-all)` |
| Predict | `POST /predictions` (multipart) |
| Prediction History (list + detail) | `GET /predictions/history[/​{id}]` |
| AI Clinical Summary (generate / retrieve) | `POST /predictions/{id}/summary`, `GET /predictions/{id}/summary` |
| AI Prediction Context Chat | `POST /chat/prediction/{prediction_id}` |
| AI Cancer Knowledge Chat (RAG) | `POST /chat/knowledge`, `GET /chat/history/{conversation_id}` |
| Reports & Analytics (+ CSV/PDF export) | `GET /reports/analytics`, `/reports/export/csv`, `/reports/export/pdf` |
| Admin — Users (list, activate, deactivate) | `GET /admin/users`, `POST /admin/users/{id}/activate|deactivate` |
| Admin — System Health | `GET /monitoring`, `GET /admin/system` |
| Admin — Analytics | `GET /reports/analytics` + `GET /admin/users` + `GET /monitoring` (combined) |
| Admin — Model Registry | `GET /system/models` |

Token refresh uses a single-flight + request-queue pattern (no duplicate
`/auth/refresh` calls, no infinite loop; session is cleared and the user is
redirected to `/login` if refresh fails).

### 🧪 Demo only — no backend endpoint exists yet

These pages are **kept in the app and clearly labeled**, not deleted —
each renders a `<DemoDataBanner />` explaining exactly what's missing.
Do not treat their content as real.

- Favorites, Saved Cases, and part of Comparison
- Notification preferences in Settings
- Admin Audit Logs
- Forgot Password, Reset Password, Verify Email, Change Password (the
  backend has no password-reset, email-verification, or
  profile/password-update endpoints today — forms explain this rather than
  faking success)
- Profile editing (viewing is real via `GET /auth/me`; there is no
  profile-update endpoint to save to)

If you add the corresponding backend endpoint later, replace the relevant
service in `src/api/services/` and remove the `<DemoDataBanner />` from
that page — the UI shell is already there.

### Known backend constraints reflected in the UI

- Roles are **only** `admin` / `user` (see `src/constants/roles.ts`) — no
  researcher/doctor/viewer tier exists.
- `GET /admin/users` supports only `page`/`page_size` — no server-side
  search or filter, so Admin Users filters client-side on the loaded page.
- Upload accepts **JPEG, PNG, TIFF only, max 10 MB** (`src/constants/app.ts`).
- `confidence_threshold` on `POST /predictions` only flags results for
  review — it never changes model output.
- `generate_report` is accepted by `POST /predictions` for contract
  stability.
- The real model manifest has exactly 3 models (MobileNetV2, DenseNet121,
  EfficientNetV2B0+ResNet50 fusion) and 5 class labels — see
  `KNOWN_CLASS_LABELS` in `src/constants/app.ts`.

---

## AI Clinical Assistant & LLM Chat Interface

The frontend incorporates an AI assistant powered by Google Gemini and RAG vector retrieval, featuring three core modalities:

### 1. Cancer Knowledge Chat (`/dashboard/ai-chat`)

- **Interactive Oncology Assistant**: Accessible from the sidebar ("Cancer Knowledge Chat"). Powered by the backend `POST /api/v1/chat/knowledge` endpoint.
- **RAG-Grounded Context**: Queries retrieve semantic embeddings from the curated knowledge base (colon/lung pathology, H&E staining, platform architecture, developer publications).
- **Suggestion Chips**: Quick-start prompt chips for common inquiries (e.g. *"What is adenocarcinoma?"*, *"Explain H&E staining"*, *"Tell me about the developer & research papers"*).
- **Bilingual Switcher**: Toggle button between English (`EN`) and Bengali (`BN` / বাংলা) for locale-tailored responses.
- **Conversation Management**: Clear conversation action, auto-scrolling message list, and session continuity.

### 2. Prediction Context Chat (`/dashboard/prediction-chat/:predictionId`)

- **Anchored Case Discussion**: Accessible directly from any prediction result or history detail page via the "Chat About Prediction" button.
- **Pre-Loaded Clinical Context**: Displays a header badge with the case's predicted class, calibrated confidence percentage, and model agreement status.
- **Initial Digest**: Automatically calls `generatePredictionSummary` on first mount to populate the chat with a concise clinical digest.
- **Follow-up Q&A**: Users can ask specific questions regarding why a certain model voted as it did, cellular morphology characteristics, or relevant clinical guidelines.

### 3. Embedded AI Clinical Summary Card (`AISummaryCard`)

- **Component**: Located in `src/features/prediction/components/AISummaryCard.tsx`, embedded on `HistoryDetailPage`.
- **Cached Display**: Displays existing `record.ai_summary` from PostgreSQL cache instantly without regenerating.
- **On-Demand Generation**: For records without cached summaries, a single click on "Generate AI Summary" calls `POST /api/v1/predictions/{id}/summary`.
- **Utility Actions**: Copy-to-clipboard button with toast feedback and a direct link to open the full `PredictionChatPage`.

### 4. Chat UI Features & UX Polish

- **Word-by-Word Streaming Animation**: Assistant messages render with a smooth typewriter streaming effect to provide real-time visual feedback.
- **Clickable Markdown Links**: Links in AI responses (such as developer GitHub, LinkedIn, Google Scholar, portfolio, or mailto links) are parsed and rendered as styled, clickable interactive links (`[Label](URL)`).
- **Structured Bullet Formatting**: Bullet points (`*` or `-`) are parsed into clean, spaced list items for high readability.
- **Visual Distinction**: User messages render in high-contrast indigo bubbles; AI assistant messages render in sleek card containers with the custom OncoVision pulse icon.
- **Keyboard Shortcuts**: `Enter` to send, `Shift + Enter` for new lines, with automatic textarea height resizing and auto-focusing on mount.
- **Graceful Quota Handling**: Displays user-friendly callout banners when free-tier Google Gemini rate limits (HTTP 429) are encountered.

---

## Adding a new backend-integrated feature

Follow the existing pattern rather than starting from UI assumptions:

1. Read the actual backend router + Pydantic schema for the endpoint.
2. Add/extend the matching type in `src/types/index.ts`.
3. Add a service function in `src/api/services/`.
4. Add a TanStack Query hook in `src/hooks/queries/`.
5. Build the page/component, reusing existing UI primitives
   (`components/ui/*`) and loading/empty/error patterns.
6. If the feature only partially exists on the backend, keep the rest
   visible behind `<DemoDataBanner feature="..." />` instead of removing
   it.

---

## Medical / UX copy discipline

Never imply definitive diagnosis. Use "AI Prediction", "Predicted Class",
"Model Confidence", "Model Agreement", "AI-assisted analysis" — never
"Diagnosis confirmed" or similar. This is a decision-support, research-
oriented platform, not a diagnostic device.
