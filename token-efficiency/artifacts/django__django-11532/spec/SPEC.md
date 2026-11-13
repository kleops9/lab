# Spec: `django/core/`, `django/core/mail/`, `django/utils/` (Django 3.0 alpha)

## Overview
- `django/core/` is the framework plumbing. It holds the exception hierarchy, request handlers, management commands, caching, file storage, serializers, validators, signing, pagination, system checks and email.
- `django/utils/` is a set of mostly standalone helpers with no framework state. Most of it is imported by the rest of Django, by `django.contrib`, and by user code. It must not import models or apps at import time.
- `django.conf.settings` is the main shared dependency. The code reads settings lazily, at call time.

## `django/core/` top level
| File | Purpose |
|---|---|
| `exceptions.py` | The shared exception types. Examples: `ImproperlyConfigured`, `ValidationError`, `ObjectDoesNotExist`, `MultipleObjectsReturned`, `FieldError`, `PermissionDenied`, `AppRegistryNotReady`, and the `SuspiciousOperation` family (`DisallowedHost`, `SuspiciousFileOperation`, `RequestDataTooBig`, ...). |
| `signing.py` | HMAC signing. `Signer`, `TimestampSigner`, `dumps`/`loads`, `BadSignature`, `SignatureExpired`. |
| `paginator.py` | `Paginator`, `Page`, `InvalidPage`, `PageNotAnInteger`, `EmptyPage`. |
| `validators.py` | `RegexValidator`, `URLValidator`, `EmailValidator`, `Min/MaxValueValidator`, `Min/MaxLengthValidator`, `DecimalValidator`, `FileExtensionValidator`, the IP validators, etc. |
| `signals.py` | The `request_started`, `request_finished` and `got_request_exception` signals. |
| `wsgi.py`, `asgi.py` | `get_wsgi_application()` and `get_asgi_application()`. These call `django.setup()` and return a handler. |

### Subpackages (not detailed here)
- `cache/`: `caches`, `cache` and `close_caches`, plus the `backends/` implementations.
- `checks/`: the check registry and the built-in checks.
- `files/`: `File`, `storage`, upload handlers and temp files.
- `handlers/`: `BaseHandler`, `WSGIHandler`, `ASGIHandler` and exception-to-response conversion.
- `management/`: `ManagementUtility`, `call_command`, `BaseCommand` and `commands/`.
- `serializers/`: the JSON, XML, Python and YAML serializers.
- `servers/`: `runserver`'s `basehttp`.

## Email: `django/core/mail/`
**`__init__.py`** is the public API. It re-exports the names from `message` and `utils`, and defines:
- `get_connection(backend=None, fail_silently=False, **kwds)`. It uses `import_string(backend or settings.EMAIL_BACKEND)` and instantiates the class with `fail_silently` and `kwds`.
- `send_mail(subject, message, from_email, recipient_list, fail_silently=False, auth_user=None, auth_password=None, connection=None, html_message=None)`. It builds an `EmailMultiAlternatives`, adds `html_message` as a `text/html` alternative if one is given, and returns the `send()` result (the number sent).
- `send_mass_mail(datatuple, ...)`. It opens one connection and sends one `EmailMessage` per tuple of `(subject, message, from_email, recipient_list)`.
- `mail_admins` and `mail_managers`. Both:
  - return `None` and do nothing if `ADMINS` or `MANAGERS` is empty;
  - raise `ValueError` unless every entry is a 2-tuple or 2-list;
  - prefix the subject with `EMAIL_SUBJECT_PREFIX` and send from `SERVER_EMAIL`.

**`message.py`**
- `EmailMessage(subject, body, from_email, to, bcc, connection, attachments, headers, cc, reply_to)`:
  - `to`, `cc`, `bcc` and `reply_to` must be a list or tuple. A plain `str` raises `TypeError`.
  - `from_email` defaults to `settings.DEFAULT_FROM_EMAIL`.
  - `body` defaults to `''`.
  - `message()` builds the MIME message. It adds `Date` (using `EMAIL_USE_LOCALTIME`) and `Message-ID` (using the cached `DNS_NAME`) unless `extra_headers` supplies them. Header names are compared case-insensitively. An extra `From` header overrides `from_email`.
  - `recipients()` returns to + cc + bcc with empty entries dropped.
  - `send()` returns 0 without opening a connection if there are no recipients. Otherwise it returns `connection.send_messages([self])`.
  - `get_connection()` creates a connection lazily and caches it on the instance.
  - `attach(filename, content, mimetype)` accepts a `MIMEBase` instance directly, or a filename plus content. It asserts that `content` is not None. It guesses the mimetype from the filename, falling back to `application/octet-stream`. Bytes content with a `text/*` mimetype is decoded as UTF-8, and if that fails the mimetype becomes `application/octet-stream`.
  - `attach_file(path)` reads a file and attaches it.
