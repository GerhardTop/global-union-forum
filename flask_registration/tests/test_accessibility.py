"""
Accessibility step 1 (docs/toegankelijkheid.md, WCAG 2.2 AA): the rendered
pages checked on the rules that a machine can check. The same pages as
tests/test_no_dutch_interface.py (as a visitor and as an admin with every
role, in nl and en), each on:

- an own title in the tab (not the old default "MijnApp", not empty);
- exactly one h1 and no jump in heading levels (h2 to h4);
- the link "Skip to the content" as the first element in body, to the main;
- one main;
- a label for every visible input, select and textarea (label for, a label
  around it, aria-label or aria-labelledby);
- alt on every img (alt="" for decoration);
- an accessible name for every button and every link;
- lang on html;
- no text colour from the forbidden list (#aaa, #aaaaaa, the globe blue, the
  payoff grey) in a style attribute.

Not checked here (by hand, docs/toegankelijkheid.md): the whole path with only
the keyboard and VoiceOver.
"""
import re
from html.parser import HTMLParser

import pytest

from tests.test_delete_issue import _clean_session  # noqa: F401  (autouse fixture)
from tests.test_issue_polish import _client, _req, make_user  # noqa: F401  (fixture)
from tests.test_no_dutch_interface import ANONYMOUS_PAGES, PAGES, world  # noqa: F401  (fixture)

