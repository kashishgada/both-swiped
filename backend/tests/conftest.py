import os

# The app requires a TMDB token to start (SPEC section 9), so loading config with
# no token raises. Tests never reach the real TMDB API -- every response is mocked
# -- so a dummy token here lets config load without a real key, honouring the rule
# that no test may require an API key to pass.
#
# setdefault, not assignment: if a developer already has a real token in their
# environment we leave it alone. This runs at import time, before any test module
# (and therefore before app.config) is imported, so the token is set in time.
os.environ.setdefault("TMDB_API_TOKEN", "test-token-not-real")
