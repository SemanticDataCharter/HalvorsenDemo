"""
Django app configuration for torvale_order_header.
"""
from django.apps import AppConfig


class Torvale_order_headerConfig(AppConfig):
    """App configuration for torvale_order_header."""

    default_auto_field = 'django.db.models.BigAutoField'
    name = 'torvale_order_header'

    def ready(self):
        """
        Import signals when app is ready.

        This ensures that signal handlers are registered when Django starts.
        """
        import torvale_order_header.signals  # noqa: F401
