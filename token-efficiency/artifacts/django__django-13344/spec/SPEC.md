# Spec: `django/contrib/sessions/` and `django/middleware/`

Both packages use `MiddlewareMixin` (`django/utils/deprecation.py`): `__call__` runs `process_request` (a truthy return short-circuits), then `get_response`, then `process_response`. It switches to async mode when `get_response` is a coroutine function; hooks then run via `sync_to_async`. Passing `get_response=None` is deprecated (RemovedInDjango40Warning).

## 1. Sessions (`django/contrib/sessions/`)

| File | Purpose |
|---|---|
| `middleware.py` | `SessionMiddleware`: attaches `request.session`, persists it and sets the cookie |
| `backends/base.py` | `SessionBase` (dict-like API, expiry, encode/decode), `CreateError`, `UpdateError`, `VALID_KEY_CHARS` |
| `backends/db.py` | `SessionStore`: DB-backed, uses the `Session` model |
| `backends/cache.py` | `SessionStore`: cache-only (`SESSION_CACHE_ALIAS`) |
| `backends/cached_db.py` | `SessionStore(DBStore)`: write-through cache over the DB |
| `backends/file.py` | `SessionStore`: one file per session in `SESSION_FILE_PATH` (default: tempdir) |
| `backends/signed_cookies.py` | `SessionStore`: all data lives in the signed cookie value |
| `base_session.py` | `AbstractBaseSession` and `BaseSessionManager`. Importable without the app installed |
| `models.py` | `Session` (table `django_session`) |
| `serializers.py` | `JSONSerializer` (alias of `django.core.signing.JSONSerializer`), `PickleSerializer` |
| `exceptions.py` | `InvalidSessionKey`, `SuspiciousSession` (both `SuspiciousOperation`) |
| `management/commands/clearsessions.py` | Calls `SESSION_ENGINE.SessionStore.clear_expired()`. On `NotImplementedError` it writes to stderr |
| `apps.py`, `migrations/0001_initial.py` | App config and the initial migration |

### Flow
- `SessionMiddleware.__init__` imports `settings.SESSION_ENGINE` (default `...backends.db`) and keeps its `SessionStore`.
- `process_request` sets `request.session = SessionStore(request.COOKIES.get(SESSION_COOKIE_NAME))`. This is lazy: nothing is loaded until the session is accessed.
- `process_response` returns the response untouched if `request.session` is missing (AttributeError).
  - If the cookie was sent and the session `is_empty()`: delete the cookie and add `Vary: Cookie`.
  - Otherwise, if `accessed`, add `Vary: Cookie`.
  - If `(modified or SESSION_SAVE_EVERY_REQUEST) and not empty`, and the status is not 500:
    - Call `session.save()`. `UpdateError` becomes `SuspiciousOperation` (the session was deleted concurrently).
    - Set the cookie with the `SESSION_COOKIE_*` settings. For expire-at-browser-close, `max_age` and `expires` are `None`.
    - `secure` and `httponly` are passed as `True` or `None`.

### `SessionBase` contract
- `session_key` is validated on assignment: falsy or shorter than 8 characters becomes `None`.
- `accessed` is set by any read through `_session`. `modified` is set by `__setitem__`, `__delitem__`, `update`, `clear`, `setdefault` (when it inserts), and `pop` (when the key exists).
- `_session` loads lazily via `load()`. If the key is `None` it starts as `{}`.
- `is_empty()` is true only when there is no key and the cache is empty (or was never loaded).
- Random keys are 32 characters from `[a-z0-9]`, retried until `exists()` is false.
- `encode` uses `signing.dumps(..., salt=key_salt, compress=True)`. With `DEFAULT_HASHING_ALGORITHM == 'sha1'` it uses the legacy base64 `hash:data` format. `decode` falls back to the legacy format.
  - Bad or corrupt data yields `{}`, with a `django.security.SuspiciousSession` warning log, and never raises.
  - `key_salt` is `'django.contrib.sessions.' + class __qualname__`.
- Expiry:
  - `set_expiry(value)`: `None` removes the custom expiry. `0` means expire at browser close. A `timedelta` is converted to an absolute datetime.
  - `get_expiry_age()` and `get_expiry_date()` accept `modification=` and `expiry=` kwargs. Passing `expiry` avoids `load()`.
  - Falsy expiry means `SESSION_COOKIE_AGE`.
