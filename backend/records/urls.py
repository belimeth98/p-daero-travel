from django.urls import path

from .serializers import ExpenseSerializer, VisitSerializer
from .views import ExpenseSummary, RecordDetail, RecordList
from .rates import RateView
from .maps import MapRoute, TripMap
from . import checklist
from .analysis import TravelAnalysis, TripAnalysis

urlpatterns = [
    path("trips/<int:tid>/analysis/", TripAnalysis.as_view()),
    path("accounts/me/travel-analysis/", TravelAnalysis.as_view()),
    path("trips/<int:tid>/checklist/", checklist.ListItems.as_view()),
    path("trips/<int:tid>/checklist/<int:pk>/", checklist.EditItem.as_view()),
    path("trips/<int:tid>/checklist-summary/", checklist.Summary.as_view()),
    path("trips/<int:tid>/checklist-recommendations/", checklist.Recommendations.as_view()),
    path("trips/<int:tid>/checklist/bulk-add/", checklist.BulkAdd.as_view()),
    path("trips/<int:tid>/map/", TripMap.as_view()),
    path("trips/<int:tid>/map/route/", MapRoute.as_view()),
    path("exchange-rates/", RateView.as_view()),
    path("trips/<int:tid>/expense-summary/", ExpenseSummary.as_view()),
]
for slug, serializer in (("expenses", ExpenseSerializer), ("visits", VisitSerializer)):
    root = f"trips/<int:tid>/{slug}/"
    urlpatterns += [
        path(root, RecordList.as_view(serializer_class=serializer), name=slug + "-list"),
        path(root + "<int:pk>/", RecordDetail.as_view(serializer_class=serializer), name=slug + "-detail"),
    ]
