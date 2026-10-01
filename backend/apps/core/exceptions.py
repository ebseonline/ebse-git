import logging

from django.conf import settings
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import status
from rest_framework.exceptions import ErrorDetail, ValidationError
from rest_framework.response import Response
from rest_framework.views import exception_handler

logger = logging.getLogger(__name__)


class DomainError(Exception):
    """A business rule was violated. Raised by service functions, rendered by the API handler.

    `errors` optionally maps field names to messages, using the same shape as validation errors.
    """

    status_code = status.HTTP_400_BAD_REQUEST
    code = "domain_error"

    def __init__(self, message, *, code=None, status_code=None, errors=None):
        super().__init__(message)
        self.message = message
        if code is not None:
            self.code = code
        if status_code is not None:
            self.status_code = status_code
        self.errors = errors


class InvalidStatusTransition(DomainError):
    status_code = status.HTTP_409_CONFLICT
    code = "invalid_status_transition"


def _error_code(exc, data):
    if isinstance(data, dict) and data.get("code"):
        return str(data["code"])
    detail = getattr(exc, "detail", None)
    if isinstance(detail, ErrorDetail) and detail.code:
        return detail.code
    return getattr(exc, "default_code", "error")


def api_exception_handler(exc, context):
    """Every API error has a machine-readable `code` and a human `detail`.

    Validation errors additionally carry `errors`: {field: [messages]}.
    """
    if isinstance(exc, DomainError):
        data = {"code": exc.code, "detail": exc.message}
        if exc.errors:
            data["errors"] = exc.errors
        return Response(data, status=exc.status_code)

    if isinstance(exc, DjangoValidationError):
        exc = ValidationError(detail=exc.message_dict if hasattr(exc, "error_dict") else exc.messages)

    response = exception_handler(exc, context)

    if response is None:
        if settings.DEBUG:
            return None  # let Django render the debug page
        logger.exception("Unhandled API error", exc_info=exc)
        return Response(
            {"code": "server_error", "detail": "Something went wrong. Please try again."},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

    if isinstance(exc, ValidationError):
        errors = response.data if isinstance(response.data, dict) else {"non_field_errors": response.data}
        response.data = {
            "code": "validation_error",
            "detail": "Please correct the errors below.",
            "errors": errors,
        }
        return response

    data = response.data
    detail = data.get("detail", "") if isinstance(data, dict) else data
    response.data = {"code": _error_code(exc, data), "detail": str(detail)}
    return response