- `EmailMultiAlternatives` adds `alternatives` and `attach_alternative(content, mimetype)`.
- `SafeMIMEText`, `SafeMIMEMultipart` and `SafeMIMEMessage` route every header through `forbid_multi_line_headers`.
- `forbid_multi_line_headers(name, val, encoding)`:
  - raises `BadHeaderError` (a `ValueError`) if the value contains `\n` or `\r`;
  - RFC 2047 encodes non-ASCII values;
  - runs the address headers listed in `ADDRESS_HEADERS` through `sanitize_address`;
  - encodes Subject as a `Header` even when it is ASCII.
- `sanitize_address(addr, encoding)` takes a string or a `(name, address)` tuple. It raises `ValueError` on an unparsable address or on trailing junk after the address. It encodes the display name and a non-ASCII local part with `Header`, and an IDN domain with IDNA.
- `MIMEMixin.as_string` and `as_bytes` avoid "From " mangling. They use `\n` line endings by default.

**`utils.py`** holds `CachedDnsName` and the singleton `DNS_NAME`. `DNS_NAME.get_fqdn()` calls `socket.getfqdn()` lazily and caches the result. Tests patch it.

**`backends/`**
- `base.BaseEmailBackend` is the base class. It stores `fail_silently` and provides `open()` and `close()`, which do nothing by default. It works as a context manager. Subclasses must implement `send_messages(messages)`, which returns the count sent.
- `smtp.EmailBackend`:
  - Settings are used when the argument is `None`. These are `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS`, `EMAIL_USE_SSL`, `EMAIL_TIMEOUT` and the SSL key and cert settings.
  - `use_tls` and `use_ssl` together raise `ValueError`.
  - An `RLock` guards the connection.
  - `open()` returns `False` if the connection is already open, `True` if it created a new one, and `None` if the failure was silenced.
  - `send_messages` opens the connection if needed and closes it afterwards only if it opened it. It returns 0 for an empty list.
- `console` writes messages to stdout. `filebased` extends console and writes into the directory `EMAIL_FILE_PATH`. `dummy` discards messages. `locmem` appends to `django.core.mail.outbox`, which it creates if missing. The test runner selects `locmem` for tests.

**Callers**
- `django/contrib/auth/forms.py` and `django/contrib/auth/models.py`.
- `django/utils/log.py` (`AdminEmailHandler`).
- `django/middleware/common.py` (`BrokenLinkEmailsMiddleware`).
- `django/core/management/commands/sendtestemail.py`.
- `django/test/utils.py`, which switches `EMAIL_BACKEND` to locmem.

## `signing.py` behaviour
- `Signer(key=None, sep=':', salt=None)`:
  - `key` defaults to `settings.SECRET_KEY`.
  - `salt` defaults to the class's module and name.
  - A `sep` that is empty or consists only of `A-Za-z0-9-_=` raises `ValueError`.
  - `sign(v)` returns `v + sep + b64 HMAC-SHA1`.
  - `unsign` raises `BadSignature` if the separator is missing or the signature mismatches. The comparison uses `constant_time_compare`.
- `TimestampSigner` appends a base62 timestamp. `unsign(value, max_age=None)` raises `SignatureExpired` (a `BadSignature`) when the age exceeds `max_age`. `max_age` may be seconds or a `timedelta`.
- `dumps(obj, key, salt, serializer=JSONSerializer, compress=False)` and `loads(s, ..., max_age=None)`:
  - The output is URL-safe, signed and timestamped.
  - A leading `.` marks zlib compression. Compression is used only if it saves space.
- `get_cookie_signer` returns a signer using the `SIGNING_BACKEND` setting.

## `paginator.py` behaviour
- `Paginator(object_list, per_page, orphans=0, allow_empty_first_page=True)`.
- An unordered `QuerySet` emits `UnorderedObjectListWarning`.
- `validate_number` raises `PageNotAnInteger` for non-integers, including non-integral floats. It raises `EmptyPage` for a number below 1 or above `num_pages`. Page 1 is allowed when `allow_empty_first_page` is set.
- `get_page` never raises. It returns page 1 for a bad type and the last page when out of range.
- `page()` is strict and raises.

## `django/utils/`
**Text, encoding and safety**
- `encoding.py`:
  - `force_str`, `force_bytes`, `smart_str` and `smart_bytes`.
  - `iri_to_uri`, `uri_to_iri`, `filepath_to_uri` and `escape_uri_path`.
  - `force_text` and `smart_text` are deprecated aliases.
