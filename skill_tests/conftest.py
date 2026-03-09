"""Shared fixtures for skill script tests."""

import os
import sys

# Make skill/scripts importable
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "skill", "scripts"))