VOID = {'area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'source', 'track', 'wbr'}
# Public pages a visitor opens (the pages of PAGES that need no login).
PUBLIC = ['/', '/about', '/faq', '/ai', '/manifest', '/manifest/landen', '/spelregels', '/privacy', '/gerhardtop',
          '/achtergrond', '/forum', '{thread}', '/gesprekken', '{issue}', '{issue}?vergroot=feiten',
          '{issue}?vergroot=voorstellen', '{proposal}']
FORBIDDEN_TEXT_COLOUR = re.compile(
    r'(?<![\w-])color\s*:\s*(#aaa\b|#aaaaaa\b|var\(\s*--gu-globe\s*[,)]|var\(\s*--gu-payoff\s*[,)])', re.I)
NO_LABEL_TYPES = {'hidden', 'submit', 'button', 'reset', 'image'}


class Node:
    def __init__(self, tag, attrs, parent):
        self.tag, self.attrs, self.parent, self.children = tag, dict(attrs), parent, []

    def text(self):
        out = []
        for child in self.children:
            if isinstance(child, str):
                out.append(child)
            elif not child.hidden_self():
                out.append(child.name_from_content())
        return ' '.join(' '.join(out).split())

    def name_from_content(self):
        if self.tag == 'img':
            return self.attrs.get('alt') or ''
        if self.tag == 'svg':
            titles = [c for c in self.children if isinstance(c, Node) and c.tag == 'title']
            return titles[0].text() if titles else ''
        if self.attrs.get('aria-label'):
            return self.attrs['aria-label']
        return self.text()

    def hidden_self(self):
        return 'hidden' in self.attrs or self.attrs.get('aria-hidden') == 'true' or self.tag in ('template', 'script', 'style')

    def hidden(self):
        node = self
        while node is not None:
            if 'hidden' in node.attrs or node.tag == 'template' \
                    or re.search(r'display\s*:\s*none', node.attrs.get('style') or ''):
                return True
            node = node.parent
        return False

    def ancestor(self, tag):
        node = self.parent
        while node is not None:
            if node.tag == tag:
                return node
            node = node.parent
        return None

    def walk(self):
        for child in self.children:
            if isinstance(child, Node):
                yield child
                yield from child.walk()


class Tree(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node('#root', [], None)
        self.cur = self.root

    def handle_starttag(self, tag, attrs):
        node = Node(tag, attrs, self.cur)
        self.cur.children.append(node)
        if tag not in VOID:
            self.cur = node

    def handle_startendtag(self, tag, attrs):
        self.cur.children.append(Node(tag, attrs, self.cur))

    def handle_endtag(self, tag):
        node = self.cur
        while node is not None and node.tag != tag:
            node = node.parent
        if node is not None and node.parent is not None:
            self.cur = node.parent

    def handle_data(self, data):
        self.cur.children.append(data)


def parse(page):
    tree = Tree()
    tree.feed(page)
    return tree.root


def problems(page):
    root = parse(page)
    nodes = list(root.walk())
    found = []
    by_id = {n.attrs['id'] for n in nodes if n.attrs.get('id')}

    html = next((n for n in nodes if n.tag == 'html'), None)
    if html is None or not (html.attrs.get('lang') or '').strip():
        found.append('html without lang')

    title = next((n for n in nodes if n.tag == 'title'), None)
    title_text = title.text() if title else ''
    if not title_text or 'MijnApp' in title_text:
        found.append(f'title: {title_text!r}')

    live = [n for n in nodes if not n.hidden()]
    h1 = [n for n in live if n.tag == 'h1']
    if len(h1) != 1:
        found.append(f'{len(h1)} h1')
    previous = 0
    for n in live:
        if re.fullmatch(r'h[1-6]', n.tag):
            level = int(n.tag[1])
            if previous and level > previous + 1:
                found.append(f'heading jump h{previous} to h{level}: {n.text()[:40]!r}')
            previous = level

    body = next((n for n in nodes if n.tag == 'body'), None)
    first = next((c for c in body.children if isinstance(c, Node)), None) if body else None
    target = (first.attrs.get('href') or '')[1:] if first is not None and first.tag == 'a' else ''
    mains = [n for n in nodes if n.tag == 'main']
    if not target or target not in by_id or 'gu-skiplink' not in (first.attrs.get('class') or ''):
        found.append('no skip link as the first element')
    elif not mains or mains[0].attrs.get('id') != target:
        found.append('the skip link does not lead to the main')
    if len(mains) != 1:
        found.append(f'{len(mains)} main')

    labelled = {n.attrs.get('for') for n in nodes if n.tag == 'label'}
    for n in live:
        if n.tag in ('input', 'select', 'textarea'):
            if n.tag == 'input' and (n.attrs.get('type') or 'text').lower() in NO_LABEL_TYPES:
                continue
            ok = (n.attrs.get('id') and n.attrs['id'] in labelled) or n.ancestor('label') is not None \
                or (n.attrs.get('aria-label') or '').strip() or n.attrs.get('aria-labelledby')
            if not ok:
                found.append(f'{n.tag} without label: name={n.attrs.get("name")!r} id={n.attrs.get("id")!r}')
        elif n.tag == 'img' and 'alt' not in n.attrs:
            found.append(f'img without alt: {n.attrs.get("src")!r}')
        elif (n.tag == 'button' or (n.tag == 'a' and 'href' in n.attrs)) \
                and not (n.attrs.get('aria-hidden') == 'true' and n.attrs.get('tabindex') == '-1'):
            # A control hidden from assistive technology and out of the tab order (the line
            # beside the replies of a thread, next to its named toggle) needs no name.
            name = (n.attrs.get('aria-label') or '').strip() or n.attrs.get('aria-labelledby') \
                or (n.attrs.get('title') or '').strip() or n.text()
            if not name:
                found.append(f'{n.tag} without a name: class={n.attrs.get("class")!r} href={n.attrs.get("href")!r}')
        style = n.attrs.get('style') or ''
        if FORBIDDEN_TEXT_COLOUR.search(style):
            found.append(f'forbidden text colour: {style!r}')
    return found


def _report(found):
    return '\n' + '\n'.join(f'{path}: {problem}' for path, items in found.items() for problem in items)


def _check(client, paths, lang, found):
    for path in paths:
        resp = _req(client, 'GET', path)
        assert resp.status_code == 200, (lang, path, resp.status_code)
        for problem in problems(resp.get_data(as_text=True)):
            found.setdefault(path, []).append(problem)


@pytest.mark.parametrize('lang', ['nl', 'en'])
def test_the_pages_as_an_admin(app, db, world, lang):
    admin, pages = world
    found = {}
    _check(_client(app, admin, lang), pages, lang, found)
    assert found == {}, _report(found)


@pytest.mark.parametrize('lang', ['nl', 'en'])
def test_the_pages_as_a_visitor(app, db, world, lang):
    _admin, pages = world
    paths = {p: pages[PAGES.index(p)] for p in PUBLIC}
    found = {}
    _check(_client(app, None, lang), list(paths.values()) + ANONYMOUS_PAGES, lang, found)
    assert found == {}, _report(found)


@pytest.mark.parametrize('lang', ['nl', 'en'])
def test_the_pages_of_events_step_1g(app, db, make_user, monkeypatch, lang):
    """Events step 1g with EVENTS on: the page Events in its states, change
    and withdraw a request, the moderators' requests and events, the user page
    with the right, login and sign-up with the line to the page Events, the
    page for an unknown code (404), the FAQ and the privacy statement."""
    from tests.test_events_organise import pages_1g
    monkeypatch.setitem(app.config, 'EVENTS', True)
    found = {}
    for client, path, status in pages_1g(app, make_user, lang):
        resp = _req(client, 'GET', path)
        assert resp.status_code == status, (lang, path, resp.status_code)
        for problem in problems(resp.get_data(as_text=True)):
            found.setdefault(path, []).append(problem)
    assert found == {}, _report(found)


@pytest.mark.parametrize('lang', ['nl', 'en'])
def test_the_pages_of_events_step_1h(app, db, make_user, monkeypatch, lang):
    """Events step 1h with EVENTS on: the form "New event" (with the time
    zone, also after an error), the settings, and the event page without
    issues as organiser (the strip with the invitation, "At yours") and as a
    participant with and without "Participants may add issues"."""
    from tests.test_events_manage import _event
    monkeypatch.setitem(app.config, 'EVENTS', True)
    organiser, member = make_user(organise=True), make_user()
    event = _event(organiser, format='hybrid', timezone='America/New_York')
    open_event = _event(organiser, format='online', location='', open_for_issues='1')
    db.session.commit()
    org = _client(app, organiser, lang)
    _req(org, 'POST', '/events/nieuw', data={'name': 'x', 'format': 'location', 'location': 'y',
                                              'timezone': 'Mars/Olympus', 'event_day': '2027-01-15'})
    found = {}
    pages = [(org, '/events/nieuw'), (org, '/events/nieuw'), (org, f'/events/{event.code}/instellingen'),
             (org, f'/{event.code}'), (_client(app, member, lang), f'/{event.code}'),
             (_client(app, member, lang), f'/{open_event.code}'), (_client(app, None, lang), f'/{event.code}')]
    for n, (client, path) in enumerate(pages):
        resp = _req(client, 'GET', path)
        assert resp.status_code == 200, (lang, path, resp.status_code)
        page = resp.get_data(as_text=True)
        if n == 0:
            assert 'aria-invalid="true"' in page and 'evTzError' in page   # the error page is checked too
        for problem in problems(page):
            found.setdefault(f'{n} {path}', []).append(problem)
    assert found == {}, _report(found)


def test_the_time_zone_field_and_the_invitation_by_the_rules(app, db, make_user, monkeypatch):
    """docs/toegankelijkheid.md: the field Time zone with a label and its
    hint; "Copy invitation" a button with text; the copied text announced
    (role="status"); "At yours" plain text (no aria-live); the empty box a
    real link."""
    from tests.test_events_manage import _event
    monkeypatch.setitem(app.config, 'EVENTS', True)
    organiser = make_user(organise=True)
    event = _event(organiser, format='hybrid')
    client = _client(app, organiser, 'nl')
    form = _req(client, 'GET', '/events/nieuw').get_data(as_text=True)
    assert '<label for="evTz">' in form and 'aria-describedby="evTzHint"' in form and 'id="evTzHint"' in form
    page = _req(client, 'GET', f'/events/{event.code}/beheer').get_data(as_text=True)   # step 1r: Invite on Manage
    page += _req(client, 'GET', f'/{event.code}').get_data(as_text=True)
    button = page.split('id="copyInvite"')[1].split('</button>')[0]
    assert 'Uitnodiging kopi' in button and 'aria-label' not in button
    assert '<div id="inviteCopied" role="status"' in page
    local = page.split('id="eventLocal"')[1].split('></p>')[0]
    assert 'aria-live' not in local and 'role=' not in local
    # Step 1o3 (T8): the empty list is one line; "+ New issue" is a real link in the head of the list.
    head = page.split('<div class="gu-eventpage__listhead">')[1].split('</div>')[0]
    assert '<a href="' in head and '<button' not in head and 'Nog geen vraagstukken.' in page
    # The time zone icon: a real button with an accessible name, the globe aria-hidden.
    tz = page.split('<span class="gu-tz">')[1].split('</span>\n</span>')[0]
    assert '<button type="button"' in tz and 'aria-label="Tijdzone: Amsterdam"' in tz and 'aria-expanded="false"' in tz
    assert 'aria-hidden="true"' in tz and 'role="tooltip"' in tz


@pytest.mark.parametrize('lang', ['nl', 'en'])
def test_the_event_page_for_a_visitor_of_step_1i(app, db, make_user, monkeypatch, lang):
    """Events step 1i (K18): the event page at /<code> for a visitor without
    an account, with the block "Take part in this event" (a real h2 after the
    h1, the buttons real links), with and without issues; the page Events at
    /events; an unknown code."""
    from tests.test_events_manage import _event, _issue_in
    monkeypatch.setitem(app.config, 'EVENTS', True)
    organiser = make_user(organise=True)
    empty, full = _event(organiser), _event(organiser)
    _issue_in(full, organiser)
    visitor = _client(app, None, lang)
    found = {}
    for path, status in ((f'/{empty.code}', 200), (f'/{full.code}', 200), ('/events', 200), ('/ZZZZ2222', 404)):
        resp = _req(visitor, 'GET', path)
        assert resp.status_code == status, (lang, path, resp.status_code)
        page = resp.get_data(as_text=True)
        if path.endswith(empty.code):
            block = page.split('class="gu-eventpage__join"')[1].split('</section>')[0]
            assert '<h2 id="joinTitle"' in block and block.count('<a href="') == 2 and '<button' not in block
            heads = re.findall(r'<(h[1-6])\b', page[page.index('<main'):])
            assert heads[:2] == ['h1', 'h2']
        for problem in problems(page):
            found.setdefault(path, []).append(problem)
    assert found == {}, _report(found)


def pages_1j(app, make_user, lang):
    """Events step 1j: (client, path) of the new and changed screens: the
    event page with the card "Phase of the event" as organiser and as a
    participant (with "Follow this event"), the confirmation, the issue form
    inside the event, the settings with fixed voting rules."""
    from datetime import datetime, timedelta
    from tests.test_events_manage import _event, _issue_in
    organiser, member = make_user(organise=True), make_user()
    event = _event(organiser, open_for_issues='1')
    _issue_in(event, organiser)
    # Step 1o3 (D-5): running, so that a participant may add an issue.
    event.days[0].starts_at = datetime.utcnow() - timedelta(hours=1)
    event.days[0].ends_at = datetime.utcnow() + timedelta(hours=2)
    locked = _event(organiser)
    locked.everyone_votes_locked_at = datetime.utcnow()
    locked.days[0].starts_at = datetime.utcnow() - timedelta(hours=1)
    locked.days[0].ends_at = datetime.utcnow() + timedelta(hours=2)
    # Step 1k: the confirmation before Voting, with the warning block.
    voting = _event(organiser)
    for issue in (voting, _issue_in(voting, organiser)):
        issue.phase = 'bijstellen'
    from app import db as _db
    _db.session.commit()
    org, mem = _client(app, organiser, lang), _client(app, member, lang)
    return [(org, f'/{event.code}'), (mem, f'/{event.code}'), (org, f'/events/{event.code}/volgende-fase'),
            (org, f'/gesprekken/nieuw?event={event.code}'), (mem, f'/gesprekken/nieuw?event={event.code}'),
            (org, f'/events/{locked.code}/instellingen'), (org, f'/{locked.code}'), (org, '/events/nieuw'),
            (org, f'/events/{voting.code}/volgende-fase')]


def pages_1n(app, make_user, lang):
    """Events step 1n, step 1o3: (client, path) of Have your say with an issue
    of a public event, /events as the organiser (the pencil) and as a
    participant (the bin and the question), and the page Stop taking part."""
    from tests.test_events_manage import _event, _issue_in
    from app import db as _db, events
    organiser, member = make_user(organise=True), make_user()
    event = _event(organiser, format='hybrid')
    _issue_in(event, organiser)
    shared = _event(organiser)
    _issue_in(shared, organiser)
    events.share(shared, organiser)
    _db.session.commit()
    client, other = _client(app, organiser, lang), _client(app, member, lang)
    _req(other, 'GET', f'/{event.code}')
    return [(client, '/gesprekken'), (client, '/gesprekken?filter=event'), (client, '/events'), (other, '/events'),
            (other, f'/events/{event.code}/niet-meer-meedoen')]


@pytest.mark.parametrize('lang', ['nl', 'en'])
def test_the_pages_of_events_step_1n(app, db, make_user, monkeypatch, lang):
    """Events step 1n, step 1o3: the pencil and the bin on /events are links
    with an accessible name and an aria-hidden icon; the question in the row
    gets the focus; the pages pass the general checks."""
    monkeypatch.setitem(app.config, 'EVENTS', True)
    found = {}
    for n, (client, path) in enumerate(pages_1n(app, make_user, lang)):
        resp = _req(client, 'GET', path)
        assert resp.status_code == 200, (lang, path, resp.status_code)
        page = resp.get_data(as_text=True)
        if n in (2, 3):
            for icon in re.findall(r'<a class="gu-yourevents__icon"[^>]*>.*?</a>', page, re.S):
                assert 'aria-label="' in icon and 'title="' in icon and 'aria-hidden="true"' in icon
        if n == 3:
            assert 'class="gu-yourevents__question" tabindex="-1"' in page
        for problem in problems(page):
            found.setdefault(f'{n} {path}', []).append(problem)
    assert found == {}, _report(found)


def pages_1m(app, make_user, lang):
    """Events step 1m: (client, path) of the settings with the section
    "Delete event", the confirmation (also with the error at the field), and
    /moderator/events with the links and the log, as an admin."""
    from tests.test_events_manage import _event, _issue_in
    organiser, admin = make_user(organise=True), make_user(admin=True)
    event = _event(organiser)
    _issue_in(event, organiser)
    gone = _event(organiser)
    org = _client(app, organiser, lang)
    _req(org, 'POST', f'/events/{gone.code}/verwijderen', data={'confirm_name': gone.name})
    wrong = _client(app, organiser, lang)
    _req(wrong, 'POST', f'/events/{event.code}/verwijderen', data={'confirm_name': 'x'})
    return [(org, f'/events/{event.code}/instellingen'), (org, f'/events/{event.code}/verwijderen'),
            (wrong, f'/events/{event.code}/verwijderen'), (_client(app, admin, lang), '/moderator/events')]


@pytest.mark.parametrize('lang', ['nl', 'en'])
def test_the_pages_of_events_step_1m(app, db, make_user, monkeypatch, lang):
    """Events step 1m: the section with an h2, the confirmation with an h1,
    the warning with role note, the error at the field (aria-invalid and
    aria-describedby), the log with a heading."""
    monkeypatch.setitem(app.config, 'EVENTS', True)
    found = {}
    for n, (client, path) in enumerate(pages_1m(app, make_user, lang)):
        resp = _req(client, 'GET', path)
        assert resp.status_code == 200, (lang, path, resp.status_code)
        page = resp.get_data(as_text=True)
        if n == 0:
            assert '<h2 id="eventDelHead">' in page.split('class="gu-eventdel"')[1]
        if n in (1, 2):
            assert re.findall(r'<(h[1-6])\b', page[page.index('<main'):])[:1] == ['h1']
            assert 'class="gu-del__warn" role="note"' in page
        if n == 2:
            field = page.split('name="confirm_name"')[1].split('>')[0]
            assert 'aria-invalid="true" aria-describedby="confirmNameError"' in field and 'id="confirmNameError"' in page
        if n == 3:
            assert 'id="eventsLogHead"' in page
        for problem in problems(page):
            found.setdefault(f'{n} {path}', []).append(problem)
    assert found == {}, _report(found)


@pytest.mark.parametrize('lang', ['nl', 'en'])
def test_the_pages_of_events_step_1j(app, db, make_user, monkeypatch, lang):
    """Events step 1j: the card "Phase of the event" (an h2, the bar with
    aria-current), the confirmation (its own page with an h1), "Follow this
    event" (aria-pressed), the line per state (plain text), the fixed voting
    rules (aria-describedby) and the issue form inside an event."""
    monkeypatch.setitem(app.config, 'EVENTS', True)
    found = {}
    for n, (client, path) in enumerate(pages_1j(app, make_user, lang)):
        resp = _req(client, 'GET', path)
        assert resp.status_code == 200, (lang, path, resp.status_code)
        page = resp.get_data(as_text=True)
        if n in (0, 1):
            card = page.split('<div class="gu-eventfase"')[1].split('id="listTitle"')[0]
            assert '<h2 id="eventPhaseTitle"' in card and 'aria-current="step"' in card
        if n == 1:
            assert 'gu-eventpage__followform' not in page   # step 1o3: no following
        if n == 2:
            assert re.findall(r'<(h[1-6])\b', page[page.index('<main'):])[:1] == ['h1']
        if n == 5:
            for name in ('support_threshold', 'proposal_threshold_pct', 'show_interim', 'final_vote'):
                field = page.split(f'name="{name}"')[1].split('>')[0]
                assert 'disabled aria-describedby="rulesLocked"' in field, name
        if n == 8:
            # Step 1k: the warning is not colour alone (an icon and text), role note, an h1.
            alert = page.split('class="gu-alert gu-alert--warn" role="note">')[1].split('</form>')[0]
            assert '<svg' in alert and 'aria-hidden="true"' in alert and '<p>' in alert
            assert re.findall(r'<(h[1-6])\b', page[page.index('<main'):])[:1] == ['h1']
        if n == 6:
            line = page.split('<p class="gu-eventstate">')[1].split('</p>')[0]
            assert 'role=' not in line and 'aria-live' not in line
        for problem in problems(page):
            found.setdefault(f'{n} {path}', []).append(problem)
    assert found == {}, _report(found)


# ── The checker itself ───────────────────────────────────────────────────

GOOD = ('<!DOCTYPE html><html lang="nl"><head><title>X · Global Union</title></head><body>'
        '<a href="#inhoud" class="gu-skiplink">Naar de inhoud</a><main id="inhoud"><h1>T</h1><h2>S</h2>'
        '<label for="a">A</label><input id="a"><img src="x" alt=""><button aria-label="Sluiten"><svg></svg></button>'
        '<a href="/x"><svg><title>Profiel</title></svg></a></main></body></html>')


def test_a_good_page_has_no_problems():
    assert problems(GOOD) == []


def test_a_hidden_control_out_of_the_tab_order_needs_no_name():
    hidden = '<button type="button" class="line" tabindex="-1" aria-hidden="true"></button>'
    assert problems(GOOD.replace('</main>', hidden + '</main>')) == []
    # Hidden but still in the tab order, or out of it but not hidden: a name is needed.
    for half in ('<button type="button" aria-hidden="true"></button>', '<button type="button" tabindex="-1"></button>'):
        assert any('button without a name' in p for p in problems(GOOD.replace('</main>', half + '</main>')))


@pytest.mark.parametrize('change, problem', [
    (('<title>X · Global Union</title>', '<title>MijnApp</title>'), 'title'),
    (('<h1>T</h1>', ''), '0 h1'),
    (('<h2>S</h2>', '<h3>S</h3>'), 'heading jump'),
    (('<a href="#inhoud" class="gu-skiplink">Naar de inhoud</a>', ''), 'no skip link'),
    (('<label for="a">A</label>', ''), 'input without label'),
    (('alt=""', ''), 'img without alt'),
    (('aria-label="Sluiten"', ''), 'button without a name'),
    (('<title>Profiel</title>', ''), 'a without a name'),
    (('lang="nl"', ''), 'html without lang'),
    (('<h2>S</h2>', '<h2 style="color: #aaa">S</h2>'), 'forbidden text colour'),
    (('<h2>S</h2>', '<h2 style="color:var(--gu-globe)">S</h2>'), 'forbidden text colour'),
])
def test_the_checker_finds(change, problem):
    page = GOOD.replace(*change)
    assert any(p.startswith(problem) for p in problems(page)), problems(page)


def test_decoration_in_the_globe_blue_is_allowed():
    assert problems(GOOD.replace('<h2>S</h2>', '<h2>S<span style="background:var(--gu-globe)"></span></h2>')) == []


def test_every_page_has_its_own_title_block():
    """Every template that extends base.html sets its own title, so the
    default of base.html never shows (not every page is rendered above)."""
    import glob
    import os
    root = os.path.join(os.path.dirname(__file__), '..', 'app', 'templates')
    missing = []
    for path in glob.glob(os.path.join(root, '**', '*.html'), recursive=True):
        with open(path, encoding='utf-8') as f:
            source = f.read()
        if re.search(r'{%\s*extends\s+["\']base\.html["\']', source) and not re.search(r'{%\s*block title\s*%}', source):
            missing.append(os.path.relpath(path, root))
    assert missing == []
    with open(os.path.join(root, 'base.html'), encoding='utf-8') as f:
        assert 'MijnApp' not in f.read()
