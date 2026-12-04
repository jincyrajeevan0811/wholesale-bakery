"""
Storage backend that saves uploaded files in the database.

Enable it with MEDIA_STORAGE=database (the default when running on Vercel).
Files are never served publicly: proof photos go through the login-protected
production:proof view, and admins can open any stored file via core:stored_file.
"""
import mimetypes

from django.core.files.base import ContentFile
from django.core.files.storage import Storage
from django.urls import reverse
from django.utils.deconstruct import deconstructible


@deconstructible
class DatabaseStorage(Storage):
    def _model(self):
        from core.models import StoredFile

        return StoredFile

    def _open(self, name, mode="rb"):
        try:
            obj = self._model().objects.get(name=name)
        except self._model().DoesNotExist as exc:
            raise FileNotFoundError(name) from exc
        return ContentFile(bytes(obj.content), name=name)

    def _save(self, name, content):
        if hasattr(content, "seek"):
            try:
                content.seek(0)
            except (OSError, ValueError):
                pass
        data = content.read()
        if isinstance(data, str):
            data = data.encode("utf-8")
        content_type = mimetypes.guess_type(name)[0] or "application/octet-stream"
        self._model().objects.update_or_create(
            name=name, defaults={"content": data, "size": len(data), "content_type": content_type}
        )
        return name

    def exists(self, name):
        return self._model().objects.filter(name=name).exists()

    def delete(self, name):
        self._model().objects.filter(name=name).delete()

    def size(self, name):
        obj = self._model().objects.filter(name=name).only("size").first()
        if obj is None:
            raise FileNotFoundError(name)
        return obj.size

    def url(self, name):
        return reverse("core:stored_file", kwargs={"name": name})

    def listdir(self, path):
        prefix = f"{path.rstrip('/')}/" if path else ""
        names = self._model().objects.filter(name__startswith=prefix).values_list("name", flat=True)
        dirs, files = set(), []
        for full in names:
            rest = full[len(prefix):]
            if "/" in rest:
                dirs.add(rest.split("/", 1)[0])
            else:
                files.append(rest)
        return sorted(dirs), files

    def get_created_time(self, name):
        obj = self._model().objects.filter(name=name).only("created_at").first()
        if obj is None:
            raise FileNotFoundError(name)
        return obj.created_at

    get_modified_time = get_created_time
    get_accessed_time = get_created_time
