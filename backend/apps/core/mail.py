from django.core.mail.backends import console


class ReadableConsoleEmailBackend(console.EmailBackend):
    """Development/staging email backend: prints emails to the log, body as written.

    Django's console backend prints the MIME-encoded message, where long lines such as
    verification links are quoted-printable encoded ("=3D", soft line breaks) and can't be
    copied from the log. This prints the plain-text body unencoded instead. Not for production.
    """

    def write_message(self, message):
        text = (
            f"Subject: {message.subject}\n"
            f"From: {message.from_email}\n"
            f"To: {', '.join(message.to)}\n\n"
            f"{message.body}\n"
            + "-" * 79
            + "\n"
        )
        # A console that can't show a character (e.g. "₹" on a Windows cp1252 terminal) must not
        # make sending fail: such characters are replaced in the printed copy only.
        encoding = getattr(self.stream, "encoding", None)
        if encoding:
            text = text.encode(encoding, errors="replace").decode(encoding)
        self.stream.write(text)
