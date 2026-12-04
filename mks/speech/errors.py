class SpeechError(ValueError):
    """The voice note could not be heard or the reply not spoken (provider missing or refused, unreadable audio,
    too long). A ValueError: the relay agent answers it as HTTP 400 with its message."""