- `flush()` does `clear()`, `delete()`, then resets the key to `None`. `cycle_key()` calls `create()` for a new key, keeps the data, and deletes the old key. Auth login and logout rely on both.
- Backends must implement `exists`, `create`, `save(must_create=False)`, `delete(session_key=None)`, `load`, and the classmethod `clear_expired`.
  - `save(must_create=True)` raises `CreateError` on a key collision.
  - `save(must_create=False)` raises `UpdateError` if the session no longer exists.
  - `create()` saves once with empty data before returning, and sets `modified = True`.

### Backend specifics
- **db**
  - `load` only returns rows with `expire_date > now`. A miss resets the key to `None` and returns `{}`.
  - `save` runs in `transaction.atomic`. `IntegrityError` with `must_create` becomes `CreateError`. `DatabaseError` without `must_create` becomes `UpdateError`.
  - `clear_expired` deletes rows with `expire_date < now`.
- **cache**
  - Keys are prefixed `django.contrib.sessions.cache`. `create` retries up to 10000 times, then raises `RuntimeError`.
  - `save` with `must_create=False` raises `UpdateError` if the key is absent from the cache.
  - Cache exceptions on `load` reset the session. `clear_expired` is a no-op.
- **cached_db**
  - Reads the cache first, then falls back to the DB and repopulates the cache.
  - `save`, `delete` and `flush` also write to or invalidate the cache.
- **file**
  - Filename is `SESSION_COOKIE_NAME + key`. A key with characters outside `[a-z0-9]` raises `InvalidSessionKey`, which prevents path traversal.
  - A missing storage directory raises `ImproperlyConfigured`. The path is cached on the class as `_storage_path`.
  - Writes go to a temp file followed by `shutil.move`, so they are atomic.
  - `load` deletes and recreates expired sessions. `clear_expired` loads each file with `create` disabled.
  - I/O errors reset the key.
