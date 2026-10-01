from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend

UserModel = get_user_model()


class UsernameOrEmailBackend(ModelBackend):
    """Authenticate with a username or an email address (both case-insensitive).

    Used by the API login (`identifier=`) and by the Django admin login form (`username=`).
    An identifier containing "@" is treated as an email; usernames cannot contain "@".
    """

    def authenticate(self, request, username=None, password=None, identifier=None, **kwargs):
        identifier = identifier if identifier is not None else username
        if identifier is None:
            identifier = kwargs.get(UserModel.USERNAME_FIELD)
        if identifier is None or password is None:
            return None

        identifier = identifier.strip()
        lookup = {"email__iexact": identifier} if "@" in identifier else {"username__iexact": identifier}

        try:
            user = UserModel._default_manager.get(**lookup)
        except (UserModel.DoesNotExist, UserModel.MultipleObjectsReturned):
            # Run the hasher anyway so response time doesn't reveal whether the account exists.
            UserModel().set_password(password)
            return None

        if user.check_password(password) and self.user_can_authenticate(user):
            return user
        return None
