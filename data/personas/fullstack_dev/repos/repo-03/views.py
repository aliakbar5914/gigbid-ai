# orders/api/views.py  (synthetic sample code)
from django.db import transaction
from rest_framework import mixins, permissions, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from orders.models import Cart, Order, Product
from .serializers import OrderSerializer, ProductSerializer


class IsRepForCustomer(permissions.BasePermission):
    def has_object_permission(self, request, view, obj):
        return obj.customer.rep_id == request.user.id


class ProductViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = ProductSerializer

    def get_queryset(self):  # per-customer price list
        return Product.objects.with_price_for(self.request.query_params.get("customer"))


class OrderViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    serializer_class = OrderSerializer
    permission_classes = [permissions.IsAuthenticated, IsRepForCustomer]

    def get_queryset(self):
        return (Order.objects.filter(customer__rep=self.request.user)
                .select_related("customer").prefetch_related("lines__product"))

    @action(detail=False, methods=["post"])
    def checkout(self, request):
        cart = Cart.objects.get(rep=request.user, customer_id=request.data["customer"])
        with transaction.atomic():
            order = cart.to_order()
        return Response(OrderSerializer(order).data, status=201)
