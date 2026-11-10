import datetime
import gzip

from django.conf import settings
from django.contrib.sessions.backends.cache import SessionStore as CacheStore
from django.contrib.sessions.backends.db import SessionStore as DBStore
from django.contrib.sessions.backends.file import SessionStore as FileStore
from django.contrib.sessions.backends.signed_cookies import (
    SessionStore as SignedStore,
)
from django.contrib.sessions.middleware import SessionMiddleware
from django.contrib.sessions.models import Session
from django.contrib.sessions.serializers import JSONSerializer
from django.core import signing
from django.http import HttpResponse, HttpResponsePermanentRedirect
from django.middleware.clickjacking import XFrameOptionsMiddleware
from django.middleware.common import CommonMiddleware
from django.middleware.csrf import (
    CSRF_SECRET_LENGTH, CSRF_TOKEN_LENGTH, _mask_cipher_secret,
    _unmask_cipher_token, get_token, rotate_token,
)
from django.middleware.gzip import GZipMiddleware
from django.middleware.http import ConditionalGetMiddleware
from django.middleware.security import SecurityMiddleware
from django.test import RequestFactory, SimpleTestCase, TestCase, override_settings
from django.utils.cache import get_max_age


class SessionBackendTests(TestCase):
    def test_db_store_roundtrip(self):
        s = DBStore()
        s['a'] = 1
        s.save()
        self.assertTrue(s.exists(s.session_key))
        s2 = DBStore(s.session_key)
        self.assertEqual(s2['a'], 1)
        self.assertEqual(Session.objects.get(pk=s.session_key).session_key, s.session_key)

    def test_db_delete_and_flush(self):
        s = DBStore()
        s['a'] = 1
        s.save()
        key = s.session_key
        s.flush()
        self.assertIsNone(s.session_key)
        self.assertFalse(DBStore().exists(key))
        self.assertEqual(DBStore(key).load(), {})

    def test_base_dict_api(self):
        s = DBStore()
        self.assertIsNone(s.get('x'))
        self.assertEqual(s.setdefault('x', 5), 5)
        self.assertEqual(s.pop('x'), 5)
        self.assertEqual(s.pop('x', 'd'), 'd')
        s.update({'k': 1})
        self.assertIn('k', s)
        self.assertEqual(list(s.keys()), ['k'])
        self.assertEqual(list(s.items()), [('k', 1)])
        self.assertTrue(s.modified)
        with self.assertRaises(KeyError):
            s['missing']

    def test_accessed_modified_flags(self):
        s = DBStore()
        self.assertFalse(s.accessed)
        self.assertFalse(s.modified)
        s.get('a')
        self.assertTrue(s.accessed)
        self.assertFalse(s.modified)
        s['a'] = 1
        self.assertTrue(s.modified)

    def test_invalid_key_is_replaced_on_create(self):
        s = DBStore('short')
        self.assertEqual(s.load(), {})
        self.assertIsNone(s.session_key)

    def test_cycle_key_keeps_data(self):
        s = DBStore()
        s['a'] = 1
        s.save()
        old = s.session_key
        s.cycle_key()
        self.assertNotEqual(old, s.session_key)
        self.assertEqual(s['a'], 1)
        self.assertFalse(DBStore().exists(old))

    def test_test_cookie(self):
        s = DBStore()
        self.assertFalse(s.test_cookie_worked())
        s.set_test_cookie()
        self.assertTrue(s.test_cookie_worked())
        s.delete_test_cookie()
        self.assertFalse(s.test_cookie_worked())

    def test_expiry_defaults_and_set(self):
        s = DBStore()
        self.assertEqual(s.get_expiry_age(), settings.SESSION_COOKIE_AGE)
        self.assertFalse(s.get_expire_at_browser_close())
        s.set_expiry(0)
        self.assertTrue(s.get_expire_at_browser_close())
        s.set_expiry(100)
        self.assertEqual(s.get_expiry_age(), 100)
        self.assertEqual(s['_session_expiry'], 100)
        s.set_expiry(None)
        self.assertNotIn('_session_expiry', s)

    def test_cache_store(self):
        s = CacheStore()
        s['a'] = 1
        s.save()
        self.assertEqual(CacheStore(s.session_key)['a'], 1)
        s.delete()
        self.assertFalse(CacheStore().exists(s.session_key))

    def test_file_store(self):
        with override_settings(SESSION_FILE_PATH=__import__('tempfile').mkdtemp()):
            s = FileStore()
            s['a'] = 1
            s.save()
            self.assertEqual(FileStore(s.session_key)['a'], 1)
            s.delete()
            self.assertEqual(FileStore(s.session_key).load(), {})

    def test_signed_cookie_store(self):
        s = SignedStore()
        s['a'] = 1
        s.save()
        self.assertEqual(SignedStore(s.session_key)['a'], 1)
        self.assertEqual(SignedStore('garbage').load(), {})

    def test_json_serializer(self):
        ser = JSONSerializer()
        self.assertEqual(ser.loads(ser.dumps({'a': [1, 2]})), {'a': [1, 2]})
        self.assertEqual(ser.dumps({'a': 1}), b'{"a":1}')

    def test_clear_expired(self):
        Session.objects.create(session_key='x' * 32, session_data='', expire_date=datetime.datetime(2000, 1, 1))
        DBStore.clear_expired()
        self.assertFalse(Session.objects.filter(session_key='x' * 32).exists())


