from .base import (  # noqa: F401
    IdentityNotConfigured,
    IdentityProvider,
    VerificationResult,
    VerificationStart,
    get_provider,
    register,
)
from .external import ExternalIdentityProvider
from .simulated import SimulatedIdentityProvider

register(SimulatedIdentityProvider())
register(ExternalIdentityProvider())
