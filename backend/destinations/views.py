from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework import generics, serializers
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny

from .models import City, CityServiceSupport, Country, Currency
from .serializers import (CitySerializer, CityServiceSupportSerializer,
                          CountrySerializer, CurrencySerializer)


class SearchQuery(serializers.Serializer):
    search = serializers.CharField(required=False, allow_blank=True, max_length=160)


class SupportQuery(serializers.Serializer):
    mode = serializers.ChoiceField(choices=CityServiceSupport.MODE_CHOICES, required=False)
    provider = serializers.CharField(required=False, max_length=40)


class PublicMasterList(generics.ListAPIView):
    permission_classes = [AllowAny]
    query_serializer_class = None

    def filters(self):
        query_class = self.query_serializer_class
        allowed = {"page", "page_size"}
        if query_class:
            allowed.update(query_class().fields)
        unknown = set(self.request.query_params) - allowed
        if unknown:
            raise ValidationError({key: ["지원하지 않는 조회 조건입니다."] for key in sorted(unknown)})
        if not query_class:
            return {}
        query = query_class(data=self.request.query_params)
        query.is_valid(raise_exception=True)
        return query.validated_data


class CountryList(PublicMasterList):
    serializer_class = CountrySerializer
    query_serializer_class = SearchQuery

    def get_queryset(self):
        search = self.filters().get("search", "")
        return Country.objects.filter(is_enabled=True).filter(
            Q(code__icontains=search) | Q(name_ko__icontains=search))


class CountryCityList(PublicMasterList):
    serializer_class = CitySerializer
    query_serializer_class = SearchQuery

    def get_queryset(self):
        search = self.filters().get("search", "")
        country = get_object_or_404(Country, pk=self.kwargs["code"], is_enabled=True)
        return City.objects.filter(country=country, is_enabled=True).filter(
            Q(name_ko__icontains=search) | Q(name_local__icontains=search)
            | Q(city_key__icontains=search) | Q(admin_area__icontains=search))


class CurrencyList(PublicMasterList):
    serializer_class = CurrencySerializer

    def get_queryset(self):
        self.filters()
        return Currency.objects.filter(is_active=True)


class CityServiceSupportList(PublicMasterList):
    serializer_class = CityServiceSupportSerializer
    query_serializer_class = SupportQuery

    def get_queryset(self):
        filters = self.filters()
        city = get_object_or_404(City, pk=self.kwargs["pk"], is_enabled=True, country__is_enabled=True)
        queryset = CityServiceSupport.objects.filter(city=city)
        if "mode" in filters:
            queryset = queryset.filter(transport_mode=filters["mode"])
        if "provider" in filters:
            queryset = queryset.filter(provider=filters["provider"])
        return queryset
