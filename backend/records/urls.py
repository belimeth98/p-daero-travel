from django.urls import path

from .serializers import VisitSerializer
from .views import RecordDetail, RecordList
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
]
urlpatterns += [
    path("trips/<int:tid>/visits/", RecordList.as_view(), name="visits-list"),
    path("trips/<int:tid>/visits/<int:pk>/", RecordDetail.as_view(), name="visits-detail"),
]
