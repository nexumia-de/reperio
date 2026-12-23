"""The UnifiedPush distributors on the session bus: which there are,
their readable names, Register and Unregister (spec DBUS_0.3.0,
Distributor2; Distributor1 when a distributor has no version 2).

Calls block: run them in a worker thread (Gio's sync calls are safe
there). Every bus error becomes DistributorError."""
import logging

from gi.repository import Gio, GLib

log = logging.getLogger(__name__)

PREFIX = "org.unifiedpush.Distributor."
PATH = "/org/unifiedpush/Distributor"
INTERFACE_1 = "org.unifiedpush.Distributor1"
INTERFACE_2 = "org.unifiedpush.Distributor2"
# The spec's way to say which distributor to use when there are several.
ENV = "UNIFIEDPUSH_DISTRIBUTOR"
TIMEOUT_MS = 10000
# Unregister of version 1 is declared without a reply; only an error can
# come back, and that at once.
NO_REPLY_MS = 2000
SUCCEEDED = "REGISTRATION_SUCCEEDED"

# Bus name suffix -> the name users know.
_NAMES = {"kde": "KUnifiedPush"}

# Errors that mean "this interface version is not there".
_NO_VERSION_2 = ("org.freedesktop.DBus.Error.UnknownMethod",
                 "org.freedesktop.DBus.Error.UnknownInterface",
                 "org.freedesktop.DBus.Error.UnknownObject")


class DistributorError(Exception):
    """The distributor is not there, refused or did not answer."""


def readable_name(bus_name):
    """"KUnifiedPush" for org.unifiedpush.Distributor.kde; else the
    part after the prefix, e.g. "Gotify" for ….gotify."""
    suffix = bus_name[len(PREFIX):] if bus_name.startswith(PREFIX) \
        else bus_name
    return _NAMES.get(suffix) or (suffix[:1].upper() + suffix[1:]) \
        or bus_name


def is_distributor(name):
    return isinstance(name, str) and name.startswith(PREFIX) \
        and len(name) > len(PREFIX)


def find(connection):
    """Bus names of the distributors that run or can be started, sorted.
    Inside the Flatpak only names of --talk-name=org.unifiedpush.
    Distributor.* are visible."""
    names = set()
    for method in ("ListNames", "ListActivatableNames"):
        try:
            reply = connection.call_sync(
                "org.freedesktop.DBus", "/org/freedesktop/DBus",
                "org.freedesktop.DBus", method, None,
                GLib.VariantType.new("(as)"), Gio.DBusCallFlags.NONE,
                TIMEOUT_MS, None)
        except GLib.Error as error:
            log.debug("%s failed: %s", method, error.message)
            continue
        names.update(n for n in reply.unpack()[0] if is_distributor(n))
    return sorted(names)


def choose(names, environ):
    """The distributor "Automatic" uses: the one in $UNIFIEDPUSH_DISTRIBUTOR
    if it is among `names`, else the first by name (as Nuntius), else
    None."""
    wanted = environ.get(ENV, "")
    if wanted in names:
        return wanted
    return names[0] if names else None


def register(connection, name, service, token, description):
    """Register `service` (the app's bus name) under `token`. Returns
    "" on success, else the reason the distributor gave (e.g. "NETWORK").
    The endpoint comes separately, as a NewEndpoint call to the
    connector. DistributorError when the call itself fails."""
    args = {"service": GLib.Variant("s", service),
            "token": GLib.Variant("s", token),
            "description": GLib.Variant("s", description)}
    try:
        reply = _call(connection, name, INTERFACE_2, "Register",
                      GLib.Variant("(a{sv})", (args,)))
        fields = reply[0]
        if fields.get("success") == SUCCEEDED:
            return ""
        return str(fields.get("reason") or "REGISTRATION_FAILED")
    except _NoVersion2:
        status, reason = _call(connection, name, INTERFACE_1, "Register",
                               GLib.Variant("(sss)", (service, token,
                                                      description)))
        return "" if status == SUCCEEDED else (reason or status
                                               or "REGISTRATION_FAILED")


def unregister(connection, name, token):
    """Forget the registration; the distributor confirms with an
    Unregistered call to the connector. A distributor whose name is on
    the bus before its object is there answers both versions with an
    error: DistributorError."""
    try:
        _call(connection, name, INTERFACE_2, "Unregister",
              GLib.Variant("(a{sv})", ({"token": GLib.Variant("s", token)},)))
    except _NoVersion2:
        _call(connection, name, INTERFACE_1, "Unregister",
              GLib.Variant("(s)", (token,)), no_reply=True)


class _NoVersion2(DistributorError):
    pass


def _call(connection, name, interface, method, args, no_reply=False):
    """`no_reply`: the method may stay silent, which is no error."""
    try:
        reply = connection.call_sync(name, PATH, interface, method, args,
                                     None, Gio.DBusCallFlags.NONE,
                                     NO_REPLY_MS if no_reply
                                     else TIMEOUT_MS, None)
    except GLib.Error as error:
        if no_reply and error.matches(Gio.io_error_quark(),
                                      Gio.IOErrorEnum.TIMED_OUT):
            return ()
        remote = Gio.DBusError.get_remote_error(error) or ""
        if interface == INTERFACE_2 and remote in _NO_VERSION_2:
            raise _NoVersion2(error.message) from None
        raise DistributorError(error.message) from None
    return reply.unpack() if reply is not None else ()
