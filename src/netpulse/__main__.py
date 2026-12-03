"""Allow `python -m netpulse`."""

import sys

from .cli import main

sys.exit(main())
