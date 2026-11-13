# Spec: messages storage, sessions, and `django.http`

Covers `django/contrib/messages/storage/`, `django/contrib/sessions/`, `django/http/`. Paths are relative to `django/`.

## 1. `http/` — request/response primitives

- `http/__init__.py`: re-exports the public API (`HttpRequest`, `QueryDict`, `HttpResponse*`, `JsonResponse`, `FileResponse`, `StreamingHttpResponse`, `Http404`, `BadHeaderError`, `SimpleCookie`, `parse_cookie`, `UnreadablePostError`, `RawPostDataException`). Import from `django.http`.
- `http/cookie.py`: `SimpleCookie` (stdlib alias, with `samesite` added to `Morsel._reserved`) and `parse_cookie(header)`. It never raises. A chunk without `=` becomes the value under key `''`. The last duplicate key wins. Values are unquoted with the stdlib algorithm.
- `http/request.py`:
  - `HttpRequest`: attributes `GET`, `POST`, `COOKIES`, `META`, `FILES`, `path`, `path_info`, `method`, `content_type`, `resolver_match`. `WSGIRequest` and `ASGIRequest` (in `core/handlers/`) subclass it and must repeat any attribute set in `__init__`.
  - Host handling: `get_host()` prefers `X-Forwarded-Host` (only if `USE_X_FORWARDED_HOST`), then `HTTP_HOST`, then `SERVER_NAME` plus the port if it is non-default. It validates against `ALLOWED_HOSTS` and raises `DisallowedHost` if invalid. With `DEBUG=True` and empty `ALLOWED_HOSTS`, localhost variants are allowed.
  - URL and cookie helpers: `build_absolute_uri`, `get_full_path`, `is_secure`, `scheme`, `get_signed_cookie` (raises `KeyError` or `BadSignature` unless a default is given).
  - Request body: `body` is cached. It raises `RawPostDataException` if the stream was already read. It raises `RequestDataTooBig` if `CONTENT_LENGTH > DATA_UPLOAD_MAX_MEMORY_SIZE`. It wraps `OSError` as `UnreadablePostError`.
  - POST parsing (`_load_post_and_files`): only `POST` requests are parsed. `multipart/form-data` goes to `MultiPartParser`. `application/x-www-form-urlencoded` goes to `QueryDict`. Anything else gives an empty `POST`. A multipart error leaves `POST` and `FILES` empty and re-raises.
  - `QueryDict(MultiValueDict)`: immutable by default. Mutators raise `AttributeError` unless `mutable=True`. `copy()` and `deepcopy` return mutable copies. Blank values are kept. The number of fields is capped by `DATA_UPLOAD_MAX_NUMBER_FIELDS` (`TooManyFieldsSent`). Bytes input that is not decodable falls back to latin-1.
  - Helpers: `HttpHeaders`, `MediaType`, `split_domain_port`, `validate_host`, `parse_accept_header`.
- `http/response.py`:
  - `HttpResponseBase`: case-insensitive headers (stored in `_headers`) and `cookies` (a `SimpleCookie`). The default `Content-Type` is `text/html; charset=<charset>`. `status` must be an int in 100..599, otherwise `TypeError` or `ValueError`. Header values containing newlines raise `BadHeaderError`. Header values are converted to ASCII, using MIME-encoding for non-ASCII values.
  - `set_cookie(key, value, max_age, expires, path='/', domain, secure, httponly, samesite)`:
    - A `datetime` `expires` is converted to `max_age`.
    - `max_age` also sets `expires`.
    - `samesite` must be lax, none or strict (case-insensitive), otherwise `ValueError`.
  - `delete_cookie(key, path='/', domain)` sets `max-age=0` and an epoch `expires`. For `__Secure-` and `__Host-` names it also sets `secure`.
  - `set_signed_cookie` signs the value with salt `key + salt`.
  - `HttpResponse(content=b'')`: content is bytes, converted from str with the charset. An iterator is joined. `write()` appends.
  - `StreamingHttpResponse`: `.content` raises `AttributeError`. `streaming_content` is an iterator of bytes.
  - `FileResponse`: sets `Content-Length`, `Content-Type` and `Content-Disposition` from the file-like object.
  - `HttpResponseRedirect` and `HttpResponsePermanentRedirect` (status 302 and 301): `allowed_schemes` is http, https, ftp. Other schemes raise `DisallowedRedirect`. `Location` is IRI-encoded.
  - `HttpResponseNotModified` (304) rejects content. `HttpResponseNotAllowed(permitted_methods)` sets `Allow`. The other status subclasses are 400, 403, 404, 405, 410, 500.
  - `Http404` is an exception. `JsonResponse(data, safe=True)` raises `TypeError` for non-dict data unless `safe=False`. It defaults to `DjangoJSONEncoder` and `application/json`.
