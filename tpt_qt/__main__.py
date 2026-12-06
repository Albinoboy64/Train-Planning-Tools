"""python -m tpt_qt, and the preview exe's entry point (packaging/TrainPlanningTools-qt.spec)."""
import sys

from tpt_qt.app import main

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
