from django.urls import path
from django.contrib.auth import views as auth_views
from . import views

urlpatterns = [
    path('', views.home, name='home'),
    path('robots.txt', views.robots_txt, name='robots_txt'),
    path('sitemap.xml', views.sitemap_xml, name='sitemap_xml'),
    path('googlef66272eb13f33e10.html', views.google_site_verification, name='google_site_verification'),
    path('register/', views.signup, name='signup'),
    path('register/earner/', views.register, name='register'),
    path('register/customer/', views.customer_register, name='customer_register'),
    path('customer/register/', views.signup, name='customer_register_entry'),
    path('payment/<int:user_id>/', views.payment, name='payment'),
    path('checkout/<int:payment_id>/', views.checkout_options, name='checkout_options'),
    path('checkout/<int:payment_id>/<str:provider>/', views.checkout_start, name='checkout_start'),
    path('payments/cancelled/', views.payment_cancelled, name='payment_cancelled'),
    path('payments/paypal/return/', views.paypal_return, name='paypal_return'),
    path('payments/stripe/return/', views.stripe_return, name='stripe_return'),
    path('payments/stripe/webhook/', views.stripe_webhook, name='stripe_webhook'),
    path('customer/account/', views.customer_dashboard, name='customer_dashboard'),
    path('customer/book/<int:provider_id>/', views.book_service, name='book_service'),
    path('bookings/<int:booking_id>/chat/', views.service_chat, name='service_chat'),
    path('bookings/<int:booking_id>/complete/', views.complete_booking, name='complete_booking'),
    path('account/home/', views.account_home, name='account_home'),
    path('account/setup/', views.account_setup, name='account_setup'),
    path('account/', views.member_dashboard, name='member_dashboard'),
    path('community/', views.member_directory, name='member_directory'),
    path('inbox/', views.inbox, name='inbox'),
    path('chat/start/<int:member_id>/', views.start_conversation, name='start_conversation'),
    path('chat/<int:conversation_id>/', views.conversation_detail, name='conversation_detail'),
    path('chat/<int:conversation_id>/updates/', views.conversation_updates, name='conversation_updates'),
    path('chat/<int:conversation_id>/safety/', views.conversation_safety, name='conversation_safety'),
    path('login/', auth_views.LoginView.as_view(template_name='members/login.html', redirect_authenticated_user=True), name='login'),
    path('password-reset/', auth_views.PasswordResetView.as_view(
        template_name='members/password_reset_form.html',
        email_template_name='members/password_reset_email.txt',
        subject_template_name='members/password_reset_subject.txt',
    ), name='password_reset'),
    path('password-reset/done/', auth_views.PasswordResetDoneView.as_view(
        template_name='members/password_reset_done.html',
    ), name='password_reset_done'),
    path('reset/<uidb64>/<token>/', auth_views.PasswordResetConfirmView.as_view(
        template_name='members/password_reset_confirm.html',
    ), name='password_reset_confirm'),
    path('reset/complete/', auth_views.PasswordResetCompleteView.as_view(
        template_name='members/password_reset_complete.html',
    ), name='password_reset_complete'),
    path('logout/', auth_views.LogoutView.as_view(), name='logout'),
    path('payments/mpesa/callback/', views.mpesa_callback, name='mpesa_callback'),
    path('payments/payhero/callback/', views.payhero_callback, name='payhero_callback'),
]
