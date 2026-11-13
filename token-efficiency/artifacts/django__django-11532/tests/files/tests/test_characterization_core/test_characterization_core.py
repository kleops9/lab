from unittest import mock

from django.core import mail, signing, validators
from django.core.exceptions import ValidationError
from django.core.mail import EmailMessage, EmailMultiAlternatives
from django.core.mail.message import BadHeaderError, make_msgid, sanitize_address
from django.core.paginator import EmptyPage, PageNotAnInteger, Paginator
from django.test import SimpleTestCase, override_settings
from django.utils import html, text
from django.utils.datastructures import MultiValueDict, OrderedSet
from django.utils.encoding import force_bytes, force_str, iri_to_uri
from django.utils.functional import cached_property, lazy
from django.utils.http import base36_to_int, int_to_base36, urlencode
from django.utils.safestring import SafeString, mark_safe
from django.utils.text import Truncator, get_valid_filename, slugify


@override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
class MailTests(SimpleTestCase):
    def test_send_mail_locmem(self):
        self.assertEqual(mail.send_mail('Subj', 'Body', 'a@x.com', ['b@x.com']), 1)
        m = mail.outbox[0]
        self.assertEqual((m.subject, m.body, m.from_email, m.to), ('Subj', 'Body', 'a@x.com', ['b@x.com']))

    def test_message_headers(self):
        msg = EmailMessage('S', 'B', 'a@x.com', ['b@x.com'], cc=['c@x.com'], reply_to=['r@x.com'])
        out = msg.message()
        self.assertEqual(out['To'], 'b@x.com')
        self.assertEqual(out['Cc'], 'c@x.com')
        self.assertEqual(out['Reply-To'], 'r@x.com')
        self.assertEqual(msg.recipients(), ['b@x.com', 'c@x.com'])
        self.assertIn('Message-ID', out)

    def test_header_injection(self):
        with self.assertRaises(BadHeaderError):
            EmailMessage('a\nb', 'B', 'a@x.com', ['b@x.com']).message()

    def test_to_must_be_list(self):
        with self.assertRaises(TypeError):
            EmailMessage(to='b@x.com')

    def test_alternatives_and_attachments(self):
        msg = EmailMultiAlternatives('S', 'text', 'a@x.com', ['b@x.com'])
        msg.attach_alternative('<b>x</b>', 'text/html')
        self.assertEqual(msg.message().get_content_type(), 'multipart/alternative')
        msg.attach('f.txt', 'data', 'text/plain')
        self.assertEqual(msg.message().get_content_type(), 'multipart/mixed')
        self.assertEqual(msg.alternatives, [('<b>x</b>', 'text/html')])

    def test_non_ascii_subject_encoded(self):
        out = EmailMessage('héllo', 'B', 'a@x.com', ['b@x.com']).message()
        self.assertEqual(out['Subject'], '=?utf-8?b?aMOpbGxv?=')

    def test_sanitize_address(self):
        self.assertEqual(sanitize_address('Tó <to@example.com>', 'utf-8'), '=?utf-8?b?VMOz?= <to@example.com>')
        self.assertEqual(sanitize_address(('N', 'a@x.com'), 'utf-8'), '=?utf-8?q?N?= <a@x.com>')

    def test_msgid_domain(self):
        self.assertTrue(make_msgid(domain='example.com').endswith('@example.com>'))

    def test_mail_admins_and_managers(self):
        with self.settings(ADMINS=[('A', 'a@x.com')], MANAGERS=[('M', 'm@x.com')]):
            mail.mail_admins('s', 'b')
            mail.mail_managers('s', 'b')
        self.assertEqual(mail.outbox[0].to, ['a@x.com'])
        self.assertEqual(mail.outbox[1].to, ['m@x.com'])
        self.assertTrue(mail.outbox[0].subject.startswith('[Django] '))


class PaginatorTests(SimpleTestCase):
    def test_pages(self):
        p = Paginator(list(range(10)), 3)
        self.assertEqual((p.count, p.num_pages), (10, 4))
        self.assertEqual(list(p.page(4)), [9])
        self.assertTrue(p.page(1).has_next())
        self.assertFalse(p.page(1).has_previous())
        self.assertEqual(p.page(2).start_index(), 4)

    def test_errors(self):
        p = Paginator([1, 2], 1)
        with self.assertRaises(EmptyPage):
            p.page(3)
        with self.assertRaises(PageNotAnInteger):
            p.page('x')
        self.assertEqual(p.get_page(99).number, 2)
        self.assertEqual(p.get_page('x').number, 1)

    def test_orphans_and_empty(self):
        self.assertEqual(Paginator(range(10), 3, orphans=1).num_pages, 3)
        self.assertEqual(Paginator([], 3).num_pages, 1)
        self.assertEqual(Paginator([], 3, allow_empty_first_page=False).num_pages, 0)


