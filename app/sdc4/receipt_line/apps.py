"""
Django app configuration for receipt_line.
"""
from django.apps import AppConfig


class Receipt_lineConfig(AppConfig):
    """App configuration for receipt_line."""

    default_auto_field = 'django.db.models.BigAutoField'
    name = 'receipt_line'

    def ready(self):
        """
        Import signals when app is ready.

        This ensures that signal handlers are registered when Django starts.
        """
        import receipt_line.signals  # noqa: F401
