from django.shortcuts import get_object_or_404
from django.utils.cache import add_never_cache_headers
from pydantic import ValidationError as SchemaError
from rest_framework import serializers, status
from rest_framework.response import Response

from trips.versioning import OwnedTripView, PlanVersionSerializer

from .approval import approve_proposal, cancel_proposal
from .chat import redact_private_text
from .models import AIProposal
from .proposal_schema import Constraints
from .proposals import generate_proposal, proposal_status


class ProposalInput(PlanVersionSerializer):
    request_type = serializers.ChoiceField(choices=AIProposal.RequestType.choices)
    request_reason = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")
    constraints = serializers.DictField(required=False, default=dict)

    def validate_constraints(self, value):
        try:
            return Constraints.model_validate(value)
        except SchemaError as exc:
            fields = [".".join(map(str, error["loc"])) for error in exc.errors(include_input=False)]
            raise serializers.ValidationError({name: "조건의 형식을 확인해 주세요." for name in fields}) from None

    def validate_request_reason(self, value):
        return redact_private_text(value)

    def validate(self, attrs):
        if set(self.initial_data) - set(self.fields):
            raise serializers.ValidationError("지원하지 않는 제안 요청 필드가 있어요.")
        return attrs


class ProposalSerializer(serializers.ModelSerializer):
    status = serializers.SerializerMethodField()

    class Meta:
        model = AIProposal
        fields = ["id", "trip_id", "request_type", "request_reason", "base_plan_version", "constraints", "candidates",
                  "status", "selected_key", "expires_at", "approved_at", "applied_plan_version", "created_at"]
        read_only_fields = fields

    def get_status(self, instance):
        return proposal_status(instance)


class PrivateProposalView(OwnedTripView):
    serializer_class = ProposalSerializer

    def finalize_response(self, *args, **kwargs):
        response = super().finalize_response(*args, **kwargs)
        add_never_cache_headers(response)
        return response

    def get_proposal(self, trip, pid):
        return get_object_or_404(trip.ai_proposals, pk=pid)


class ProposalCollectionView(PrivateProposalView):
    def get(self, request, tid):
        trip = self.get_trip()
        page = self.paginate_queryset(trip.ai_proposals.all())
        return self.get_paginated_response(self.get_serializer(page, many=True).data)

    def post(self, request, tid):
        trip = self.get_trip()
        payload = ProposalInput(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        proposal = generate_proposal(
            trip, data["request_type"], data["request_reason"], data["constraints"], data["expected_plan_version"],
        )
        return Response(self.get_serializer(proposal).data, status=status.HTTP_201_CREATED)


class ProposalDetailView(PrivateProposalView):
    def get(self, request, tid, pid):
        return Response(self.get_serializer(self.get_proposal(self.get_trip(), pid)).data)


class EditInput(serializers.Serializer):
    index = serializers.IntegerField(min_value=0, max_value=63, required=False)
    itinerary_id = serializers.IntegerField(min_value=1, max_value=2**63 - 1, required=False)
    remove = serializers.BooleanField(required=False)
    day_index = serializers.IntegerField(min_value=1, max_value=2147483647, required=False)
    sort_order = serializers.IntegerField(min_value=1, max_value=2147483647, required=False)
    start = serializers.TimeField(allow_null=True, required=False)
    end = serializers.TimeField(allow_null=True, required=False)

    def validate(self, attrs):
        if ("index" in attrs) == ("itinerary_id" in attrs):
            raise serializers.ValidationError("수정할 일정을 하나만 지정해 주세요.")
        if not attrs.get("remove") and {"day_index", "sort_order", "start", "end"} - set(attrs):
            raise serializers.ValidationError("일차, 순서, 시간을 모두 보내 주세요.")
        return attrs


class ApprovalInput(PlanVersionSerializer):
    selected_key = serializers.CharField(max_length=64)
    edits = EditInput(many=True, required=False, max_length=64)


class ProposalApprovalView(PrivateProposalView):
    def post(self, request, tid, pid):
        trip = self.get_trip()
        proposal = self.get_proposal(trip, pid)
        payload = ApprovalInput(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        approved = approve_proposal(trip, proposal, data["selected_key"], data["expected_plan_version"],
                                    data.get("edits", ()))
        return Response({
            **self.get_serializer(approved).data, "plan_version": approved.applied_plan_version,
            "before_snapshot": approved.before_snapshot, "after_snapshot": approved.after_snapshot,
        })


class ProposalCancellationView(PrivateProposalView):
    def post(self, request, tid, pid):
        trip = self.get_trip()
        proposal = self.get_proposal(trip, pid)
        return Response(self.get_serializer(cancel_proposal(trip, proposal)).data)


class ReplanHistorySerializer(serializers.ModelSerializer):
    class Meta:
        model = AIProposal
        fields = ["id", "trip_id", "request_type", "request_reason", "selected_key", "base_plan_version",
                  "applied_plan_version", "approved_at", "before_snapshot", "after_snapshot"]
        read_only_fields = fields


class ReplanHistoryView(PrivateProposalView):
    serializer_class = ReplanHistorySerializer

    def get(self, request, tid):
        trip = self.get_trip()
        history = trip.ai_proposals.filter(status=AIProposal.Status.APPROVED).order_by("-approved_at", "-pk")
        page = self.paginate_queryset(history)
        return self.get_paginated_response(self.get_serializer(page, many=True).data)
