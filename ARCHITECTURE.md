# Twiggy Genie — system architecture

## Component overview

```mermaid
flowchart LR
    U[User] --> W[React Genie web app]
    W -->|REST + SSE| A[FastAPI]
    E[External MCP client] -->|Bearer JWT / Streamable HTTP| M[FastMCP]
    A -->|Auth verification| S[Supabase Auth]
    A --> G[LangGraph agent]
    G <-->|Tool-capable model| L[Groq or Gemini]
    G -->|Authenticated MCP client| M
    M --> C[Commerce services]
    A --> C
    C -->|Versioned transactional RPCs| D[(Supabase PostgreSQL)]
    A -->|Chat history| D
    A --> O[Order status simulator]
    O --> D
```

One FastAPI process hosts REST, SSE, MCP, and the asynchronous delivery simulator. The Docker release additionally serves the built React assets. External LLMs receive context needed for the task; server credentials are not exposed to the frontend.

## Repository

| Directory | Responsibility |
|---|---|
| backend/app/agent | Graph state, prompts, scope routing, compaction, retry and tool integration |
| backend/app/mcp | FastMCP tools and authentication |
| backend/app/routes | Accounts, chat, catalogue, cart and order REST routes |
| backend/app/services | Commerce, chat history, authentication and simulator |
| backend/app/schemas | Validated API request models |
| backend/sql | Canonical migrations, catalogue seed data and verification |
| frontend/src | Chat UI, authentication, preferences, cart, tool activity and SSE client |
| evals | Intent fixtures, offline catalogue validation, runner and historical results |
| backend/tests, tests | Unit, contract, SQL and browser regression suites |

## Agent execution

```mermaid
flowchart TD
    H[New human turn] --> S[Initialize constraints and route]
    S --> Q{In scope?}
    Q -->|No or greeting / clarification| F[Finish]
    Q -->|Yes| A[LLM agent]
    A --> R{Tool call needed?}
    R -->|No| F
    R -->|Yes| T[Validate arguments and execute tools]
    T --> V{Preview or tool limit?}
    V -->|Preview / need address / limit| F
    V -->|Continue| A
    S -->|Pending confirmation| P[Approval node]
    P -->|High-value first approval| F
    P -->|Final approval| O[Place order through MCP]
    O --> F
    F --> D[Persist chat and stream result]
```

- Routing handles clear greetings and food follow-ups locally, with a classifier for ambiguous topics.
- Read-only tool requests may run in parallel. Cart/order mutations remain serial; database transactions enforce consistency.
- Context compaction trims older dialogue and large tool results, retaining identifiers used by follow-ups.
- Duplicate tool calls and bounded loops reduce repeated requests. Provider errors distinguish quota, oversized input, timeout and configuration problems. A provider failure does not imply that earlier cart mutations were undone.
- Unit-price search filters are distinct from explicit total budget limits. The SQL layer still enforces a configured total budget, diet, catalogue and allergens.

## Data and security

```mermaid
erDiagram
    PROFILES ||--o| CARTS : owns
    CARTS ||--o{ CART_ITEMS : includes
    DISHES ||--o{ CART_ITEMS : references
    RESTAURANTS ||--o{ DISHES : offers
    PROFILES ||--o{ ORDERS : places
    ORDERS ||--o{ ORDER_ITEMS : contains
    DISHES ||--o{ ORDER_ITEMS : references
    CARTS ||--o{ CONFIRMATIONS : previews
    PROFILES ||--o{ CHAT_THREADS : owns
    CHAT_THREADS {
        jsonb messages
        jsonb context
    }
```

Supabase Auth verifies access tokens; ordinary accounts require a confirmed email plus backend-recorded mailbox verification metadata. Refresh tokens use HttpOnly, SameSite Strict cookies. The frontend refreshes access tokens without clearing chat. The test endpoint explicitly marks synthetic evaluation accounts. The backend derives user identity from verified tokens rather than accepting user IDs from chat/tool arguments.

The database uses RLS, restricted table and RPC grants, and server-side ownership/constraint checks. Previews bind confirmation IDs to user, cart version, snapshot, address, total and expiry. A successful order transaction consumes the confirmation, creates the order and clears the cart. Expired/stale/reused and cross-user confirmations are blocked. High-value orders need an additional approval. Untrusted restaurant text is not a source of agent instructions.

## Deployment and limits

Single process / single worker is recommended: active graph state, per-process locks, evaluation throttle and simulator coordination are not designed for distributed multi-worker operation. Durable chat history lives in Supabase, but pending graph state may be lost on restart. A future production system should add durable checkpoints, shared rate limiting, observability, idempotent operations where needed, abuse monitoring and stronger operational safeguards.

This is a synthetic food dataset. Allergy handling uses recorded catalogue metadata, not verification of a real kitchen or cross-contact risk. Delivery estimates and statuses are simulated. No payment integration or real fulfillment exists. Provider quotas and connectivity can limit natural-language task completion; SQL enforcement and successful unit tests must not be confused with perfect LLM intent accuracy.


https://github.com/Ayushman4002/Twiggie-.git