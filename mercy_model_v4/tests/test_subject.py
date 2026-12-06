"""Subject identity — Mercy, the user, and the relation between them."""

from __future__ import annotations

import pytest

from mercy_v4.subject import (
    SELF, SubjectError, is_subject, kind, parties, qualify, relation, user,
)


# -- the vocabulary --------------------------------------------------------

def test_the_three_kinds():
    assert kind(SELF) == "self"
    assert kind(user("Roy")) == "user"
    assert kind(relation("mercy", "roy")) == "relation"


def test_user_names_are_normalised():
    assert user("Roy") == user("roy") == user("  ROY  ") == "user:roy"


def test_a_relation_is_symmetric():
    """Sorting the parties is what makes this one subject rather than two."""
    assert relation("roy", "mercy") == relation("mercy", "roy") == "rel:mercy+roy"


def test_parties_round_trip():
    assert parties(SELF) == ("mercy",)
    assert parties(user("roy")) == ("roy",)
    assert set(parties(relation("mercy", "roy"))) == {"mercy", "roy"}


def test_reserved_characters_cannot_forge_a_subject():
    """A value containing a delimiter must not be able to masquerade as another
    subject — e.g. `user("a+b")` reading back as a relation."""
    for bad in ("a+b", "a:b", "a|b", "a b", "", "   "):
        with pytest.raises(SubjectError):
            user(bad)
    with pytest.raises(SubjectError):
        relation("roy", "roy")           # a relation needs two distinct parties


def test_is_subject_rejects_arbitrary_strings():
    assert is_subject(SELF) and is_subject(user("roy"))
    assert not is_subject("name")
    assert not is_subject("mercy")


def test_qualify_is_unambiguous():
    assert qualify(SELF, "name") == "self|name"
    assert qualify(user("roy"), "name") == "user:roy|name"
    assert qualify(SELF, "name") != qualify(user("roy"), "name")


# -- the bug this batch exists to fix --------------------------------------

def test_mercys_name_and_the_users_name_no_longer_collide():
    """Before subjects: `/seed name = Mercy` then "my name is Roy" produced
    `create_needs_check_preserve_active` — the being and its user were treated as
    one subject, so their names were rival claims about the same thing."""
    from mercy_v4 import COMMIT_ACTIVE_NEW, BeliefStore, VALIDATED

    s = BeliefStore()
    s.seed("name", "Mercy")                                   # Mercy's own identity
    t, _ = s.observe("name", "Roy", 3.0, subject=user("roy"))  # the user's

    assert t == COMMIT_ACTIVE_NEW                  # not a rival claim
    assert s.active_for("name").value == "Mercy"              # subject defaults to self
    assert s.active_for("name", user("roy")).value == "Roy"
    assert s.active_for("name").status == VALIDATED
    assert s.active_for("name", user("roy")).status == VALIDATED
    assert s.constitution.conflicts == []           # no tension was ever recorded


def test_the_relation_is_its_own_slot():
    """Three beliefs on ONE key, one per subject, all live at once."""
    from mercy_v4 import BeliefStore

    s = BeliefStore()
    rel = relation("mercy", "roy")
    s.observe("agreed", "core-first", 3.0)
    s.observe("agreed", "cortex-later", 3.0, subject=user("roy"))
    s.observe("agreed", "parser-is-cortex-work", 3.0, subject=rel)

    assert s.active_for("agreed").value == "core-first"
    assert s.active_for("agreed", user("roy")).value == "cortex-later"
    assert s.active_for("agreed", rel).value == "parser-is-cortex-work"
    assert len([b for b in s.by_id.values() if b.key == "agreed"]) == 3


def test_protection_is_subject_scoped():
    """Mercy's core is its OWN. Protecting `self:name` must not freeze the user's
    name — they can change theirs freely while the being holds its own."""
    from mercy_v4 import CONSTITUTIONAL_HOLD, SUPERSEDE_ACTIVE, BeliefStore

    s = BeliefStore()
    s.seed("name", "Mercy")
    s.observe("name", "Roy", 3.0, subject=user("roy"))

    t_self, _ = s.observe("name", "Aurora", 30.0)                      # attack the core
    t_user, _ = s.observe("name", "Roland", 30.0, subject=user("roy"))  # user renames

    assert t_self == CONSTITUTIONAL_HOLD
    assert s.active_for("name").value == "Mercy"
    assert t_user == SUPERSEDE_ACTIVE
    assert s.active_for("name", user("roy")).value == "Roland"


def test_the_conflict_ledger_is_subject_scoped():
    """A challenge to Mercy's name must not aggregate with one to the user's."""
    from mercy_v4 import BeliefStore

    s = BeliefStore()
    s.seed("name", "Mercy")
    s.seed("name", "Roy", subject=user("roy"))
    for _ in range(3):
        s.observe("name", "Aurora", 30.0)
        s.observe("name", "Aurora", 30.0, subject=user("roy"))

    assert s.constitution.attempts_for("name") == 3
    assert s.constitution.attempts_for("name", user("roy")) == 3
    assert len(s.constitution.conflicts) == 2         # same value, two subjects


def test_all_three_subjects_survive_a_round_trip(tmp_path):
    from mercy_v4 import BeliefStore
    from mercy_v4.persistence import load, save

    s = BeliefStore()
    rel = relation("mercy", "roy")
    s.seed("name", "Mercy")
    s.observe("name", "Roy", 3.0, subject=user("roy"))
    s.observe("agreed", "core-first", 3.0, subject=rel)
    s.observe("name", "Aurora", 30.0)                  # leave a held conflict too

    path = tmp_path / "state.json"
    save(s, path)
    r = load(path)

    assert {b.snapshot() for b in r.by_id.values()} == {b.snapshot() for b in s.by_id.values()}
    assert r.active_for("name").value == "Mercy"
    assert r.active_for("name", user("roy")).value == "Roy"
    assert r.active_for("agreed", rel).value == "core-first"
    assert r.constitution.is_protected_pair("name")
    assert not r.constitution.is_protected_pair("name", user("roy"))
    assert r.constitution.conflicts[0].subject == SELF
