"""Two families must never see each other's data."""
import pytest
import db


@pytest.fixture()
def two_families(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "t.db"))
    db.reset_db()
    db.save_registration({"name": "A", "phone": "0300111", "password": "pw1"}, {"name": "ParentA", "checkin_times": ["9:00 AM"]})
    db.save_registration({"name": "B", "phone": "0300222", "password": "pw2"}, {"name": "ParentB", "checkin_times": ["9:00 AM"]})
    a, b = db.check_login("0300111", "pw1"), db.check_login("0300222", "pw2")
    return a, b


def test_data_is_separate(two_families):
    a, b = two_families
    db.add_medicine("MedA", "9:00 AM", "Daily", parent_id=a)
    db.add_medicine("MedB", "9:00 AM", "Daily", parent_id=b)
    assert [m["name"] for m in db.get_medicines(a)] == ["MedA"]
    assert [m["name"] for m in db.get_medicines(b)] == ["MedB"]
    assert db.get_parent(a)["name"] == "ParentA" and db.get_parent(b)["name"] == "ParentB"


def test_no_guessing_with_two_families(two_families):
    with pytest.raises(db.AmbiguousParentError):
        db.get_medicines()
    with pytest.raises(db.AmbiguousParentError):
        db.get_parent()


def test_cannot_delete_other_familys_medicine(two_families):
    a, b = two_families
    mid = db.add_medicine("MedB", "9:00 AM", "Daily", parent_id=b)
    db.delete_medicine(mid, parent_id=a)
    assert len(db.get_medicines(b)) == 1


def test_link_code_links_only_its_own_family(two_families):
    a, b = two_families
    res = db.link_parent(db.get_link_code(b), client_id="x")
    assert res["parent_id"] == b
