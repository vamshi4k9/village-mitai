from django.urls import path, include
from .views import BannerListView, CategoryViewSet, CreateReviewView, DeliverOrderView, DeliveryConfigAPIView, FieldMarketingFormCreateView, InvoiceDetailView, ItemViewSet, ItemsByCategoryAPIView, CartViewSet, BestsellerItemsAPIView, OrderReviewStatus, ItemReviewsView, SimilarItemsView, PastOrdersView, ReviewSummaryView, SubmitRatingView, agent_dashboard, apply_coupon, cancel_order, create_offline_order, save_mobile,upload_image, search_items ,admin_login, agent_submit, validate_coupon, get_site_config, delivery_quote_view, delivery_dates_view
from rest_framework.routers import DefaultRouter
from .views import SendOTPView, VerifyOTPView, RegisterView, ProfileView, GoogleLoginView, AddressView, AddressDetailView, CreateOrderView, get_user_orders, get_total_order_value, get_order_details, get_all_transactions_and_invoices, create_order, verify_payment
from .views import AssignDeliveryView, delivery_staff_list
from .views import referral_campaigns, wallet_view, redeem_voucher_view, apply_referral_view, delivery_location_view, delivery_earnings_view
from .views import gift_cards_view, gift_card_order_view, gift_card_buy_view
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView



router = DefaultRouter()
router.register(r'categories', CategoryViewSet, basename='category')
router.register(r'items', ItemViewSet)
router.register(r'cart', CartViewSet, basename='cart')


urlpatterns = [
    path('api/', include(router.urls)),
    path('api/category/<str:category_name>', ItemsByCategoryAPIView.as_view(), name='items_by_category_api'),
    path('api/bestsellers/', BestsellerItemsAPIView.as_view(), name='bestsellers_api'),
    path("api/upload-image/", upload_image, name="upload-image"),
    path('api/search/', search_items, name='search-items'),
    path('api/send-otp/', SendOTPView.as_view()),
    path('api/verify-otp/', VerifyOTPView.as_view()),
    path('api/addresses/', AddressView.as_view()),
    path('api/register/', RegisterView.as_view()),
    path('api/login/', TokenObtainPairView.as_view(), name='token_obtain_pair'),
    path('api/google-login/', GoogleLoginView.as_view(), name='google_login'),
    path('api/token/refresh/', TokenRefreshView.as_view(), name='token_refresh'),
    path('api/admin-login/', admin_login, name='admin_login'),
    path('api/profile/', ProfileView.as_view()),
    path("api/create-order/", CreateOrderView.as_view(), name="create-order"),
    path('api/orders/', get_user_orders, name='user-orders'),
    path('api/orders/total/', get_total_order_value, name='total-order-value'),
    path('api/orders/<int:invoice_id>/', get_order_details, name='order-details'),
    path('api/past-orders/', PastOrdersView.as_view(), name='past-orders'),
    path('api/order-detail/<int:invoice_id>/deliver/', DeliverOrderView.as_view(), name='deliver-order'),
    path('api/order-detail/<int:invoice_id>/assign/', AssignDeliveryView.as_view(), name='assign-delivery'),
    path('api/delivery-staff/', delivery_staff_list, name='delivery-staff'),
    path('api/order-detail/<int:invoice_id>/', InvoiceDetailView.as_view(), name='invoice-detail'),
    path('api/order-detail/<str:invoice_id>/', InvoiceDetailView.as_view(), name='invoice-detail-by-number'),
    path('api/submit-rating/', SubmitRatingView.as_view(), name='submit-rating'),
    path('api/create-address/', AddressView.as_view(), name='create-address'),
    path('api/update-address/<int:address_id>/', AddressDetailView.as_view(), name='update-address'),
    path('api/delete-address/<int:address_id>/', AddressDetailView.as_view(), name='delete-address'),
    path('api/all-transactions-invoices/', get_all_transactions_and_invoices, name='all-transactions-invoices'),
    path('api/submit-recruit/', FieldMarketingFormCreateView.as_view(), name='submit-form'),
    path('api/create-order-razor/', create_order, name='create_order'),
    path('api/verify-payment/', verify_payment, name='verify_payment'),
    path('api/banners/', BannerListView.as_view(), name='banner-list'),
    path('api/apply-coupon/', apply_coupon, name='apply-coupon'),
    path('api/agent-submit/', agent_submit, name='agent-submit'),
    path("api/agent-dashboard/", agent_dashboard, name="agent-dashboard"),
    path("api/offline-order/", create_offline_order),
    path("api/validate-coupon/", validate_coupon),
    path("api/create-review/", CreateReviewView.as_view()),
    path("api/review-summary/<int:item_id>/", ReviewSummaryView.as_view()),
    path("api/item-reviews/<int:item_id>/", ItemReviewsView.as_view(), name="item-reviews"),
    path("api/similar-items/<int:item_id>/", SimilarItemsView.as_view(), name="similar-items"),
    path("api/order-reviews/<int:invoice_id>/", OrderReviewStatus.as_view()),
    path('api/save-mobile/', save_mobile),
    path("api/delivery-config/",DeliveryConfigAPIView.as_view(),name="delivery-config"),
    path("api/delivery-quote/", delivery_quote_view, name="delivery-quote"),
    path("api/delivery-dates/", delivery_dates_view, name="delivery-dates"),
    path("api/site-config/", get_site_config),
    path("api/cancel-order/<int:invoice_id>/", cancel_order, name="cancel-order"),
    path("api/referral/campaigns/", referral_campaigns, name="referral-campaigns"),
    path("api/referral/apply/", apply_referral_view, name="referral-apply"),
    path("api/wallet/", wallet_view, name="wallet"),
    path("api/wallet/redeem-voucher/", redeem_voucher_view, name="redeem-voucher"),
    path("api/delivery/location/", delivery_location_view, name="delivery-location"),
    path("api/delivery/earnings/", delivery_earnings_view, name="delivery-earnings"),
    path("api/gift-cards/", gift_cards_view, name="gift-cards"),
    path("api/gift-cards/order/", gift_card_order_view, name="gift-card-order"),
    path("api/gift-cards/buy/", gift_card_buy_view, name="gift-card-buy"),
]