class SessionMiddlewareTests(TestCase):
    def run_mw(self, view):
        request = RequestFactory().get('/')
        mw = SessionMiddleware(view)
        return request, mw(request)

    def test_sets_cookie_when_modified(self):
        def view(request):
            request.session['a'] = 1
            return HttpResponse()
        request, response = self.run_mw(view)
        morsel = response.cookies[settings.SESSION_COOKIE_NAME]
        self.assertEqual(morsel.value, request.session.session_key)
        self.assertEqual(morsel['max-age'], settings.SESSION_COOKIE_AGE)
        self.assertEqual(response['Vary'], 'Cookie')

    def test_no_cookie_when_untouched(self):
        request, response = self.run_mw(lambda r: HttpResponse())
        self.assertNotIn(settings.SESSION_COOKIE_NAME, response.cookies)
        self.assertNotIn('Vary', response)

    def test_accessed_adds_vary_only(self):
        def view(request):
            request.session.get('a')
            return HttpResponse()
        request, response = self.run_mw(view)
        self.assertEqual(response['Vary'], 'Cookie')
        self.assertNotIn(settings.SESSION_COOKIE_NAME, response.cookies)

    def test_empty_session_deletes_cookie(self):
        request = RequestFactory().get('/')
        request.COOKIES[settings.SESSION_COOKIE_NAME] = 'a' * 32

        def view(r):
            r.session.flush()
            return HttpResponse()
        response = SessionMiddleware(view)(request)
        self.assertEqual(response.cookies[settings.SESSION_COOKIE_NAME].value, '')

    def test_500_response_not_saved(self):
        def view(request):
            request.session['a'] = 1
            return HttpResponse(status=500)
        request, response = self.run_mw(view)
        self.assertNotIn(settings.SESSION_COOKIE_NAME, response.cookies)


class CommonMiddlewareTests(SimpleTestCase):
    rf = RequestFactory()

    @override_settings(APPEND_SLASH=True, ROOT_URLCONF='middleware.urls')
    def test_append_slash_redirect(self):
        request = self.rf.get('/slash')
        response = CommonMiddleware(lambda r: HttpResponse(status=404))(request)
        self.assertIsInstance(response, HttpResponsePermanentRedirect)
        self.assertEqual(response['Location'], '/slash/')

    @override_settings(APPEND_SLASH=False, ROOT_URLCONF='middleware.urls')
    def test_no_append_slash(self):
        response = CommonMiddleware(lambda r: HttpResponse(status=404))(self.rf.get('/slash'))
        self.assertEqual(response.status_code, 404)

    @override_settings(PREPEND_WWW=True, ALLOWED_HOSTS=['*'])
    def test_prepend_www(self):
        request = self.rf.get('/path', HTTP_HOST='example.com')
        response = CommonMiddleware(lambda r: HttpResponse())(request)
        self.assertEqual(response.status_code, 301)
        self.assertEqual(response['Location'], 'http://www.example.com/path')

    @override_settings(DISALLOWED_USER_AGENTS=[__import__('re').compile('bad')])
    def test_disallowed_user_agent(self):
        from django.core.exceptions import PermissionDenied
        with self.assertRaises(PermissionDenied):
            CommonMiddleware(lambda r: HttpResponse())(self.rf.get('/', HTTP_USER_AGENT='bad bot'))

    def test_content_length_set(self):
        response = CommonMiddleware(lambda r: HttpResponse('abc'))(self.rf.get('/'))
        self.assertEqual(response['Content-Length'], '3')


