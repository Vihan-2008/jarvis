# A web service in Python (FastAPI)

Read the installed versions of FastAPI and Pydantic and the existing routes first, and follow their style. Pydantic 2 is not Pydantic 1.

- **Size**: no larger than asked. Settings classes, queues and migrations are for services that need them.
- **Shape**: one `APIRouter` per subject; routes stay thin (check, call, answer); the work lives in plain functions that know nothing of HTTP and can be tested alone. A small service may well be one file.
- **In and out**: separate models for what comes in, what is changed (all optional, `model_dump(exclude_unset=True)`) and what goes out. Declare the return type or `response_model`, so that a stored field such as a password hash can never leak. Forbid unknown fields where a typing mistake would matter. Limit lengths and ranges.
- **Dependencies**: `Annotated[Session, Depends(get_session)]`, given a name and reused. Database sessions and the signed-in user come this way, so tests can replace them.
- **`async` or not**: `async def` only if everything slow inside is awaited. Anything blocking (requests, most database drivers, files, heavy sums) goes in a plain `def` route, which runs in a thread, or in a worker. One blocking call in an `async def` stops everybody.
- **Start and stop**: `lifespan`, not `on_event`. One shared `httpx.AsyncClient` and one connection pool, closed at the end. Every outside call has a time limit.
- **Errors**: right codes (400 or 422 wrong input, 401 not signed in, 403 not allowed, 404 not there, 409 conflict). One shape for all errors. Never the inner message or a trace. For a record that is not theirs answer 404.
- **Settings**: `pydantic-settings` from the environment, failing at the start if something is missing. No secret has a default.
- **Database**: queries with parameters, no query per row (load relations on purpose), migrations once there is data to keep, lists always paged with a highest size, and one transaction per request that changes something.
- **Slow work**: `BackgroundTasks` only for small things that may be lost. A real queue for the rest.
- **Streaming**: server-sent events or `StreamingResponse`; stop the work when the other side has gone.
- **Sign-in**: what may be registered must also be able to sign in (HTTP Basic does not carry every character: say which are allowed, or use a token). Hash passwords with a slow, salted function, and compare in constant time.
- **Safety**: CORS with named origins, never `*` together with cookies; limits on body size and attempts.
- **Tests**: `TestClient` in a `with` block (so that lifespan runs) or `httpx.AsyncClient`, `app.dependency_overrides` for database and user, an own database per run. For each route: works, wrong input, not signed in, somebody else's record.

Before it is done: start it, call each new route for real with `curl`, read `/openapi.json` for the new names, stop it, and check it stops cleanly.