- `http/multipartparser.py`: `MultiPartParser(META, input_data, upload_handlers, encoding).parse()` returns `(QueryDict, MultiValueDict)`.
  - It streams the body through `LazyStream`, `BoundaryIter` and `Parser`, and delegates file bytes to the upload handlers (`core/files/uploadhandler.py`).
  - It raises `MultiPartParserError` for a bad content-type, boundary or content-length.
  - It raises `TooManyFieldsSent` and `RequestDataTooBig`.
  - Handlers may raise `StopUpload` or `SkipFile`.

Callers outside: `core/handlers/{base,wsgi,asgi,exception}.py`, `test/client.py`, `views/*`, `shortcuts.py`, `middleware/*`, `utils/cache.py`, and the contrib apps (admin, auth, etc.).

## 2. `contrib/sessions/`

- `middleware.py` `SessionMiddleware`:
  - `process_request` sets `request.session = SessionStore(COOKIES.get(SESSION_COOKIE_NAME))`. `SessionStore` comes from `SESSION_ENGINE`.
  - `process_response` runs in this order:
    - If `request.session` is missing, it returns the response unchanged.
    - If the cookie was sent and the session `is_empty()`, it deletes the cookie and adds `Vary: Cookie`.
    - Otherwise it adds `Vary: Cookie` if the session was accessed.
    - If the session was modified or `SESSION_SAVE_EVERY_REQUEST` is set, and the session is non-empty, it saves and sets the cookie. This is skipped for status 500.
    - Cookie `max_age` and `expires` are `None` if `get_expire_at_browser_close()`.
    - `UpdateError` becomes `SuspiciousOperation`.
  - Cookie settings: `SESSION_COOKIE_{NAME,AGE,DOMAIN,PATH,SECURE,HTTPONLY,SAMESITE}`.
- `backends/base.py`:
  - `SessionBase` is a dict-like interface with `accessed` and `modified` flags.
    - Data is loaded lazily through `_session` (`_session_cache`). A missing key means an empty dict and no `load()`.
    - Mutators (`__setitem__`, `__delitem__`, `pop`, `setdefault`, `update`, `clear`) set `modified`. Reads set `accessed`.
    - `session_key` is validated on assignment: falsy or shorter than 8 characters becomes `None`.
    - New keys are 32 random characters from `[a-z0-9]` (`_get_new_session_key`).
    - `encode`/`decode` use `signing.dumps` with `compress=True`. The salt is `key_salt` and the serializer is `SESSION_SERIALIZER` (JSON by default, `PickleSerializer` is optional).
    - `decode` falls back to `_legacy_decode` (pre-3.1 format, RemovedInDjango40Warning). A bad payload gives `{}`.
    - Expiry: `set_expiry(value)` takes an int, a `datetime`, a `timedelta` or `None` (reset to the default). `0` means expire at browser close. The value is stored under `_session_expiry`. `get_expiry_age()` and `get_expiry_date()` default to `SESSION_COOKIE_AGE`.
    - `flush()` clears, deletes and resets the key. `cycle_key()` keeps the data under a new key. `set_test_cookie`, `test_cookie_worked` and `delete_test_cookie` use the key `testcookie`.
        - Backends implement `exists`, `create`, `save(must_create=False)`, `delete(session_key=None)`, `load` and the classmethod `clear_expired`.
  - Exceptions: `CreateError` (key collision on create) and `UpdateError` (the session was deleted before save).
- `backends/db.py` `SessionStore`: uses the `Session` model. Rows with a past `expire_date` count as missing. A missing row or `SuspiciousOperation` resets the key to `None`. `create()` loops until a unique key is saved. `save()` with an existing key uses `force_update`, and `DatabaseError` becomes `UpdateError`. `must_create` uses `force_insert`, and `IntegrityError` becomes `CreateError`.
- `backends/cached_db.py`: a write-through cache (`SESSION_CACHE_ALIAS`) in front of db, with key prefix `django.contrib.sessions.cached_db`. Cache errors on load are treated as a miss.
- `backends/cache.py`: cache only (prefix `django.contrib.sessions.cache`). Data can be evicted. `create()` retries until `cache.add` succeeds.
- `backends/file.py`: one file per session at `SESSION_FILE_PATH` (default: the temp dir), named `SESSION_COOKIE_NAME + key`. A bad path raises `ImproperlyConfigured`. Characters outside `[a-z0-9]` in a key raise `InvalidSessionKey`. Expiry is the file mtime plus the age.
- `backends/signed_cookies.py`: the whole session is the signed `session_key`. `load` resets to `{}` on any error. `exists` is always False. `save` and `create` only set `modified`. `cycle_key` calls `save`. `clear_expired` is a no-op.
- `models.py` and `base_session.py`:
  - `Session` (`session_key` primary key, `session_data`, `expire_date`, indexed) extends `AbstractBaseSession`.
  - `AbstractBaseSession.get_decoded()`.
  - `BaseSessionManager.encode` and `save`.
  - To use a custom model, subclass `db.SessionStore` and override `get_model_class`.
