from django.conf import settings
from django.core.files.storage import FileSystemStorage
from django.utils.deconstruct import deconstructible


@deconstructible
class PrivateAssistantStorage(FileSystemStorage):
    def __init__(self):
        super().__init__(
            location=settings.PRIVATE_ASSISTANT_MEDIA_ROOT,
            file_permissions_mode=0o600,
            directory_permissions_mode=0o700,
        )


private_assistant_storage = PrivateAssistantStorage()
