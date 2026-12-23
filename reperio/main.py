"""Entry point: `reperio` opens the window, `reperio --service` runs
without one until it is stopped."""
import logging
import sys


def main(argv=None):
    # To the journal: what the app did, never whose data it was.
    logging.basicConfig(format="%(name)s: %(message)s")
    logging.getLogger("reperio").setLevel(logging.INFO)
    from reperio.application import Application
    return Application().run(sys.argv if argv is None else argv)
