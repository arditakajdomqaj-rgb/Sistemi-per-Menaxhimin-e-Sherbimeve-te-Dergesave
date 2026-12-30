"""Trajtimi i gabimeve te API-se ne format JSON."""

from rest_framework import status
from rest_framework.exceptions import (
    APIException,
    PermissionDenied,
    NotAuthenticated,
    AuthenticationFailed,
)
from rest_framework.views import exception_handler


class ApiError(APIException):
    """Gabim i logjikes se biznesit me kod te qarte."""

    status_code = status.HTTP_400_BAD_REQUEST

    def __init__(self, error, message, status_code=None):
        self.error = error
        self.message = message

        if status_code is not None:
            self.status_code = status_code

        super().__init__(detail=message)


# Kodet e gabimeve sipas statusit HTTP
DEFAULT_ERRORS = {
    400: ("VALIDATION_ERROR", "Te dhenat e derguara nuk jane te vlefshme."),
    401: ("NOT_AUTHENTICATED", "Duhet te kyceni per te perdorur kete endpoint."),
    403: ("PERMISSION_DENIED", "Nuk keni te drejte per kete veprim."),
    404: ("NOT_FOUND", "Resursi nuk ekziston."),
    405: ("METHOD_NOT_ALLOWED", "Kjo metode HTTP nuk lejohet ketu."),
    429: ("TOO_MANY_ATTEMPTS", "Shume prova. Provoni perseri pas nje minute."),
}


def custom_exception_handler(exc, context):
    response = exception_handler(exc, context)

    if response is None:
        return None

    if isinstance(exc, ApiError):
        body = {
            "success": False,
            "error": exc.error,
            "message": exc.message,
        }

    # Trajton sesionin e pavlefshem ose te skaduar
    elif isinstance(exc, (NotAuthenticated, AuthenticationFailed)):
        body = {
            "success": False,
            "error": "NOT_AUTHENTICATED",
            "message": "Sesioni ka skaduar. Kycuni perseri.",
        }

    else:
        error, message = DEFAULT_ERRORS.get(
            response.status_code,
            ("ERROR", "Ndodhi nje gabim.")
        )

        # Trajton mungesen e lejeve
        if isinstance(exc, PermissionDenied):
            if str(exc.detail) != str(PermissionDenied.default_detail):
                message = str(exc.detail)

        body = {
            "success": False,
            "error": error,
            "message": message,
        }

        # Shfaq gabimet e validimit sipas fushave
        if response.status_code == 400:
            body["details"] = response.data

    response.data = body
    return response