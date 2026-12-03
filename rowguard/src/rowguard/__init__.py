"""rowguard: declarative validation for CSV extracts before they reach reporting."""

from .core import Report, load_rules, validate, validate_files
from .rules import RULES, RuleConfigError, Violation

__all__ = ["Report", "load_rules", "validate", "validate_files", "RULES", "RuleConfigError", "Violation"]
__version__ = "0.1.0"