class SigningValidatorTests(SimpleTestCase):
    def test_signer_roundtrip(self):
        s = signing.Signer(key='k')
        self.assertEqual(s.unsign(s.sign('v')), 'v')
        with self.assertRaises(signing.BadSignature):
            s.unsign('v:bad')

    def test_dumps_loads(self):
        tok = signing.dumps({'a': 1}, salt='s')
        self.assertEqual(signing.loads(tok, salt='s'), {'a': 1})
        with self.assertRaises(signing.BadSignature):
            signing.loads(tok, salt='other')

    def test_validators(self):
        validators.validate_email('a@b.com')
        with self.assertRaises(ValidationError) as cm:
            validators.validate_email('nope')
        self.assertEqual(cm.exception.code, 'invalid')
        with self.assertRaises(ValidationError):
            validators.MaxLengthValidator(2)('abc')
        validators.URLValidator()('http://example.com/x')
        with self.assertRaises(ValidationError):
            validators.URLValidator()('example')
        validators.validate_ipv46_address('::1')

    def test_validation_error_forms(self):
        self.assertEqual(ValidationError('m').messages, ['m'])
        self.assertEqual(ValidationError({'f': 'm'}).message_dict, {'f': ['m']})
        self.assertEqual(ValidationError('%(a)s', params={'a': 1}).messages, ['1'])


class UtilsTests(SimpleTestCase):
    def test_text(self):
        self.assertEqual(slugify(' Héllo World!'), 'hello-world')
        self.assertEqual(slugify('é', allow_unicode=True), 'é')
        self.assertEqual(get_valid_filename('a b/c.txt'), 'a_bc.txt')
        self.assertEqual(Truncator('one two three').words(2), 'one two…')
        self.assertEqual(Truncator('abcdef').chars(4), 'abc…')
        self.assertEqual(text.capfirst('abc'), 'Abc')
        self.assertEqual(text.camel_case_to_spaces('FooBar'), 'foo bar')

    def test_html(self):
        self.assertEqual(html.escape('<&>"\''), '&lt;&amp;&gt;&quot;&#x27;')
        self.assertEqual(html.strip_tags('<b>x</b>y'), 'xy')
        self.assertEqual(html.format_html('<i>{}</i>', '<'), '<i>&lt;</i>')

    def test_safestring(self):
        s = mark_safe('<b>')
        self.assertIsInstance(s, SafeString)
        self.assertIsInstance(s + s, SafeString)
        self.assertNotIsInstance(s + '<', SafeString)

    def test_multivaluedict(self):
        d = MultiValueDict({'a': [1, 2]})
        self.assertEqual((d['a'], d.getlist('a'), d.getlist('z')), (2, [1, 2], []))
        d.appendlist('a', 3)
        self.assertEqual(d.getlist('a'), [1, 2, 3])
        with self.assertRaises(KeyError):
            d['z']

    def test_orderedset(self):
        s = OrderedSet([3, 1, 3, 2])
        self.assertEqual(list(s), [3, 1, 2])
        s.discard(1)
        self.assertEqual(len(s), 2)

    def test_functional(self):
        calls = []

        class A:
            @cached_property
            def x(self):
                calls.append(1)
                return 5
        a = A()
        self.assertEqual((a.x, a.x, len(calls)), (5, 5, 1))
        self.assertEqual(str(lazy(lambda: 'v', str)()), 'v')

    def test_encoding_http(self):
        self.assertEqual(force_bytes('é'), b'\xc3\xa9')
        self.assertEqual(force_str(b'a'), 'a')
        self.assertEqual(iri_to_uri('/é'), '/%C3%A9')
        self.assertEqual(urlencode({'a': [1, 2]}, doseq=True), 'a=1&a=2')
        self.assertEqual(int_to_base36(35), 'z')
        self.assertEqual(base36_to_int('z'), 35)
