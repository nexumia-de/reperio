"""Who may send commands by SMS (device/sms/access.py) and what is kept
of the setting (setup/sms_config.py)."""
import json

import pytest

from reperio.device.sms import access
from reperio.device.sms.access import (TEMPORARY_SECONDS, Access, Grant,
                                       hash_password, normalize,
                                       normalize_allowed, password_matches,
                                       password_problem, same_number,
                                       trunk_zero)
from reperio.setup import sms_config

ALLOWED = "+491711234567"
OTHER = "+491609876543"
SECRET = "Blue-Kite7"


@pytest.mark.parametrize("text, number", [
    ("+491711234567", "+491711234567"),
    ("0049 171 1234567", "+491711234567"),
    ("+49 (0)171 / 123-45.67", "+491711234567"),
    ("\u202a+49\u00a0171\u20111234567\u202c", "+491711234567"),
    ("(0171) 1234567", "01711234567"),
    ("(555) 123-4567", "5551234567"),
    ("Vodafone", None), ("22044", None), ("", None), (None, None),
    ("+4917112345678901", None), ("+49171123456x", None),
    ("+49+1711234567", None), ("+٤٩١٧١١٢٣٤٥٦٧", None)])
def test_normalize(text, number):
    assert normalize(text) == number


def test_an_allowed_number_needs_its_country_code():
    assert normalize_allowed("0171 1234567") is None
    assert normalize_allowed("0049 171 1234567") == ALLOWED


@pytest.mark.parametrize("text", [
    "+0171 1234567", "000171 1234567", "+(0)171 1234567",
    "00(0)171 1234567"])
def test_no_country_code_begins_with_0(text):
    assert normalize_allowed(text) is None


@pytest.mark.parametrize("number, code, without", [
    ("+4901711234567", "49", ALLOWED),
    ("+49001711234567", "49", ALLOWED),
    ("+709161234567", "7", "+79161234567"),        # one digit
    ("+3580401234567", "358", "+358401234567"),    # three digits
    ("+24106031234567", "241", "+2416031234567")])
def test_a_trunk_zero_after_the_country_code(number, code, without):
    assert trunk_zero(number) == (code, "0", without)
    # What the number typed with its zero did not do.
    assert not same_number(number, without)


@pytest.mark.parametrize("number, zero", [
    ("+3606201234567", "06"), ("+36006201234567", "06"),
    ("+360201234567", "0")])
def test_hungary_dials_06(number, zero):
    assert trunk_zero(number) == ("36", zero, "+36201234567")


@pytest.mark.parametrize("number", [
    ALLOWED, "+36661234567", "+491051234567", "+3040123456", "+2201234567", "+12025550123",
    # Countries whose numbers begin with 0.
    "+390612345678", "+3780549123456", "+2250123456789", "+22601234567",
    "+2290161234567", "+242061234567", "+992001234567",
    # Too short without it.
    "+4900000000", "+4901234"])
def test_no_trunk_zero(number):
    assert trunk_zero(number) is None


@pytest.mark.parametrize("sender, same", [
    (ALLOWED, True), (OTHER, False),
    ("01711234567", True), ("1711234567", True),   # domestic
    ("491711234567", True),
    ("+431711234567", False),   # another country
    ("1234567", False), ("0001234567", False)])    # too short to tell
def test_same_number(sender, same):
    assert same_number(ALLOWED, sender) is same


def test_allowed_number_needs_no_password():
    who = Access([ALLOWED])
    assert who.check(ALLOWED) == Grant(ALLOWED)
    # The answer goes to the entry, however the network wrote the sender.
    assert who.check("01711234567") == Grant(ALLOWED)
    assert who.check(OTHER) is None
    assert who.check(OTHER, SECRET) is None
    assert who.check("Service", SECRET) is None


def test_password_gives_ten_minutes():
    now = [1000.0]
    who = Access([], hash_password(SECRET), clock=lambda: now[0])
    assert who.check(OTHER) is None
    assert who.check(OTHER, "Blue-Kite8") is None
    assert who.check(OTHER, SECRET) == Grant(OTHER, new=True)
    now[0] += TEMPORARY_SECONDS - 1
    assert who.check(OTHER) == Grant(OTHER)
    assert who.check(OTHER, SECRET) == Grant(OTHER)  # not granted anew
    assert who.check(ALLOWED) is None                # only that number
    now[0] += 1
    assert who.check(OTHER) is None
    assert who.check(OTHER, SECRET) == Grant(OTHER, new=True)


def test_another_password_ends_the_temporary_access():
    stored = hash_password(SECRET)
    who = Access([], stored)
    who.check(OTHER, SECRET)
    who.update([ALLOWED], stored)
    assert who.check(OTHER) and who.check(ALLOWED)
    who.update([], "")
    assert who.check(OTHER) is None and who.check(ALLOWED) is None
    assert who.check(OTHER, "") is None


def test_password_hash():
    stored = hash_password(SECRET)
    assert SECRET not in stored and stored != hash_password(SECRET)
    assert password_matches(SECRET, stored)
    assert not password_matches(SECRET.lower(), stored)
    for damaged in ("", "scrypt", "scrypt$$", "scrypt$!$x", "x$" + stored,
                    stored[:-4], stored.replace("scrypt", "plain")):
        assert not password_matches(SECRET, damaged)
    assert not password_matches("\udc80", stored)


@pytest.mark.parametrize("password", [
    "", "short", "two words", 'quo"te1', "Schlüssel", "locate",
    "Bluetooth", "tab\tbed"])
def test_passwords_that_cannot_be_sent_are_refused(password):
    assert password_problem(password)


def test_good_password():
    for password in (SECRET, "spring24", "PadLock99"):
        assert password_problem(password) == ""
    assert access.MIN_PASSWORD == 6


def test_config_round_trip_and_damage(tmp_path):
    path = tmp_path / "sms.json"
    store = sms_config.store(path)
    assert sms_config.load(store) == sms_config.SmsConfig()
    config = sms_config.SmsConfig(True, [ALLOWED], hash_password(SECRET))
    store.save(config)
    assert sms_config.load(store) == config and config.usable
    assert path.stat().st_mode & 0o777 == 0o600
    path.write_text(json.dumps({"account": {
        "enabled": "yes", "numbers": "+491711234567", "password": 5}}))
    assert sms_config.load(store) == sms_config.SmsConfig()
    path.write_text(json.dumps({"account": {
        "enabled": True, "numbers": [None, "", 3]}}))
    assert not sms_config.load(store).usable
