"""The two dialogs of Delete Account in the preferences: the question
before it, since it cannot be undone, and why it did not work."""
from gi.repository import Adw

from reperio.setup.config import server_label
from reperio.setup.connect import describe_deletion


def confirm(parent, config, delete, after):
    """Asks; calls delete() only on Delete. `after` says how the phone can
    be found then."""
    alert = Adw.AlertDialog(
        heading="Delete Account?",
        body=(f"The account “{config.username}” and its data on "
              f"{server_label(config.server)} are deleted for good. "
              f"{after}"))
    alert.add_response("cancel", "Cancel")
    alert.add_response("delete", "Delete")
    alert.set_response_appearance("delete",
                                  Adw.ResponseAppearance.DESTRUCTIVE)
    alert.set_default_response("cancel")
    alert.set_close_response("cancel")
    alert.connect("response", lambda _alert, response:
                  delete() if response == "delete" else None)
    alert.present(parent)
    return alert


def failed(parent, error):
    alert = Adw.AlertDialog(heading="Account Not Deleted",
                            body=describe_deletion(error))
    alert.add_response("close", "Close")
    alert.present(parent)
    return alert
