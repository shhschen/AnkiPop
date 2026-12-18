"""Double-click this file to start AnkiPop without a console window.

.pyw is handled by pythonw.exe, which is the only difference from run.py --
the program itself is the same.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ankipop.ui import main

if __name__ == "__main__":
    main()
