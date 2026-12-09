"""Dynamic scoring decay for geo challenges.

Mirrors CTFd's dynamic challenge decay (CTFd/plugins/dynamic_challenges/decay.py).
Kept local because older CTFd 3.x releases don't ship an importable decay module.
"""
from __future__ import division

from CTFd.models import Solves
from CTFd.utils.modes import get_model

from .logic import linear_value, logarithmic_value


def get_solve_count(challenge):
    Model = get_model()

    solve_count = (
        Solves.query.join(Model, Solves.account_id == Model.id)
        .filter(
            Solves.challenge_id == challenge.id,
            Model.hidden == False,  # noqa: E712
            Model.banned == False,  # noqa: E712
        )
        .count()
    )
    return solve_count


def linear(challenge):
    return linear_value(
        challenge.initial,
        challenge.decay,
        challenge.minimum,
        get_solve_count(challenge),
    )


def logarithmic(challenge):
    return logarithmic_value(
        challenge.initial,
        challenge.decay,
        challenge.minimum,
        get_solve_count(challenge),
    )


DECAY_FUNCTIONS = {
    "linear": linear,
    "logarithmic": logarithmic,
}
