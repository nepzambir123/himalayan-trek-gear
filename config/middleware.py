from django.middleware.locale import LocaleMiddleware
from django.utils import translation


class SiteLocaleMiddleware(LocaleMiddleware):
    """Visitors can choose Nepali. The admin portal is written in English only, so it stays English."""
    def process_request(self, request):
        if request.path.startswith('/admin/'):
            translation.activate('en')
            request.LANGUAGE_CODE = 'en'
        else:
            super().process_request(request)
