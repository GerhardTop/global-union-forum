"""Step 4, part D: the block "Now", "What can you do?" and "Next" under the
phase bar of an issue, and the support bar of a proposal
(docs/design/wikipolitics/vraagstuk-fase1.html to fase5.html).

A setting per brand (PHASE_GUIDE; on for Wikipolitics, off for gu). The
texts follow the phase of the issue, the phases it has (issue.phases), its
real rules (the support threshold, the share of votes needed) and the rights
of the reader: an action is only listed when the reader may do it now. The
working of the issue does not change.
"""
from flask_babel import gettext as _, ngettext

from app import tenants


def enabled():
    return bool(tenants.setting('PHASE_GUIDE'))


def phase_title(issue, key):
    """The name of a phase, as in the phase bar (issues/_steps.html)."""
    if key == 'feiten':
        return _('Making proposals')
    if key == 'bijstellen':
        n = len([p for p in issue.issue_proposals if not p.is_final and not p.is_hidden])
        return ngettext('Adjust the proposal', 'Adjust the proposals', n)
    if key == 'stemmen':
        from app import issue_lifecycle
        return issue_lifecycle.phase_name(key)   # as on the phase bar
    if key == 'samenvatten':
        return _('Summary proposal')
    if key == 'eindstemming':
        return _('Final vote')
    return _('Follow-up')


def _now_text(issue, key):
    if key == 'feiten':
        if issue.has_voting:
            # TRANSLATORS: the block "Now" of an issue in its first phase; %(num)d is the support threshold.
            return ngettext('Bring in facts, take part in the discussion and make a proposal. If %(num)d person '
                            'supports your proposal, it goes on the voting list.',
                            'Bring in facts, take part in the discussion and make a proposal. If %(num)d people '
                            'support your proposal, it goes on the voting list.', issue.support_threshold)
        # TRANSLATORS: the block "Now" of an issue in its first phase, for an issue without voting.
        return _('Bring in facts, take part in the discussion and make a proposal.')
    if key == 'bijstellen':
        # TRANSLATORS: the block "Now" of an issue in the phase in which proposals are adjusted.
        return _('Whoever made a proposal can now improve it. Every change becomes a new version, so you can see '
                 'what changed.')
    if key == 'stemmen':
        # TRANSLATORS: the block "Now" in the voting phase; %(pct)s is a percentage such as 50.
        return _('Vote on every proposal on the voting list. A proposal is adopted with more than %(pct)s%% in '
                 'favour.', pct=issue.proposal_threshold_pct)
    if key == 'samenvatten' and issue.has_final_phase:
        # TRANSLATORS: the block "Now" in the phase of the summary proposal, when the vote on it is the next phase.
        return _('The initiator makes one proposal based on all proposals and the discussion. Everyone can respond '
                 'to it, and the initiator can still adjust it.')
    if key == 'eindstemming':
        # TRANSLATORS: the block "Now" in the phase of the final vote; %(pct)s is a percentage such as 50.
        return _('Vote on the summary proposal. It is adopted with more than %(pct)s%% in favour.',
                 pct=issue.proposal_threshold_pct)
    if key == 'samenvatten':
        # TRANSLATORS: the block "Now" in the phase of the summary proposal.
        return _('The initiator makes one proposal based on all proposals and the discussion. Then you vote on it '
                 'once more.')
    # TRANSLATORS: the block "Now" in the follow-up phase.
    return _('Here you read what happens with the outcome: conversations, media and implementation.')


def _next_text(key):
    if key == 'bijstellen':
        # TRANSLATORS: the block "Next" of an issue: what the phase of adjusting is.
        return _('Whoever made a proposal improves it with what they heard.')
    if key == 'stemmen':
        # TRANSLATORS: the block "Next" of an issue: what the voting phase is.
        return _('The proposals on the voting list are voted on.')
    if key == 'samenvatten':
        # TRANSLATORS: the block "Next" of an issue: what the phase of the summary proposal is.
        return _('The initiator combines the best ideas.')
    if key == 'eindstemming':
        # TRANSLATORS: the block "Next" of an issue: what the phase of the final vote is.
        return _('The summary proposal is voted on.')
    # TRANSLATORS: the block "Next" of an issue: what the follow-up phase is.
    return _('You follow what happens with the outcome.')


