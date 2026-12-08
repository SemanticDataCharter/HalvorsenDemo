"""
Django app configuration for credit_note_line.
"""
from django.apps import AppConfig


class Credit_note_lineConfig(AppConfig):
    """App configuration for credit_note_line."""

    default_auto_field = 'django.db.models.BigAutoField'
    name = 'credit_note_line'

    def ready(self):
        """
        Import signals when app is ready.

        This ensures that signal handlers are registered when Django starts.
        """
        import credit_note_line.signals  # noqa: F401
