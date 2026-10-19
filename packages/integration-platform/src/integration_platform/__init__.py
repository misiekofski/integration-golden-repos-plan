"""Cross-cutting concerns shared by every golden integration repo.

Import from the sub-modules rather than relying on re-exports growing here:

* :mod:`integration_platform.errors` -- the one error taxonomy (doc 01 section 4)
* :mod:`integration_platform.observability` -- correlation IDs, logs, traces (section 5)
* :mod:`integration_platform.security` -- JWT validation and scope checks (section 6)
* :mod:`integration_platform.config` -- settings base that fails loudly
* :mod:`integration_platform.pagination` -- the canonical cursor implementation
"""

from integration_platform.errors import ErrorCode, PlatformError, ProblemDetails

__all__ = ["ErrorCode", "PlatformError", "ProblemDetails"]
__version__ = "0.1.0"
