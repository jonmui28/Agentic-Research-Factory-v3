"""Optional MLflow authentication for a single factory Python installation."""

from __future__ import annotations

from mlflow.tracking.request_auth.abstract_request_auth_provider import RequestAuthProvider
from requests.auth import AuthBase, HTTPBasicAuth


class FactoryAuth(RequestAuthProvider, AuthBase):
    """Supply HTTP Basic auth only to the configured HTTPS origin."""

    def get_name(self):
        return "research-factory-windows"

    def get_auth(self):
        return self

    def __call__(self, request):
        from .tracking import installation_uri

        uri = installation_uri()
        if uri and uri.startswith("https://") and request.url.startswith(uri + "/"):
            import win32cred

            entry = win32cred.CredRead("MLflow:" + uri, win32cred.CRED_TYPE_GENERIC)
            password = entry["CredentialBlob"].decode("utf-16-le")
            return HTTPBasicAuth(entry["UserName"], password)(request)
        return request
