import pytest
import jellyfish

from app import create_app
from app.models.database import db as _db, Member


@pytest.fixture(scope="session")
def app():
    app = create_app("testing")
    yield app


@pytest.fixture(scope="function")
def db(app):
    with app.app_context():
        _db.create_all()
        yield _db
        _db.session.rollback()
        _db.drop_all()


@pytest.fixture(scope="function")
def client(app, db):
    with app.test_client() as client:
        with app.app_context():
            yield client


@pytest.fixture
def seed_members(db):
    """Insert a small set of members for testing."""
    members = [
        Member(
            member_id="MBR100001",
            first_name="ISHAAN",
            last_name="GUPTA",
            date_of_birth=_parse_date("1990-03-15"),
            address_line1="1234 Main St",
            city="Dallas",
            state="TX",
            zip_code="75201",
            phone="2145551234",
            ssn_last4="5678",
            _soundex_last_name=jellyfish.soundex("GUPTA"),
            _zip_prefix="752",
            _dob_str="1990-03-15",
        ),
        Member(
            member_id="MBR100002",
            first_name="PRIYA",
            last_name="PATEL",
            date_of_birth=_parse_date("1985-07-22"),
            address_line1="5678 Oak Ave",
            city="Austin",
            state="TX",
            zip_code="78701",
            phone="5125559876",
            ssn_last4="1234",
            _soundex_last_name=jellyfish.soundex("PATEL"),
            _zip_prefix="787",
            _dob_str="1985-07-22",
        ),
        Member(
            member_id="MBR100003",
            first_name="JAMES",
            last_name="SMITH",
            date_of_birth=_parse_date("1978-11-03"),
            address_line1="9012 Elm St",
            city="Houston",
            state="TX",
            zip_code="77001",
            phone="7135554321",
            ssn_last4="9012",
            _soundex_last_name=jellyfish.soundex("SMITH"),
            _zip_prefix="770",
            _dob_str="1978-11-03",
        ),
        Member(
            member_id="MBR100004",
            first_name="MARIA",
            last_name="GARCIA",
            date_of_birth=_parse_date("1992-01-15"),
            address_line1="3456 Pine Rd",
            city="Phoenix",
            state="AZ",
            zip_code="85001",
            phone="6025557890",
            ssn_last4="3456",
            _soundex_last_name=jellyfish.soundex("GARCIA"),
            _zip_prefix="850",
            _dob_str="1992-01-15",
        ),
    ]
    for m in members:
        db.session.add(m)
    db.session.commit()
    return members


def _parse_date(s):
    from datetime import datetime
    return datetime.strptime(s, "%Y-%m-%d").date()
