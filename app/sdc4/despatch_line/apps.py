"""
Django app configuration for despatch_line.
"""
from django.apps import AppConfig


class Despatch_lineConfig(AppConfig):
    """App configuration for despatch_line."""

    default_auto_field = 'django.db.models.BigAutoField'
    name = 'despatch_line'

    def ready(self):
        """
        Import signals when app is ready.

        This ensures that signal handlers are registered when Django starts.
        """
        import despatch_line.signals  # noqa: F401
