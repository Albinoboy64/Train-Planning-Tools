"""Waiting for a window in the tests: on the window's events and the monotonic clock, not on fixed sleeps."""
import time


def wait_until(root, done, timeout: float = 10.0) -> bool:
    """Run the window's events until done() is true (work done off the window's thread, or a timer), at most
    `timeout` seconds of the monotonic clock (a change of the PC's clock cannot cut it short or make it hang).
    Returns whether done() became true."""
    end = time.monotonic() + timeout
    while True:
        root.update()
        if done():
            return True
        if time.monotonic() >= end:
            return False
        time.sleep(0.01)
