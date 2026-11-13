import json

from django.conf import settings
from django.contrib.messages import constants
from django.contrib.messages.storage.base import Message
from django.contrib.messages.storage.cookie import CookieStorage
from django.contrib.messages.storage.session import SessionStorage
from django.contrib.sessions.backends.base import UpdateError
from django.contrib.sessions.backends.cache import SessionStore as CacheStore
from django.contrib.sessions.backends.db import SessionStore as DBStore
from django.contrib.sessions.backends.signed_cookies import (
    SessionStore as SignedStore,
)
from django.core.exceptions import DisallowedHost, SuspiciousOperation
from django.http import (
    HttpRequest, HttpResponse, HttpResponseNotAllowed,
    HttpResponsePermanentRedirect, HttpResponseRedirect, JsonResponse,
    QueryDict, SimpleCookie, StreamingHttpResponse, parse_cookie,
)
from django.http.multipartparser import MultiPartParserError
from django.http.response import DisallowedRedirect
from django.test import (
    RequestFactory, SimpleTestCase, TestCase, override_settings,
)
from django.utils.datastructures import MultiValueDict


class QueryDictTests(SimpleTestCase):
    def test_parse_and_access(self):
        q = QueryDict('a=1&a=2&b=3')
        self.assertEqual(q['a'], '2')
        self.assertEqual(q.getlist('a'), ['1', '2'])
        self.assertEqual(q.get('missing', 'd'), 'd')
        self.assertEqual(q.getlist('missing'), [])
        with self.assertRaises(KeyError):
            q['missing']

    def test_immutable_by_default(self):
        q = QueryDict('a=1')
        with self.assertRaisesMessage(AttributeError, 'This QueryDict instance is immutable'):
            q['a'] = 'x'
        m = q.copy()
        m['a'] = 'x'
        m.appendlist('a', 'y')
        self.assertEqual(m.urlencode(), 'a=x&a=y')
        self.assertEqual(q['a'], '1')

    def test_urlencode_safe_and_empty(self):
        q = QueryDict(mutable=True)
        q['next'] = '/a b/'
        self.assertEqual(q.urlencode(), 'next=%2Fa+b%2F')
        self.assertEqual(q.urlencode(safe='/'), 'next=/a%20b/')
        self.assertEqual(QueryDict('').urlencode(), '')

    def test_bytes_and_blank_values(self):
        q = QueryDict(b'a=%C3%A9&b')
        self.assertEqual(q['a'], '\xe9')
        self.assertEqual(q['b'], '')

    def test_fromkeys_and_pop(self):
        q = QueryDict.fromkeys(['a', 'b'], value='z')
        self.assertEqual(q.getlist('a'), ['z'])
        m = QueryDict('a=1&a=2', mutable=True)
        self.assertEqual(m.pop('a'), ['1', '2'])

    def test_multivaluedict(self):
        self.assertEqual(MultiValueDict({'a': [1, 2]})['a'], 2)


