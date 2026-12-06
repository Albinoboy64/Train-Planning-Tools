"""python -m tpt_qt, and the preview exe's entry point (packaging/TrainPlanningTools-qt.spec)."""
import multiprocessing
import sys

if __name__ == "__main__":
    # The track map reads PDFs in a helper process (rstools.isolate, multiprocessing's spawn), which the packaged
    # exe starts by running itself again: freeze_support() runs only the helper in that copy. Without it each helper
    # opened another whole window (seen adding track map PDFs in 0.6).
    multiprocessing.freeze_support()
    from tpt_qt.app import main
    sys.exit(main(sys.argv[1:]))