- **signed_cookies**
  - The session key is the signed payload, with `max_age=SESSION_COOKIE_AGE`.
  - `load` failure calls `create()` and returns `{}`.
  - `exists` is always False. `delete` sets the key to `''`. `cycle_key` equals `save`.
  - Per-session expiry is not honoured on load (ticket #19201).

### Callers
- `django.contrib.auth` (login, logout, `get_user`, `update_session_auth_hash`) uses `request.session`.
- `django.contrib.messages` has a session storage backend, and the CSRF middleware uses `request.session` when `CSRF_USE_SESSIONS` is set.
- System checks look for `SessionMiddleware` by dotted path (`contrib/admin/checks.py`, `core/checks/security/`).
- `conf/global_settings.py` holds the `SESSION_*` defaults.

## 2. Middleware (`django/middleware/`)

Each class is enabled via `settings.MIDDLEWARE`.

- **`common.py`**
  - `CommonMiddleware`:
    - `process_request` raises `PermissionDenied` if the User-Agent matches any `DISALLOWED_USER_AGENTS` regex.
    - It redirects to `www.` when `PREPEND_WWW` is set.
    - It redirects to a slash-appended path when `APPEND_SLASH` is set, the path is invalid, and the path with a slash is valid (`should_redirect_with_slash`). The redirect class is `response_redirect_class` (permanent by default).
    - `get_full_path_with_slash` raises `RuntimeError` for POST, PUT or PATCH when `DEBUG` is True. It also escapes leading slashes.
    - `process_response` redirects on 404 using the same slash rule. It also sets `Content-Length` on non-streaming responses that lack it.
  - `BrokenLinkEmailsMiddleware`: on a 404 with `DEBUG` off, it calls `mail_managers` unless `is_ignorable_request` says to skip. Ignored cases are an empty referer, a search-engine referer (`?`), a self-referer, and `IGNORABLE_404_URLS` matches.
- **`csrf.py`**
  - `CsrfViewMiddleware`:
    - `process_request` loads the token from the cookie (`CSRF_COOKIE_NAME`) or from the session (`CSRF_USE_SESSIONS`, key `_csrftoken`) into `request.META['CSRF_COOKIE']`. Without `SessionMiddleware` first, it raises `ImproperlyConfigured`.
    - `process_view` skips views with `csrf_exempt`, requests with `csrf_processing_done`, and safe methods (GET, HEAD, OPTIONS, TRACE). It also skips when `request._dont_enforce_csrf_checks` is set, which the test client does.
    - For other methods over HTTPS it requires a same-origin or trusted (`CSRF_TRUSTED_ORIGINS`) `Referer`.
    - It then compares the `csrfmiddlewaretoken` POST field, falling back to the `CSRF_HEADER_NAME` header, against the cookie token.
    - Failures call the view named by `CSRF_FAILURE_VIEW` with one of the `REASON_*` constants (403).
    - `process_response` sets the cookie only if `get_token` or `rotate_token` marked `CSRF_COOKIE_USED`, and adds `Vary: Cookie`.
  - Tokens are 64 characters of `[a-zA-Z0-9]`: a 32-character mask plus the secret masked with it. `_sanitize_token` accepts a bare 32-character legacy secret and masks it. Anything else is replaced with a fresh token.
  - `get_token(request)` is used by `template/context_processors.py`, `template/backends/utils.py` and `views/decorators/csrf.py`.
  - `rotate_token(request)` is called by `auth/__init__.py`.
- **`cache.py`**
  - `UpdateCacheMiddleware` must be first in `MIDDLEWARE`. `FetchFromCacheMiddleware` must be last. `CacheMiddleware` combines both. It takes `cache_timeout`, `page_timeout` and `key_prefix` / `cache_alias` kwargs, and `django.views.decorators.cache.cache_page` builds on it.
  - Only GET and HEAD with status 200 are cached. A 304 is passed through with patched headers.
  - A response is not cached if it is streaming, has `Cache-Control: private`, has `max-age=0`, or sets cookies and `Vary: Cookie` on a cookie-less request.
  - Timeout precedence is `page_timeout`, then `max-age`, then `CACHE_MIDDLEWARE_SECONDS`.
- **`clickjacking.py`**
  - `XFrameOptionsMiddleware` sets `X-Frame-Options` from `X_FRAME_OPTIONS` (default `DENY`, uppercased).
  - It skips responses that already have the header or have `xframe_options_exempt`.
  - It is overridable via `get_xframe_options_value`.
- **`gzip.py`**
  - `GZipMiddleware` skips non-streaming bodies under 200 bytes and responses that already have `Content-Encoding`.
  - It always adds `Vary: Accept-Encoding`.
  - It compresses only when the client's `Accept-Encoding` includes gzip. For non-streaming bodies it keeps the result only if it is smaller.
  - It weakens strong ETags (`W/`) and sets `Content-Encoding: gzip`.
  - Streaming responses are compressed lazily, without `Content-Length`.
- **`http.py`**
  - `ConditionalGetMiddleware` acts on GET only. It adds an ETag (unless `Cache-Control: no-store`) and returns 304 or 412 through `get_conditional_response`.
- **`locale.py`**
  - `LocaleMiddleware.process_request` activates a language from the path (with `i18n_patterns`), the session or cookie, or `Accept-Language`. It sets `request.LANGUAGE_CODE`.
  - `process_response` redirects a 404 to the language-prefixed URL when `prefix_default_language` is true and the prefixed path (with or without an appended slash) is valid.
  - It adds `Vary: Accept-Language` unless the language came from the path, and `setdefault`s `Content-Language`.
- **`security.py`**
  - `SecurityMiddleware` reads settings once in `__init__`.
  - `process_request` returns a permanent HTTPS redirect when `SECURE_SSL_REDIRECT` is set, the request is not secure, and the path does not match `SECURE_REDIRECT_EXEMPT`. The target host is `SECURE_SSL_HOST` or the request host.
  - `process_response` sets the HSTS header (secure requests only), `X-Content-Type-Options`, `X-XSS-Protection`, and `Referrer-Policy`. It never overwrites existing headers.

## 3. Tests

Run from the repository root:

```
./t python tests/runtests.py sessions_tests middleware csrf_tests cache middleware_exceptions
./t python tests/runtests.py sessions_tests.tests.CookieSessionTests
```

- Test directories: `tests/sessions_tests/`, `tests/middleware/`, `tests/middleware_exceptions/`, `tests/csrf_tests/`, `tests/cache/`.

The first command ran 589 tests, OK, in this checkout.