- `safestring.py`:
  - `mark_safe` and `SafeString` are the "already escaped" markers.
  - `mark_safe` returns objects that already have `__html__` unchanged. It wraps callables as a decorator that marks their result safe. Anything else becomes a `SafeString`.
- `html.py`:
  - `escape`, `conditional_escape` (which respects `__html__`), `format_html`, `strip_tags`, `urlize`, `escapejs`, `json_script`, `html_safe`.
- `text.py`:
  - `slugify`, `Truncator`, `wrap`, `get_valid_filename`, `get_text_list`, `compress_string`, `smart_split`, `capfirst`, `normalize_newlines`, `unescape_entities`.
- `http.py`:
  - `urlencode`, `http_date`, `parse_http_date`, `is_safe_url` (the open-redirect guard), `is_same_domain`, `base36` and `urlsafe_base64` helpers, `parse_etags`, `limited_parse_qsl`.
- `formats.py`, `dateformat.py`, `numberformat.py`, `dateparse.py`, `dates.py`, `duration.py`, `timesince.py`, `datetime_safe.py`: locale-aware formatting and date parsing.
- `translation/` provides `gettext`, `gettext_lazy`, `activate` and `get_language`. `trans_real` is used when `USE_I18N` is on, `trans_null` otherwise. `reloader.py` and `template.py` are helpers.

**Functional and structural**
- `functional.py`: `cached_property`, `lazy`, `keep_lazy`, `LazyObject`, `SimpleLazyObject`, `partition`. `django.conf.settings` is itself a `LazyObject`.
- `datastructures.py`: `MultiValueDict` (`MultiValueDictKeyError`), `OrderedSet`, `ImmutableList`, `CaseInsensitiveMapping`.
- `tree.py` (`Node`, used by the ORM `Q` and `WhereNode`), `topological_sort.py`, `hashable.py`, `itercompat.py`, `inspect.py`, `deconstruct.py` (`@deconstructible`), `decorators.py` (`decorator_from_middleware`, `method_decorator`).

**Time**
- `timezone.py`:
  - `now()` returns an aware datetime when `USE_TZ` is true, and a naive one otherwise.
  - `make_aware`, `make_naive`, `localtime`, `activate` and `override`.
  - `get_default_timezone` is cached and is cleared by the `setting_changed` signal.

**Crypto and system**
- `crypto.py`: `salted_hmac`, `get_random_string`, `constant_time_compare`, `pbkdf2`.
- `module_loading.py`: `import_string` raises `ImportError` for a bad path. `autodiscover_modules`, `module_has_submodule`.
- `autoreload.py` (the `runserver` reloader), `log.py` (`configure_logging`, `AdminEmailHandler`, `RequireDebugFalse`, `ServerFormatter`), `deprecation.py` (`RemovedInDjango31Warning`, `RemovedInDjango40Warning`, `MiddlewareMixin`, `RenameMethodsBase`), `version.py` (`get_version`), `archive.py`, `baseconv.py`, `feedgenerator.py`, `regex_helper.py`, `jslex.py`, `lorem_ipsum.py`, `termcolors.py`, `xmlutils.py`, `ipv6.py`, `cache.py` (HTTP cache headers, `patch_vary_headers`), `_os.py` (`safe_join`), `asyncio.py` (`async_unsafe`).

## Invariants and gotchas
- Header injection is blocked at the `SafeMIME*` layer. Never set headers around it.
- Settings are read at call or construct time, not import time. Tests rely on `override_settings`.
- The `*_text` encoding helpers and `django.utils.encoding` aliases are deprecated. `RemovedInDjango31Warning` marks APIs to be removed in 3.1.
- `utils` must stay free of app-registry dependencies.

## Tests
Run from the repo root with `./t python tests/runtests.py <labels>`. Example:
`./t python tests/runtests.py utils_tests signing pagination validators cache mail`
- Utilities: `tests/utils_tests/` (one `test_<module>.py` per module). Run one with `utils_tests.test_text`.
- Core: `tests/signing`, `tests/pagination`, `tests/validators`, `tests/cache`, `tests/handlers`, `tests/files`, `tests/serializers`, `tests/test_exceptions`, `tests/wsgi`, `tests/servers`, `tests/admin_scripts` (management), `tests/user_commands` (management).
- Mail: `tests/mail/` currently contains only `test_sendtestemail.py`, plus `attachments/` and `custombackend.py`. The broader mail tests are not in this checkout.
- Use `-k` or a dotted label (for example `signing.tests.TestSigner.test_sign`) to narrow a run.
