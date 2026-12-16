"""The UnifiedPush connector: the object the distributor calls at
/org/unifiedpush/Connector under the app's bus name. Both interface
versions are exported (KUnifiedPush 26.08 speaks 1 and 2); calls go to
a handler with three methods:

    new_endpoint(token, endpoint)
    unregistered(token)
    message(token)

They are called on the thread of the GLib main context the object was
exported on and must not block. The handler checks the token: a call
with a token it did not hand out is ignored (spec, "Connection
Token")."""
import logging

from gi.repository import Gio, GLib

log = logging.getLogger(__name__)

PATH = "/org/unifiedpush/Connector"
INTERFACE_1 = "org.unifiedpush.Connector1"
INTERFACE_2 = "org.unifiedpush.Connector2"

# Connector1: KUnifiedPush's introspection data (nuntius
# docs/push-notifications.md); Connector2: the spec's XML.
XML = """<node>
  <interface name="org.unifiedpush.Connector1">
    <method name="Message">
      <arg direction="in" type="s" name="token"/>
      <arg direction="in" type="ay" name="message"/>
      <arg direction="in" type="s" name="messageIdentifier"/>
      <annotation name="org.freedesktop.DBus.Method.NoReply" value="true"/>
    </method>
    <method name="NewEndpoint">
      <arg direction="in" type="s" name="token"/>
      <arg direction="in" type="s" name="endpoint"/>
      <annotation name="org.freedesktop.DBus.Method.NoReply" value="true"/>
    </method>
    <method name="Unregistered">
      <arg direction="in" type="s" name="token"/>
      <annotation name="org.freedesktop.DBus.Method.NoReply" value="true"/>
    </method>
  </interface>
  <interface name="org.unifiedpush.Connector2">
    <method name="Message">
      <arg name="args" type="a{sv}" direction="in"/>
      <arg name="res" type="a{sv}" direction="out"/>
    </method>
    <method name="NewEndpoint">
      <arg name="args" type="a{sv}" direction="in"/>
      <arg name="res" type="a{sv}" direction="out"/>
    </method>
    <method name="Unregistered">
      <arg name="args" type="a{sv}" direction="in"/>
      <arg name="res" type="a{sv}" direction="out"/>
    </method>
  </interface>
</node>"""

# Limits of the spec ("Resources").
MAX_TOKEN_BYTES = 100
MAX_ENDPOINT_BYTES = 1000


def export(connection, handler):
    """Register the connector on `connection` (a Gio.DBusConnection);
    the registration ids, for unexport(). Call it before the app owns
    its name (Gio.Application.do_dbus_register), so that the object
    exists when the distributor starts the app by D-Bus activation."""
    node = Gio.DBusNodeInfo.new_for_xml(XML)
    ids = []
    for info in node.interfaces:
        ids.append(connection.register_object(
            PATH, info, _dispatcher(handler), None, None))
    return ids


def unexport(connection, ids):
    for registration in ids:
        connection.unregister_object(registration)


def _dispatcher(handler):
    def on_call(_connection, _sender, _path, interface, method, params,
                invocation):
        try:
            _dispatch(handler, interface, method, params.unpack())
        except Exception as error:  # a bug must not kill the bus thread
            log.error("connector call %s failed: %s", method,
                      type(error).__name__)
        if interface == INTERFACE_2:
            invocation.return_value(GLib.Variant("(a{sv})", (
                _reply(method, params.unpack()),)))
        else:
            invocation.return_value(None)
    return on_call


def _dispatch(handler, interface, method, args):
    if interface == INTERFACE_2:
        fields = args[0] if args else {}
        token = fields.get("token")
        endpoint = fields.get("endpoint")
    elif method == "NewEndpoint":
        token, endpoint = args
    else:
        token, endpoint = args[0], None
    if not valid_token(token):
        return
    if method == "NewEndpoint":
        if valid_endpoint(endpoint):
            handler.new_endpoint(token, endpoint)
        else:
            log.warning("ignored an invalid push endpoint")
    elif method == "Unregistered":
        handler.unregistered(token)
    elif method == "Message":
        handler.message(token)


def _reply(method, args):
    """Connector2 answers an empty a{sv}; Message echoes "id"."""
    fields = args[0] if args else {}
    if method == "Message" and isinstance(fields.get("id"), str):
        return {"id": GLib.Variant("s", fields["id"])}
    return {}


def valid_token(token):
    return (isinstance(token, str) and token != ""
            and len(token.encode("utf-8")) <= MAX_TOKEN_BYTES)


def valid_endpoint(endpoint):
    """An http(s) URL of at most 1000 bytes; anything else is ignored
    (spec: "a call with 'not_an_url' for the 'endpoint' must be
    ignored")."""
    if not isinstance(endpoint, str) or not endpoint:
        return False
    if len(endpoint.encode("utf-8")) > MAX_ENDPOINT_BYTES:
        return False
    try:
        uri = GLib.Uri.parse(endpoint, GLib.UriFlags.NONE)
    except GLib.Error:
        return False
    return uri.get_scheme() in ("http", "https") and bool(uri.get_host())