class CSRFUtilTests(SimpleTestCase):
    def test_mask_unmask(self):
        secret = 'a' * CSRF_SECRET_LENGTH
        token = _mask_cipher_secret(secret)
        self.assertEqual(len(token), CSRF_TOKEN_LENGTH)
        self.assertEqual(_unmask_cipher_token(token), secret)

    def test_get_token_and_rotate(self):
        request = RequestFactory().get('/')
        token = get_token(request)
        self.assertEqual(len(token), CSRF_TOKEN_LENGTH)
        self.assertTrue(request.META['CSRF_COOKIE_USED'])
        old = request.META['CSRF_COOKIE']
        rotate_token(request)
        self.assertNotEqual(request.META['CSRF_COOKIE'], old)
        self.assertTrue(request.META['CSRF_COOKIE_USED'])


class OtherMiddlewareTests(SimpleTestCase):
    rf = RequestFactory()

    def test_xframe_default_and_exempt(self):
        mw = XFrameOptionsMiddleware(lambda r: HttpResponse())
        self.assertEqual(mw(self.rf.get('/'))['X-Frame-Options'], 'DENY')

        def exempt(r):
            resp = HttpResponse()
            resp.xframe_options_exempt = True
            return resp
        self.assertNotIn('X-Frame-Options', XFrameOptionsMiddleware(exempt)(self.rf.get('/')))

    @override_settings(X_FRAME_OPTIONS='SAMEORIGIN')
    def test_xframe_setting(self):
        mw = XFrameOptionsMiddleware(lambda r: HttpResponse())
        self.assertEqual(mw(self.rf.get('/'))['X-Frame-Options'], 'SAMEORIGIN')

    def test_gzip_compresses_long_content(self):
        body = b'x' * 1000
        response = GZipMiddleware(lambda r: HttpResponse(body))(
            self.rf.get('/', HTTP_ACCEPT_ENCODING='gzip'))
        self.assertEqual(response['Content-Encoding'], 'gzip')
        self.assertEqual(gzip.decompress(response.content), body)
        self.assertEqual(response['Vary'], 'Accept-Encoding')

    def test_gzip_skips_short_or_unaccepted(self):
        mw = GZipMiddleware(lambda r: HttpResponse(b'short'))
        self.assertNotIn('Content-Encoding', mw(self.rf.get('/', HTTP_ACCEPT_ENCODING='gzip')))
        mw = GZipMiddleware(lambda r: HttpResponse(b'x' * 1000))
        self.assertNotIn('Content-Encoding', mw(self.rf.get('/')))

    def test_conditional_get_etag_304(self):
        mw = ConditionalGetMiddleware(lambda r: HttpResponse('hello'))
        first = mw(self.rf.get('/'))
        etag = first['ETag']
        second = mw(self.rf.get('/', HTTP_IF_NONE_MATCH=etag))
        self.assertEqual(second.status_code, 304)

    def test_conditional_get_ignores_post(self):
        resp = ConditionalGetMiddleware(lambda r: HttpResponse('hi'))(self.rf.post('/'))
        self.assertNotIn('ETag', resp)

    @override_settings(SECURE_CONTENT_TYPE_NOSNIFF=True, SECURE_BROWSER_XSS_FILTER=True,
                       SECURE_HSTS_SECONDS=10, SECURE_HSTS_INCLUDE_SUBDOMAINS=True,
                       SECURE_REFERRER_POLICY='same-origin')
    def test_security_headers(self):
        resp = SecurityMiddleware(lambda r: HttpResponse())(self.rf.get('/', secure=True))
        self.assertEqual(resp['X-Content-Type-Options'], 'nosniff')
        self.assertEqual(resp['X-XSS-Protection'], '1; mode=block')
        self.assertEqual(resp['Strict-Transport-Security'], 'max-age=10; includeSubDomains')
        self.assertEqual(resp['Referrer-Policy'], 'same-origin')

    @override_settings(SECURE_HSTS_SECONDS=10)
    def test_hsts_not_on_insecure(self):
        resp = SecurityMiddleware(lambda r: HttpResponse())(self.rf.get('/'))
        self.assertNotIn('Strict-Transport-Security', resp)

    @override_settings(SECURE_SSL_REDIRECT=True, SECURE_SSL_HOST='secure.example.com')
    def test_ssl_redirect(self):
        resp = SecurityMiddleware(lambda r: HttpResponse())(self.rf.get('/p?q=1'))
        self.assertEqual(resp.status_code, 301)
        self.assertEqual(resp['Location'], 'https://secure.example.com/p?q=1')

    @override_settings(SECURE_SSL_REDIRECT=True, SECURE_REDIRECT_EXEMPT=[r'^health'])
    def test_ssl_redirect_exempt(self):
        resp = SecurityMiddleware(lambda r: HttpResponse())(self.rf.get('/health'))
        self.assertEqual(resp.status_code, 200)