class HttpResponseTests(SimpleTestCase):
    def test_defaults(self):
        r = HttpResponse('hi')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r['Content-Type'], 'text/html; charset=utf-8')
        self.assertEqual(r.content, b'hi')
        self.assertEqual(r.reason_phrase, 'OK')

    def test_write_and_iter(self):
        r = HttpResponse()
        r.write('a')
        r.write(b'b')
        self.assertEqual(r.content, b'ab')
        self.assertEqual(list(r), [b'', b'a', b'b'])

    def test_headers_case_insensitive(self):
        r = HttpResponse()
        r['X-Foo'] = 'bar'
        self.assertEqual(r['x-foo'], 'bar')
        self.assertTrue(r.has_header('X-FOO'))
        del r['x-foo']
        self.assertFalse(r.has_header('X-Foo'))

    def test_header_newline_rejected(self):
        r = HttpResponse()
        with self.assertRaises(Exception):
            r['X'] = 'a\nb'

    def test_invalid_status(self):
        with self.assertRaises(ValueError):
            HttpResponse(status=99)
        self.assertEqual(HttpResponse(status=418).reason_phrase, 'Unknown Status Code')

    def test_cookies(self):
        r = HttpResponse()
        r.set_cookie('a', 'b', max_age=10, httponly=True, samesite='lax')
        self.assertEqual(r.cookies['a']['max-age'], 10)
        self.assertTrue(r.cookies['a']['httponly'])
        r.delete_cookie('a')
        self.assertEqual(r.cookies['a']['max-age'], 0)
        self.assertEqual(r.cookies['a'].value, '')
        with self.assertRaises(ValueError):
            r.set_cookie('a', samesite='bad')

    def test_delete_cookie_secure_prefix(self):
        r = HttpResponse()
        r.delete_cookie('__Secure-x')
        self.assertTrue(r.cookies['__Secure-x']['secure'])

    def test_signed_cookie(self):
        r = HttpResponse()
        r.set_signed_cookie('s', 'v', salt='x')
        req = HttpRequest()
        req.COOKIES['s'] = r.cookies['s'].value
        self.assertEqual(req.get_signed_cookie('s', salt='x'), 'v')
        self.assertIsNone(req.get_signed_cookie('s', default=None, salt='y'))

    def test_redirects(self):
        r = HttpResponseRedirect('/x/')
        self.assertEqual((r.status_code, r['Location']), (302, '/x/'))
        self.assertEqual(HttpResponsePermanentRedirect('/y').status_code, 301)
        with self.assertRaises(DisallowedRedirect):
            HttpResponseRedirect('javascript:x')

    def test_not_allowed(self):
        r = HttpResponseNotAllowed(['GET', 'POST'])
        self.assertEqual(r.status_code, 405)
        self.assertEqual(r['Allow'], 'GET, POST')

    def test_json_response(self):
        r = JsonResponse({'a': 1})
        self.assertEqual(r['Content-Type'], 'application/json')
        self.assertEqual(json.loads(r.content), {'a': 1})
        with self.assertRaises(TypeError):
            JsonResponse([1])
        self.assertEqual(JsonResponse([1], safe=False).content, b'[1]')

    def test_streaming(self):
        r = StreamingHttpResponse(iter(['a', 'b']))
        self.assertTrue(r.streaming)
        self.assertEqual(list(r), [b'a', b'b'])
        with self.assertRaises(AttributeError):
            r.content


class HttpRequestTests(SimpleTestCase):
    def test_get_host_and_scheme(self):
        req = RequestFactory().get('/p/?x=1', HTTP_HOST='testserver')
        self.assertEqual(req.get_host(), 'testserver')
        self.assertEqual(req.scheme, 'http')
        self.assertEqual(req.GET['x'], '1')
        self.assertEqual(req.get_full_path(), '/p/?x=1')
        self.assertEqual(req.build_absolute_uri('/z'), 'http://testserver/z')
        self.assertFalse(req.is_secure())

    def test_disallowed_host(self):
        req = RequestFactory().get('/', HTTP_HOST='evil.com')
        with self.assertRaises(DisallowedHost):
            req.get_host()

    @override_settings(ALLOWED_HOSTS=['.ok.com'])
    def test_allowed_host_with_port(self):
        req = RequestFactory().get('/', HTTP_HOST='a.ok.com:8000')
        self.assertEqual(req.get_host(), 'a.ok.com:8000')

    def test_post_body(self):
        req = RequestFactory().post('/', {'a': 'b'})
        self.assertEqual(req.POST['a'], 'b')
        self.assertEqual(req.method, 'POST')

    def test_json_content_not_parsed(self):
        req = RequestFactory().post('/', {'a': 1}, content_type='application/json')
        self.assertEqual(len(req.POST), 0)

    def test_bad_multipart(self):
        req = RequestFactory().post('/', b'x', content_type='multipart/form-data')
        with self.assertRaises(MultiPartParserError):
            req.POST

    def test_accepts(self):
        req = RequestFactory().get('/', HTTP_ACCEPT='text/html')
        self.assertTrue(req.accepts('text/html'))
        self.assertFalse(req.accepts('application/json'))

    def test_parse_cookie(self):
        self.assertEqual(parse_cookie('a=b; c=d'), {'a': 'b', 'c': 'd'})
        self.assertEqual(parse_cookie('noeq'), {'': 'noeq'})
        self.assertEqual(SimpleCookie().output(), '')


