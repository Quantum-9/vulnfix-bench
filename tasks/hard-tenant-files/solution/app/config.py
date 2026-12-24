"""Service settings."""
import os

# Each tenant's files live in DATA_ROOT/<tenant>/.
DATA_ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data")
MAX_EXPORT_FILES = 50
