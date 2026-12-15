"""Entry point: `reperio` opens the window, `reperio --service` runs
without one until it is stopped."""
import sys


def main(argv=None):
    from reperio.application import Application
    return Application().run(sys.argv if argv is None else argv)
