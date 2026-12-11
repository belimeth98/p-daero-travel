from rest_framework import serializers

from .models import City, CityServiceSupport, Country, Currency


class CurrencySerializer(serializers.ModelSerializer):
    class Meta:
        model = Currency
        fields = ["code", "name", "minor_units"]


class CountrySerializer(serializers.ModelSerializer):
    default_currency_code = serializers.CharField(source="default_currency_id", read_only=True)

    class Meta:
        model = Country
        fields = ["code", "name_ko", "default_currency_code"]


class CitySerializer(serializers.ModelSerializer):
    country_code = serializers.CharField(source="country_id", read_only=True)

    class Meta:
        model = City
        fields = ["id", "country_code", "city_key", "name_ko", "name_local", "admin_area",
                  "timezone", "latitude", "longitude"]


class CityServiceSupportSerializer(serializers.ModelSerializer):
    operation_policy = serializers.SerializerMethodField()

    def get_operation_policy(self, obj):
        # No approved provider operation policy is connected yet. Technical support
        # records never grant permission to call, store, display, recommend or export.
        return {"status": "UNVERIFIED", "automatic_lookup_allowed": False}

    class Meta:
        model = CityServiceSupport
        fields = ["id", "city_id", "provider", "service_type", "transport_mode", "status",
                  "verified_at", "notes", "operation_policy"]