- `serializers.py`: `JSONSerializer` (alias of the signing one) and `PickleSerializer`.
- `exceptions.py`: `InvalidSessionKey` and `SuspiciousSession` (both subclass `SuspiciousOperation`).
- `apps.py`: `SessionsConfig`. `management/commands/clearsessions.py` calls `clear_expired()` on the engine.
- Callers outside: `contrib/auth/__init__.py` (login, logout, `cycle_key`, `flush`, session auth hash), `contrib/auth/middleware.py`, `contrib/messages/storage/session.py`, `middleware/csrf.py` (when `CSRF_USE_SESSIONS` is set), `test/client.py` (`client.session`), `core/checks/security/sessions.py`.

## 3. `contrib/messages/storage/`

- `__init__.py` `default_storage(request)` instantiates `import_string(settings.MESSAGE_STORAGE)(request)`. The default is `FallbackStorage`.
- `base.py`:
  - `Message(level, message, extra_tags=None)`: `level` is coerced to int. `tags` joins `extra_tags` and `level_tag` (from `LEVEL_TAGS`). `__eq__` compares level and message only. `_prepare()` forces `message` and `extra_tags` to str (this resolves lazy strings).
  - `BaseStorage(request)`: subclasses implement `_get() -> (messages_or_None, all_retrieved)` and `_store(messages, response) -> unstored_messages`.
    - `add(level, message, extra_tags='')` ignores an empty message. It also ignores a level below `self.level`. `level` is a property backed by `MESSAGE_LEVEL` (default INFO). Setting it to `None` resets it.
    - Iterating sets `used` and moves queued messages into the loaded list. `len()` and `in` cover both loaded and queued messages.
    - `update(response)`: if `used`, it stores only the queued messages. Else if `added_new`, it stores loaded plus queued. Otherwise it does nothing. The return value is the list of unstored messages.
- `cookie.py`:
  - `MessageEncoder` and `MessageDecoder`. A `Message` is encoded as the list `["__json_message", is_safe(0/1), level, message[, extra_tags]]`. Safe strings survive the round trip.
  - `CookieStorage`: cookie name `messages`, `max_cookie_size = 2048` (measured after cookie quoting), signer salt `django.contrib.messages`.
    - When the data is too large it drops messages (the oldest when `remove_oldest=True`) and appends the sentinel `__messagesnotfinished__`. `_get` strips the sentinel and returns `all_retrieved=False`.
    - A bad signature or bad JSON yields `None` and sets `used=True`, so that the cookie gets cleared.
    - Pre-3.1 legacy `hash$value` cookies are still accepted (RemovedInDjango40Warning).
    - With no data, the cookie is deleted. Cookie flags come from the `SESSION_COOKIE_*` settings.
- `session.py` `SessionStorage`: key `_messages`, JSON-serialized with the same encoder. It asserts that `request.session` exists (so SessionMiddleware must come first). It always stores everything and returns `[]` unstored. Empty stored messages are popped from the session.
- `fallback.py` `FallbackStorage`: `storage_classes = (CookieStorage, SessionStorage)`. `_get` reads each storage in order and stops when a storage returns `None` or `all_retrieved`. `_store` passes the overflow from one storage to the next, with `remove_oldest=False`. Storages that held data but now get none are flushed.
- Callers: `contrib/messages/middleware.py` (`MessageMiddleware` sets `request._messages` and calls `update(response)`, raising `ValueError` if messages are unstored and `DEBUG` is True), `contrib/messages/api.py` (`add_message`, `get_messages`, `get_level`, `set_level`; it raises `MessageFailure` without the middleware), `test/testcases.py`, and the `messages` context processor.

## 4. Tests

Run from the repo root with `./t`:

```
./t python tests/runtests.py sessions_tests messages_tests --parallel 1
./t python tests/runtests.py requests responses httpwrappers file_uploads
./t python tests/runtests.py signed_cookies_tests middleware
```

`sessions_tests` and `messages_tests` define a test class per backend and storage.
