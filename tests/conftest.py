"""Repo-wide test bootstrap.

The webservice boot guard fails closed when DEPLOYMENT_ENV is unset (it
defaults to production). Tests run as a local deployment.
"""

import os

os.environ.setdefault("DEPLOYMENT_ENV", "local")
