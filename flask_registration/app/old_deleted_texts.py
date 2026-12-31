"""Once per brand, at the migration (decision Gerhard, 31 December 2026): the
stored texts of contributions their authors deleted before the deletion itself
took them along (quality.forget_text). To be removed when it has run on every
brand, with its line in migrations.migrate_current and in the tick.

Left alone, only counted:
- hidden or moved by the AI or a moderator (the conduct decision still stands);
- not certain who deleted it: until 24 October 2026 a moderator could delete a
  contribution too, with the same mark. Only one that still existed on
  AUTHORS_ONLY was certainly deleted by its author.

In the stored prompt of another contribution only the deleted text goes. It is
known from the prompt of the deleted contribution itself. A text in a prompt
that belongs to no contribution of now (an older version, or one of which
nothing is left) stays and is counted.

One transaction: all or nothing, also the marker. The log and the settings get
numbers only. A contribution without any stored text left is not counted.
"""
import logging
import re
from datetime import datetime

from app import db

log = logging.getLogger(__name__)
log.setLevel(logging.INFO)

# The rule "only the author deletes" is of 24 October 2026; a week later for the deploy.
AUTHORS_ONLY = datetime(2026, 11, 1)
PREFIX = 'old_deleted_'
COUNTS = ('wiped', 'prompts_cleaned', 'skipped_hidden', 'skipped_unclear', 'prompts_unclear')
GONE = '<post>[deleted]</post>'

_EARLIER = re.compile(r'<earlier>\n(.*)\n</earlier>\n\nNew contribution to assess:', re.S)
_CONTRIBUTION = re.compile(r'\n<contribution>\n(.*?)\n</contribution>\n\n', re.S)
_ONE = re.compile(r'<post>(.*?)</post>(?=\n\n<post>|\Z)', re.S)


def counts():
    """The numbers of the run on this brand, or None when it has not run."""
    from app.models import AppSetting
    rows = {name: db.session.get(AppSetting, PREFIX + name) for name in COUNTS}
    return None if None in rows.values() else {name: row.value for name, row in rows.items()}


def _own_text(award):
    """The (English) text of a contribution, as its own prompt has it."""
    prompt = (award.prompt_text or '') if award is not None else ''
    earlier = _EARLIER.search(prompt)
    found = _CONTRIBUTION.search(prompt, earlier.end()) if earlier else None
    return found.group(1) if found else None


def _earlier_texts(prompt):
    found = _EARLIER.search(prompt or '')
    return _ONE.findall(found.group(1)) if found else []


def _without(prompt, text):
    """The prompt with one earlier contribution with exactly this text left out."""
    found = _EARLIER.search(prompt)
    block = found.group(1).replace(f'<post>{text}</post>', GONE, 1)
    return prompt[:found.start(1)] + block + prompt[found.end(1):]


def run_once():
    if counts() is not None:
        return None
    try:
        result = _run()
        from app.models import AppSetting
        for name in COUNTS:
            db.session.add(AppSetting(key=PREFIX + name, value=result[name]))
        db.session.commit()
    except Exception as exc:
        db.session.rollback()
        # Without the message: that of a database error can hold a text.
        raise RuntimeError(f'old deleted texts: nothing changed ({type(exc).__name__})') from None
    log.info('old deleted texts: %s', ', '.join(f'{name} {result[name]}' for name in COUNTS))
    return result


def _run():
    from app import quality
    from app.models import ContentTranslation, ModerationAction, Post, QualityAward
    result = dict.fromkeys(COUNTS, 0)
    limit = quality._MAX_CHARS
    awards = {award.post_id: award for award in QualityAward.query}
    translated = {pid for (pid,) in db.session.query(ContentTranslation.object_id).filter_by(object_type='posts')}
    logged = {pid for (pid,) in db.session.query(ModerationAction.target_id)
              .filter(ModerationAction.target_type == 'post', ModerationAction.snapshot.isnot(None))}

    def keeps_text(post, award, case):
        return bool(post.id in translated or post.id in logged
                    or (award is not None and (award.prompt_text or award.explanation or award.moderator_note
                                               or award.conduct_explanation or award.objections))
                    or (case is not None and (case.body_snapshot or case.explanation
                                              or any(o.text for o in case.objections))))

    known = {}     # conversation: the texts of contributions that are not wiped
    for thread_id, body in (db.session.query(Post.thread_id, Post.body)
                            .filter(Post.body.isnot(None), Post.body != Post.DELETED_BODY)):
        known.setdefault(thread_id, set()).add(body[:limit])
    for thread_id, text in (db.session.query(Post.thread_id, ContentTranslation.text)
                            .join(ContentTranslation, db.and_(ContentTranslation.object_type == 'posts',
                                                              ContentTranslation.object_id == Post.id))
                            .filter(ContentTranslation.field == 'body', Post.body != Post.DELETED_BODY)):
        known.setdefault(thread_id, set()).add((text or '')[:limit])

    gone = {}      # conversation: the texts that go from the prompts of others
    for post in Post.query.filter(Post.body == Post.DELETED_BODY).order_by(Post.id).all():
        award, case = awards.get(post.id), post.conduct_case
        if not keeps_text(post, award, case):
            continue
        text = (_own_text(award) or '')[:limit]
        last_seen = max((at for at in (post.created_at, post.edited_at) if at is not None), default=None)
        if case is not None and case.removes_from_thread:
            result['skipped_hidden'] += 1
        elif post.user_id is not None or last_seen is None or last_seen < AUTHORS_ONLY:
            result['skipped_unclear'] += 1
        else:
            quality.forget_text(post, others=False)
            result['wiped'] += 1
            if text:
                gone.setdefault(post.thread_id, []).append(text)
            continue
        if text:
            known.setdefault(post.thread_id, set()).add(text)
    db.session.flush()

    for post_id, thread_id in db.session.query(Post.id, Post.thread_id).order_by(Post.id).all():
        award = awards.get(post_id)
        if award is None or not _earlier_texts(award.prompt_text):
            continue
        before = award.prompt_text
        for text in gone.get(thread_id, ()):
            if text in _earlier_texts(award.prompt_text):
                award.prompt_text = _without(award.prompt_text, text)
        result['prompts_cleaned'] += award.prompt_text != before
        result['prompts_unclear'] += any(text != '[deleted]' and text not in known.get(thread_id, ())
                                         for text in _earlier_texts(award.prompt_text))
    db.session.flush()
    return result
