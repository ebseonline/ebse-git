from rest_framework import serializers

from .models import DEFAULT_VALID_DAYS, MAX_LINES, MAX_VALID_DAYS, Quotation, QuotationLine


class CreatorBriefSerializer(serializers.Serializer):
    """Public creator summary (no contact details)."""

    slug = serializers.CharField()
    display_name = serializers.CharField()
    photo = serializers.ImageField(source="photo_thumbnail", allow_null=True)
    is_verified = serializers.BooleanField()


class QuotationLineSerializer(serializers.ModelSerializer):
    class Meta:
        model = QuotationLine
        fields = ["kind", "description", "amount"]


class RequirementBriefSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    title = serializers.CharField()


class QuotationSerializer(serializers.ModelSerializer):
    status = serializers.CharField(source="effective_status", read_only=True)
    lines = QuotationLineSerializer(many=True, read_only=True)
    creator = CreatorBriefSerializer(read_only=True)
    requirement = RequirementBriefSerializer(read_only=True)

    class Meta:
        model = Quotation
        fields = [
            "id",
            "status",
            "total",
            "message",
            "valid_until",
            "lines",
            "creator",
            "requirement",
            "created_at",
            "responded_at",
        ]
        read_only_fields = fields


class QuotationCreateSerializer(serializers.Serializer):
    lines = QuotationLineSerializer(many=True, allow_empty=False, max_length=MAX_LINES)
    message = serializers.CharField(required=False, allow_blank=True, max_length=1000)
    valid_days = serializers.IntegerField(
        required=False,
        default=DEFAULT_VALID_DAYS,
        min_value=1,
        max_value=MAX_VALID_DAYS,
    )
