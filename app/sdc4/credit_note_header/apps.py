"""
Django app configuration for credit_note_header.
"""
from django.apps import AppConfig


class Credit_note_headerConfig(AppConfig):
    """App configuration for credit_note_header."""

    default_auto_field = 'django.db.models.BigAutoField'
    name = 'credit_note_header'

    def ready(self):
        """
        Import signals when app is ready.

        This ensures that signal handlers are registered when Django starts.
        """
        import credit_note_header.signals  # noqa: F401