class MessageStorageTests(SimpleTestCase):
    def make_request(self):
        req = RequestFactory().get('/')
        req.session = {}
        return req

    def test_message_basics(self):
        m = Message(constants.ERROR, 'oops', extra_tags='x')
        self.assertEqual(str(m), 'oops')
        self.assertEqual(m.tags, 'x error')
        self.assertEqual(m.level_tag, 'error')
        self.assertEqual(Message(99, 'a').level_tag, '')
        self.assertEqual(Message(1, 'a'), Message(1, 'a'))

    def test_session_storage_add_and_iterate(self):
        req = self.make_request()
        s = SessionStorage(req)
        s.add(constants.INFO, 'one')
        s.add(constants.DEBUG, 'dropped')  # below default level INFO
        self.assertEqual(len(s), 1)
        self.assertEqual([str(m) for m in s], ['one'])
        self.assertTrue(s.used)
        s.update(HttpResponse())
        self.assertEqual(len(SessionStorage(req)), 0)

    def test_unused_messages_persist(self):
        req = self.make_request()
        s = SessionStorage(req)
        s.add(constants.WARNING, 'keep')
        s.update(HttpResponse())
        self.assertEqual([str(m) for m in SessionStorage(req)], ['keep'])

    def test_level_control(self):
        s = SessionStorage(self.make_request())
        self.assertEqual(s.level, constants.INFO)
        s.level = constants.DEBUG
        s.add(constants.DEBUG, 'd')
        self.assertEqual(len(s), 1)
        del s.level
        self.assertEqual(s.level, constants.INFO)

    def test_empty_message_ignored(self):
        s = SessionStorage(self.make_request())
        s.add(constants.INFO, '')
        self.assertEqual(len(s), 0)

    def test_cookie_storage_roundtrip(self):
        s = CookieStorage(self.make_request())
        s.add(constants.SUCCESS, 'hello', extra_tags='t')
        resp = HttpResponse()
        s.update(resp)
        req2 = RequestFactory().get('/')
        req2.COOKIES['messages'] = resp.cookies['messages'].value
        msgs = list(CookieStorage(req2))
        self.assertEqual([(m.level, m.message, m.extra_tags) for m in msgs],
                         [(constants.SUCCESS, 'hello', 't')])

    def test_cookie_storage_tampered(self):
        req = RequestFactory().get('/')
        req.COOKIES['messages'] = 'garbage'
        self.assertEqual(list(CookieStorage(req)), [])

    def test_cookie_cleared_when_empty(self):
        resp = HttpResponse()
        CookieStorage(self.make_request()).update(resp)
        self.assertNotIn('messages', resp.cookies)


class SessionBackendTests(TestCase):
    def test_basic_dict_api(self):
        store = DBStore()
        self.assertIsNone(store.get('a'))
        store['a'] = 1
        self.assertTrue(store.modified)
        self.assertEqual(store.setdefault('b', 2), 2)
        self.assertEqual(store.pop('a'), 1)
        self.assertEqual(store.pop('zz', 'd'), 'd')
        self.assertIn('b', store)
        self.assertEqual(list(store.items()), [('b', 2)])
        store.clear()
        self.assertIsNone(store.get('b'))

    def test_db_store_save_load_delete(self):
        s = DBStore()
        s['k'] = 'v'
        s.save()
        self.assertTrue(DBStore().exists(s.session_key))
        self.assertEqual(DBStore(s.session_key)['k'], 'v')
        s.delete()
        self.assertIsNone(DBStore(s.session_key).get('k'))

    def test_create_and_key(self):
        s = DBStore()
        s.create()
        self.assertEqual(len(s.session_key), 32)
        self.assertTrue(s.modified)

    def test_invalid_key_ignored(self):
        self.assertIsNone(DBStore('short').session_key)

    def test_cycle_key_and_flush(self):
        s = DBStore()
        s['k'] = 1
        s.save()
        old = s.session_key
        s.cycle_key()
        self.assertNotEqual(s.session_key, old)
        self.assertEqual(s['k'], 1)
        s.flush()
        self.assertIsNone(s.session_key)
        self.assertEqual(dict(s.items()), {})

    def test_save_without_existing_row_raises(self):
        with self.assertRaises(UpdateError):
            DBStore('a' * 32).save()

    def test_expiry(self):
        s = DBStore()
        self.assertEqual(s.get_expiry_age(), settings.SESSION_COOKIE_AGE)
        s.set_expiry(0)
        self.assertTrue(s.get_expire_at_browser_close())
        s.set_expiry(100)
        self.assertEqual(s.get_expiry_age(), 100)
        s.set_expiry(None)
        self.assertEqual(s.get_expiry_age(), settings.SESSION_COOKIE_AGE)

    def test_encode_decode(self):
        s = DBStore()
        self.assertEqual(s.decode(s.encode({'a': [1]})), {'a': [1]})

    def test_cache_store(self):
        s = CacheStore()
        s['x'] = 1
        s.save()
        self.assertEqual(CacheStore(s.session_key)['x'], 1)

    def test_signed_cookie_store(self):
        s = SignedStore()
        s['x'] = 1
        s.save()
        self.assertEqual(SignedStore(s.session_key)['x'], 1)
        self.assertEqual(SignedStore('junk').load(), {})
        self.assertFalse(s.exists('anything'))

    def test_exception_hierarchy(self):
        self.assertTrue(issubclass(DisallowedHost, SuspiciousOperation))