def _actions(issue, user, rights):
    """(text, link or None) for what this reader may do now."""
    from flask import url_for
    key = issue.phase
    signed_in = getattr(user, 'is_authenticated', False)
    out = []
    if not signed_in:
        from app import events
        closed_event = issue.event_id is not None and events.is_closed(issue.event)   # K28: nothing to take part in
        if key in ('feiten', 'bijstellen', 'stemmen', 'samenvatten', 'eindstemming') and not issue.is_closed and not closed_event:
            # TRANSLATORS: in the block "What can you do?" of an issue, for a visitor.
            out.append((_('Read the facts and the discussion'), None))
            # TRANSLATORS: in the block "What can you do?" of an issue, for a visitor: a link to signing up.
            out.append((_('Sign up to take part'), url_for('auth.register')))
        elif key == 'vervolg' and issue.followups:
            out.append((_('Read the latest update'), None))
        return out
    if key == 'feiten':
        if rights['fact']:
            # TRANSLATORS: in the block "What can you do?" of an issue.
            out.append((_('Add a fact with a source'), None))
        if rights['talk']:
            # TRANSLATORS: in the block "What can you do?" of an issue.
            out.append((_('Take part in the discussion'), None))
        if rights['propose'] and issue.has_voting:
            # TRANSLATORS: in the block "What can you do?" of an issue.
            out.append((_('Make a proposal or support one'), None))
        elif rights['propose']:
            # TRANSLATORS: in the block "What can you do?" of an issue without voting.
            out.append((_('Make a proposal'), None))
    elif key == 'bijstellen':
        # TRANSLATORS: in the block "What can you do?" of an issue in the phase of adjusting.
        out.append((_('Read the new versions'), None))
        if rights['talk']:
            # TRANSLATORS: in the block "What can you do?" of an issue in the phase of adjusting.
            out.append((_('Respond to a proposal'), None))
        if rights['revise']:
            # TRANSLATORS: in the block "What can you do?" of an issue in the phase of adjusting.
            out.append((_('Adjust your own proposal'), None))
    elif key == 'stemmen':
        # TRANSLATORS: in the block "What can you do?" of an issue in the voting phase.
        out.append((_('Read the proposals and the facts'), None))
        if rights['vote']:
            # TRANSLATORS: in the block "What can you do?" of an issue in the voting phase.
            out.append((_('Vote for, against or abstain'), None))
    elif key == 'samenvatten' and issue.has_final_phase:
        if rights['final']:
            out.append((_('Make the summary proposal'), None))
        elif rights['revise']:
            # TRANSLATORS: in the block "What can you do?" for whoever may adjust the summary proposal, in its phase.
            out.append((_('Adjust the summary proposal'), None))
        # TRANSLATORS: in the block "What can you do?" in the phase of the summary proposal: of the earlier vote.
        out.append((_('See the result per proposal'), None))
        if rights['summary']:
            # TRANSLATORS: in the block "What can you do?" in the phase of the summary proposal and of the final vote.
            out.append((_('Read the summary proposal'), None))
        if rights['talk'] and rights['summary']:
            # TRANSLATORS: in the block "What can you do?" in the phase of the summary proposal.
            out.append((_('Respond to the summary proposal'), None))
        elif rights['talk']:
            out.append((_('Discuss what should go into it'), None))
    elif key == 'eindstemming':
        out.append((_('Read the summary proposal'), None))
        if rights['vote']:
            # TRANSLATORS: in the block "What can you do?" of an issue in the phase of the final vote.
            out.append((_('Vote for, against or abstain'), None))
    elif key == 'samenvatten':
        if rights['final']:
            # TRANSLATORS: in the block "What can you do?" for the initiator, in the phase of the summary proposal.
            out.append((_('Make the summary proposal'), None))
        # TRANSLATORS: in the block "What can you do?" in the phase of the summary proposal.
        out.append((_('See the result per proposal'), None))
        if rights['talk']:
            # TRANSLATORS: in the block "What can you do?" in the phase of the summary proposal.
            out.append((_('Discuss what should go into it'), None))
        if rights['vote']:
            # TRANSLATORS: in the block "What can you do?" in the phase of the summary proposal.
            out.append((_('Vote on the summary proposal later'), None))
    else:
        if issue.followups:
            # TRANSLATORS: in the block "What can you do?" in the follow-up phase.
            out.append((_('Read the latest update'), None))
        if not rights['following']:
            # TRANSLATORS: in the block "What can you do?" in the follow-up phase.
            out.append((_('Follow the issue for news'), None))
        if user.can_contribute():
            # TRANSLATORS: in the block "What can you do?" in the follow-up phase: a link to a new issue.
            out.append((_('Start a new issue yourself'), url_for('issues.new')))
    return out


def guide(issue, user, *, fact=False, talk=False, propose=False, final=False, following=False,
          voting_right=None):
    """What the block shows, or None (setting off, or a closed issue)."""
    if not enabled() or issue.is_closed:
        return None
    phases = list(issue.phases)
    key = issue.phase
    if key not in phases:
        return None
    index = phases.index(key)
    from app import issue_proposals as ip
    revise = (any(ip.can_revise(p, user) for p in issue.issue_proposals)
              if key == 'bijstellen' or (key == 'samenvatten' and issue.has_final_phase) else False)
    summary = any(p.is_final and not p.is_hidden for p in issue.issue_proposals)
    rights = {'fact': fact, 'talk': talk, 'propose': propose, 'final': final, 'following': following,
              'revise': revise, 'summary': summary, 'vote': bool(voting_right and voting_right.get('can_vote')) and issue.has_voting}
    following_key = phases[index + 1] if index + 1 < len(phases) else None
    return {
        'step': index + 1, 'total': len(phases), 'key': key,
        'title': phase_title(issue, key), 'text': _now_text(issue, key),
        'actions': _actions(issue, user, rights),
        'next': (phase_title(issue, following_key), _next_text(following_key)) if following_key else None,
        # Where the pointer under the phase bar stands, in percent of its width.
        'at': round(100 * (index + 0.5) / len(phases), 2),
    }


def support_bar(count, threshold):
    """The segments of the support bar (filled, total), or None when the
    threshold is too large for segments; the status text says the numbers."""
    if not threshold or threshold > 12:
        return None
    return min(count, threshold), threshold


def support_bars(issue, rows):
    """{proposal id: (filled, segments)} for the proposals that collect support now."""
    if not enabled() or not issue.has_voting or issue.phase != 'feiten' or issue.is_closed:
        return {}   # support is only collected in the first phase
    from app import issue_proposals as ip
    out = {}
    for proposal, count in rows:
        key, info = ip.status(proposal, count)
        if key == 'steun':
            bar = support_bar(*info)
            if bar:
                out[proposal.id] = bar
    return out
