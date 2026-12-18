# =============================================================================
# main.py: START HERE
# =============================================================================
# HOW TO RUN: open this file in Positron and press Run (top right).
# The window opens; close it to finish.
# =============================================================================

import os
import sys

# Lets Python find the app's folder however this file is started
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from whale_morphology.main_window import run

if __name__ == "__main__":
    run()
