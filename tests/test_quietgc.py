"""rstools.quietgc: the collector held off while big data is read, and on again after the last read."""
import gc
import threading

from rstools import quietgc


def test_the_collector_is_off_during_reads_and_on_after_the_last():
    assert gc.isenabled()
    try:
        with quietgc.held():
            assert not gc.isenabled()
            with quietgc.held():                       # (another read at the same time)
                assert not gc.isenabled()
            assert not gc.isenabled()                  # still one read under way
        assert gc.isenabled()
        gc.disable()                                   # off before: left off
        with quietgc.held():
            pass
        assert not gc.isenabled()
    finally:
        gc.enable()
        gc.unfreeze()


def test_reads_in_several_threads_leave_the_collector_on():
    go = threading.Barrier(4)

    def read():
        go.wait()
        for _ in range(200):
            with quietgc.held():
                [object() for _ in range(10)]
    threads = [threading.Thread(target=read) for _ in range(4)]
    try:
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        assert gc.isenabled() and quietgc._HELD[0] == 0
    finally:
        gc.unfreeze()
