from django import forms
from django.conf import settings
from django.contrib.auth import get_user_model

from catalog.models import Product
from core.forms import DateInput, StyledForm, StyledModelForm

from .models import MasterTarget, ProductionLog

User = get_user_model()


def masters_queryset():
    return User.objects.filter(role=User.Role.MASTER, is_active=True).order_by("first_name", "username")


def shrink_image(uploaded, max_side=1600, quality=80):
    """
    Re-encode an uploaded photo as a JPEG no larger than `max_side` pixels.
    Phone photos (3–8 MB) become ~200–400 KB, which keeps the database small
    and works within serverless request limits. Returns the original file if
    it cannot be processed.
    """
    from io import BytesIO

    from django.core.files.base import ContentFile
    from PIL import Image, ImageOps

    try:
        uploaded.seek(0)
        img = Image.open(uploaded)
        img = ImageOps.exif_transpose(img)
        if img.mode not in ("RGB", "L"):
            img = img.convert("RGB")
        img.thumbnail((max_side, max_side))
        buffer = BytesIO()
        img.save(buffer, format="JPEG", quality=quality, optimize=True)
    except Exception:  # keep the original if Pillow can't handle it
        uploaded.seek(0)
        return uploaded
    stem = (uploaded.name or "proof").rsplit(".", 1)[0]
    return ContentFile(buffer.getvalue(), name=f"{stem}.jpg")


class ProofValidationMixin:
    def clean_proof_image(self):
        from django.core.files.uploadedfile import UploadedFile

        image = self.cleaned_data.get("proof_image")
        limit_mb = settings.BAKERY["PROOF_MAX_UPLOAD_MB"]
        if isinstance(image, UploadedFile):
            if image.size > limit_mb * 1024 * 1024:
                raise forms.ValidationError(f"Photo is too large – maximum {limit_mb} MB.")
            image = shrink_image(image)
        return image


class MasterProductionForm(ProofValidationMixin, StyledModelForm):
    """What a Master fills on their phone."""

    class Meta:
        model = ProductionLog
        fields = ("product", "shift", "quantity_pieces", "batch_no", "proof_image", "proof_note")
        widgets = {
            "quantity_pieces": forms.NumberInput(attrs={"min": 1, "inputmode": "numeric", "placeholder": "e.g. 500"}),
            "proof_image": forms.ClearableFileInput(attrs={"accept": "image/*", "capture": "environment"}),
            "proof_note": forms.Textarea(attrs={"rows": 2, "placeholder": "Shift / batch note, helpers present…"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["product"].queryset = Product.objects.active()
        self.fields["product"].empty_label = None
        if not self.instance.pk:
            default = Product.get_default()
            if default:
                self.fields["product"].initial = default.pk


class AdminProductionForm(ProofValidationMixin, StyledModelForm):
    """Admin correction / back-dated entry on behalf of a master."""

    class Meta:
        model = ProductionLog
        fields = ("master", "product", "production_date", "shift", "quantity_pieces", "batch_no",
                  "proof_image", "proof_note", "status", "review_note")
        widgets = {"production_date": DateInput()}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["master"].queryset = masters_queryset()
        self.fields["product"].queryset = Product.objects.active()


class ReviewForm(StyledForm):
    status = forms.ChoiceField(choices=ProductionLog.Status.choices)
    review_note = forms.CharField(max_length=200, required=False)


class MasterTargetForm(StyledModelForm):
    class Meta:
        model = MasterTarget
        fields = ("master", "product", "target_pieces", "effective_from", "effective_to",
                  "incentive_per_extra_piece", "notes")
        widgets = {"effective_from": DateInput(), "effective_to": DateInput()}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["master"].queryset = masters_queryset()
        self.fields["product"].queryset = Product.objects.active()
