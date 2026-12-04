from django.db import models


class StoredFile(models.Model):
    """
    File contents kept in the database (used by core.storage.DatabaseStorage).

    Serverless hosts such as Vercel have no persistent disk, so uploaded proof
    photos are stored here instead. Photos are downscaled before saving, so
    each row stays small (typically 150–400 KB).
    """

    name = models.CharField(max_length=255, unique=True)
    content = models.BinaryField()
    content_type = models.CharField(max_length=100, blank=True)
    size = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.name
