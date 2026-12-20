"""The error mail (app/mail.py, report_error and send_error_email): it goes to
ERROR_MAIL_TO and not at all when that is empty; the message and the
traceback are HTML-escaped; no form contents, cookies, query strings or email
addresses, only the path, the method, the type of error, a user id and the
traceback. Failures in background tasks (translations after saving, the
daily digest) mail through the same function, with the same one mail per
kind of error. Resend is replaced by a stand-in: no network.
"""
import re

import pytest
import resend

import app as app_module
from app import mail
from tests.test_issue_polish import _req, make_user  # noqa: F401  (fixture)

TO = 'errors@example.org'


@pytest.fixture(autouse=True)
def _fresh(app, monkeypatch):
    app_module._error_mail_last_sent.clear()
    monkeypatch.setitem(app.config, 'ERROR_MAIL_TO', TO)
    monkeypatch.setenv('RESEND_API_KEY', 'fake')
    yield
    app_module._error_mail_last_sent.clear()


@pytest.fixture()
def sent(monkeypatch):
    mails = []
    monkeypatch.setattr(resend.Emails, 'send', staticmethod(lambda params: mails.append(params) or {'id': 'x'}))
    return mails


@pytest.fixture()
def boom(app):
    """A route that crashes with a message holding markup and an address."""

    def _boom():
        raise ValueError('<script>alert(1)</script> for someone@example.com')

    if 'test_error_mail_boom' not in app.view_functions:
        was = getattr(app, '_got_first_request', False)
        app._got_first_request = False
        try:
            app.add_url_rule('/__error_mail_boom__', 'test_error_mail_boom', _boom, methods=['GET', 'POST'])
        finally:
            app._got_first_request = was
    original = app.config.get('PROPAGATE_EXCEPTIONS')
    app.config['PROPAGATE_EXCEPTIONS'] = False
    yield
    app.config['PROPAGATE_EXCEPTIONS'] = original


def test_a_crash_mails_error_mail_to_without_personal_data(app, make_user, sent, boom):
    member = make_user()
    from tests.test_session_timeout import _signed_in
    client = _signed_in(app, member)
    client.set_cookie('lang', 'nl', domain='localhost')
    resp = client.post('/__error_mail_boom__?token=geheimetoken',
                       data={'body': 'Mijn geheime bijdrage', 'email': 'lid@example.net'})
    assert resp.status_code == 500
    assert len(sent) == 1
    m = sent[0]
    assert m['to'] == [TO]
    assert m['subject'] == 'Global Union Forum: 500 error'
    assert not re.search(r'[\u2013\u2014]', m['subject']) and m['subject'].isascii()
    body = m['html']
    assert 'POST /__error_mail_boom__' in body and 'ValueError' in body
    assert f'<td>{member.id}</td>' in body                       # a user id may
    assert '<script>' not in body and '&lt;script&gt;' in body   # escaped
    assert 'Traceback' in body
    for private in ('Mijn geheime bijdrage', 'lid@example.net', 'someone@example.com', member.email,
                    'geheimetoken', 'session=', 'lang=nl'):
        assert private not in body, private


def test_no_error_mail_to_no_mail(app, sent, boom, monkeypatch, caplog):
    monkeypatch.setitem(app.config, 'ERROR_MAIL_TO', '')
    resp = app.test_client().get('/__error_mail_boom__')
    assert resp.status_code == 500
    assert sent == []
    assert any('ERROR_MAIL_TO is not set' in r.getMessage() for r in caplog.records)


def test_the_values_of_a_failed_sql_statement_stay_out():
    text = ('(sqlite3.IntegrityError) UNIQUE constraint failed: users.email\n'
            '[SQL: INSERT INTO users (email) VALUES (?)]\n'
            "[parameters: ('iemand@example.com', 'Jan Jansen')]\n"
            '(Background on this error at: https://sqlalche.me/e/20/gkpj)')
    out = mail.scrub(text)
    assert 'iemand@example.com' not in out and 'Jan Jansen' not in out
    assert '[SQL: INSERT INTO users (email) VALUES (?)]' in out and 'parameters: left out' in out


def test_one_mail_per_kind_of_error_also_for_background_tasks(app, sent):
    with app.app_context():
        assert mail.report_error(KeyError('x'), task='daily digest') is True
        assert mail.report_error(KeyError('y'), task='content translations (tick)') is False
        assert mail.report_error(TypeError('z'), task='daily digest') is True
    assert [m['subject'] for m in sent] == ['Global Union Forum: error in a background task'] * 2
    assert 'Task' in sent[0]['html'] and 'daily digest' in sent[0]['html']
    assert 'Request' not in sent[0]['html']


def test_a_failed_translation_after_saving_mails(app, sent, monkeypatch):
    from app import content_jobs

    def broken():
        raise LookupError('no models')
    monkeypatch.setattr(content_jobs, '_models', broken)
    content_jobs.run(app, [('post', 1)])
    assert len(sent) == 1
    assert 'LookupError' in sent[0]['html'] and 'content translations (after saving)' in sent[0]['html']


def test_a_failed_digest_mails(app, db, make_user, sent, monkeypatch):
    from app import digest, issue_lifecycle
    user = make_user()

    def broken(*a, **k):
        raise OSError('mail service down')
    monkeypatch.setattr(digest, 'send_for', broken)
    monkeypatch.setattr(issue_lifecycle, 'notifiable_issues', lambda: [1])
    monkeypatch.setattr(issue_lifecycle, 'recipients', lambda issue: {user.id})
    with app.app_context():
        assert digest.run_daily() == 0
    assert len(sent) == 1
    assert 'OSError' in sent[0]['html'] and 'daily digest' in sent[0]['html']
