from django.urls import path
from .views import LeaveDriverListView, DriverLeaveListCreateView, DriverLeaveCancelView

urlpatterns = [
    path('', DriverLeaveListCreateView.as_view(), name='driver-leave-list-create'),
    path('drivers/', LeaveDriverListView.as_view(), name='driver-leave-drivers'),
    path('<int:pk>/cancel/', DriverLeaveCancelView.as_view(), name='driver-leave-cancel'),
]
