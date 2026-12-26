"""Step 3b (C): districts, the free regions of a brand with the area kind
'district' (AREA_SCOPES). A region can be anything: a province, an area, a
nature reserve, Greater Amsterdam; so a free name, not a fixed list, and not
tied to a country (the Wadden Sea lies in three). Each brand has its own
table (its own database).

The key is the name normalised (lower case, spaces, hyphens and underscores
the same, no accents) and unique: the same key gives the existing district,
also for two requests at the same time. A moderator renames and merges; a
merged district points at the one that stays (merged_into), so typing its
old name leads there."""
import re
import unicodedata
from datetime import datetime

from app import db

NAME_MAX = 120
_LINK = re.compile(r'https?:|://|www\.', re.I)
_MAX_HOPS = 20


def normalize(name):
    """The key of a name: 'Groot-Amsterdam', 'groot  amsterdam' and 'Gróót_Amsterdam' are one."""
    text = unicodedata.normalize('NFKD', name or '')
    text = ''.join(c for c in text if not unicodedata.combining(c)).lower()
    text = re.sub(r'[-_\u2010-\u2015]+', ' ', text)
    return ' '.join(text.split())[:NAME_MAX]


def clean(name):
    """(name, error): the name as it will be kept, or an error: 'empty', 'long'
    (more than NAME_MAX characters) or 'invalid' (a line break or a link)."""
    raw = name or ''
    if '\n' in raw or '\r' in raw:
        return None, 'invalid'
    text = ' '.join(raw.split())
    if not text or not normalize(text):
        return None, 'empty'
    if len(text) > NAME_MAX:
        return None, 'long'
    if _LINK.search(text):
        return None, 'invalid'
    return text, None


def resolve(district):
    """The district that stays: follows merged_into."""
    from app.models import District
    seen = 0
    while district is not None and district.merged_into_id is not None and seen < _MAX_HOPS:
        district = db.session.get(District, district.merged_into_id)
        seen += 1
    return district


def find(name):
    """The district for a name (by its key), merged ones followed; None when there is none."""
    from app.models import District
    key = normalize(name)
    if not key:
        return None
    return resolve(District.query.filter_by(key=key).first())


def get_or_create(name, user=None):
    """The district for a cleaned name: the existing one, or a new one. Two
    requests at the same time with the same new key make one: the second
    insert fails on the unique key and then finds the first. Flushes, does
    not commit."""
    from sqlalchemy.exc import IntegrityError
    from app.models import District
    found = find(name)
    if found is not None:
        return found
    district = District(name=name, key=normalize(name), created_by_id=getattr(user, 'id', None),
                        created_at=datetime.utcnow())
    try:
        with db.session.begin_nested():
            db.session.add(district)
    except IntegrityError:
        found = find(name)
        if found is None:
            raise
        return found
    return district


def choices():
    """The districts that stay, by name: the suggestions while typing."""
    from app.models import District
    return District.query.filter(District.merged_into_id.is_(None)).order_by(District.name).all()


def issue_counts():
    """{district id: number of issues}, in one query."""
    from app.models import Issue
    return dict(db.session.query(Issue.area_district_id, db.func.count(Issue.id))
                .filter(Issue.area_district_id.isnot(None), Issue.area_scope == 'district')
                .group_by(Issue.area_district_id).all())


def rename(district, name, actor):
    """Give a district a new name. Returns an error ('empty', 'long',
    'invalid', or 'exists' when another district has that key), else None.
    Logged as a moderator action. Does not commit."""
    from app import issues
    from app.models import District
    text, error = clean(name)
    if error:
        return error
    key = normalize(text)
    other = District.query.filter(District.key == key, District.id != district.id).first()
    if other is not None:
        return 'exists'
    old = district.name
    district.name, district.key = text, key
    issues.log_action(actor, 'rename_district', 'district', district.id, snapshot=f'{old}\n{text}')
    return None


def merge(source, target, actor):
    """Merge `source` into `target`: its issues go to target, and so do
    districts merged into it before; it points at target from now on. This
    cannot be undone. Logged as a moderator action. Does not commit."""
    from app import issues
    from app.models import District, Issue
    target = resolve(target)
    if source is None or target is None or source.id == target.id:
        return False
    Issue.query.filter_by(area_district_id=source.id).update({Issue.area_district_id: target.id},
                                                             synchronize_session=False)
    District.query.filter_by(merged_into_id=source.id).update({District.merged_into_id: target.id},
                                                              synchronize_session=False)
    source.merged_into_id = target.id
    issues.log_action(actor, 'merge_district', 'district', source.id, snapshot=f'{source.name}\n{target.name}')
    return True


def recent_actions(limit=20):
    from app.models import ModerationAction
    return (ModerationAction.query.filter(ModerationAction.target_type == 'district')
            .order_by(ModerationAction.created_at.desc(), ModerationAction.id.desc()).limit(limit).all())
