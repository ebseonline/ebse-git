from drf_spectacular.utils import extend_schema
from rest_framework import generics, status
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.tokens import RefreshToken

from . import services, token_transport
from .serializers import (
    AuthResponseSerializer,
    DetailSerializer,
    EmailVerifySerializer,
    LoginSerializer,
    PasswordChangeSerializer,
    PasswordResetConfirmSerializer,
    PasswordResetRequestSerializer,
    RefreshSerializer,
    RegisterSerializer,
    TokenPairSerializer,
    UserSerializer,
    validate_new_password,
)


def token_response(refresh, *, user=None, status_code=status.HTTP_200_OK):
    data = {"access": str(refresh.access_token)}
    if user is not None:
        data["user"] = UserSerializer(user).data
    return token_transport.attach_refresh(Response(data, status=status_code), refresh)


def require_refresh(request):
    refresh = token_transport.read_refresh(request)
    if refresh is None:
        raise ValidationError({"refresh": ["This field is required."]})
    return refresh


class PublicAuthView(APIView):
    """Auth endpoints usable without (and unaffected by) an access token."""

    authentication_classes = ()
    permission_classes = (AllowAny,)
    throttle_classes = (ScopedRateThrottle,)

    def get_authenticate_header(self, request):
        return 'Bearer realm="api"'


class RegisterView(PublicAuthView):
    throttle_scope = "register"

    @extend_schema(request=RegisterSerializer, responses={201: AuthResponseSerializer})
    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = services.register_user(**serializer.validated_data)
        return token_response(services.issue_tokens(user), user=user, status_code=status.HTTP_201_CREATED)


class LoginView(PublicAuthView):
    throttle_scope = "login"

    @extend_schema(request=LoginSerializer, responses={200: AuthResponseSerializer})
    def post(self, request):
        serializer = LoginSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data["user"]
        return token_response(services.issue_tokens(user), user=user)


class TokenRefreshView(PublicAuthView):
    throttle_scope = "token_refresh"

    @extend_schema(request=RefreshSerializer, responses={200: TokenPairSerializer})
    def post(self, request):
        serializer = TokenRefreshSerializer(data={"refresh": require_refresh(request)})
        try:
            serializer.is_valid(raise_exception=True)
        except TokenError as exc:
            raise InvalidToken(exc.args[0])
        data = serializer.validated_data
        response = Response({"access": data["access"]})
        return token_transport.attach_refresh(response, data["refresh"])


class LogoutView(PublicAuthView):
    """Blacklists the refresh token. Idempotent: an already invalid token still logs out."""

    throttle_classes = ()

    @extend_schema(request=RefreshSerializer, responses={205: None})
    def post(self, request):
        try:
            RefreshToken(require_refresh(request)).blacklist()
        except TokenError:
            pass
        return token_transport.clear_refresh(Response(status=status.HTTP_205_RESET_CONTENT))


class EmailVerifyView(PublicAuthView):
    throttle_scope = "email_verify"

    @extend_schema(request=EmailVerifySerializer, responses={200: DetailSerializer})
    def post(self, request):
        serializer = EmailVerifySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        services.verify_email(serializer.validated_data["token"])
        return Response({"detail": "Your email address is verified."})


class EmailResendView(APIView):
    permission_classes = (IsAuthenticated,)
    throttle_classes = (ScopedRateThrottle,)
    throttle_scope = "email_resend"

    @extend_schema(request=None, responses={204: None})
    def post(self, request):
        services.send_verification_email(request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)


class PasswordResetRequestView(PublicAuthView):
    throttle_scope = "password_reset"

    @extend_schema(request=PasswordResetRequestSerializer, responses={204: None})
    def post(self, request):
        serializer = PasswordResetRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        services.request_password_reset(serializer.validated_data["email"])
        return Response(status=status.HTTP_204_NO_CONTENT)


class PasswordResetConfirmView(PublicAuthView):
    throttle_scope = "password_reset"

    @extend_schema(request=PasswordResetConfirmSerializer, responses={204: None})
    def post(self, request):
        serializer = PasswordResetConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        user = services.get_user_for_password_reset(data["uid"], data["token"])
        try:
            validate_new_password(data["new_password"], user)
        except ValidationError as exc:
            raise ValidationError({"new_password": exc.detail})
        services.set_new_password(user, data["new_password"])
        return Response(status=status.HTTP_204_NO_CONTENT)


class PasswordChangeView(APIView):
    permission_classes = (IsAuthenticated,)
    throttle_classes = (ScopedRateThrottle,)
    throttle_scope = "password_change"

    @extend_schema(request=PasswordChangeSerializer, responses={200: TokenPairSerializer})
    def post(self, request):
        serializer = PasswordChangeSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        refresh = services.change_password(request.user, serializer.validated_data["new_password"])
        return token_response(refresh)


class MeView(generics.RetrieveUpdateAPIView):
    serializer_class = UserSerializer
    permission_classes = (IsAuthenticated,)
    http_method_names = ["get", "patch", "head", "options"]

    def get_object(self):
        return self.request.user
