"""Entry point of the packaged app (PyInstaller cannot start a package's __main__ directly)."""
import sys

from openmidiencoders.__main__ import main

sys.exit(main())
