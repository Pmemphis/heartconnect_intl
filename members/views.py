import json
import hashlib
import hmac
import logging
import time
from xml.sax.saxutils import escape
from decimal import Decimal
from datetime import timedelta

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model, login
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.core.mail import send_mail
from django.db import transaction
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.crypto import constant_time_compare
from django.views.decorators.csrf import csrf_exempt

from .forms import ChatMessageForm, ChatReportForm, CustomerRegistrationForm, ExistingEarnerProfileForm, RegistrationForm, ServiceBookingForm, ServiceMessageForm, StkPushForm
from .models import Applicant, ChatMessage, ChatReport, Conversation, CustomerProfile, MemberBlock, MpesaPayment, OnlinePayment, ProviderPayout, ServiceBooking, ServiceMessage
from .payhero import get_transaction_status, initiate_stk_push as initiate_payhero_stk_push, is_configured as payhero_is_configured
from .online_payments import capture_paypal_order, create_paypal_order, create_stripe_checkout

logger = logging.getLogger(__name__)


def home(request):
    return render(request, 'members/index.html', {
        'site_url': settings.SITE_URL,
        'google_site_verification': settings.GOOGLE_SITE_VERIFICATION,
    })


def android_download(request):
    return render(request, 'members/android_download.html', {
        'site_url': settings.SITE_URL,
        'app_version': settings.ANDROID_APP_VERSION,
        'apk_url': settings.ANDROID_APK_URL,
        'minimum_android': settings.ANDROID_MIN_VERSION,
    })


def pwa_manifest(request):
    return JsonResponse({
        'id': '/', 'name': 'HeartConnect Global', 'short_name': 'HeartConnect',
        'description': 'Connect across borders through conversation and Kiswahili lessons.',
        'start_url': '/', 'scope': '/', 'display': 'standalone',
        'background_color': '#f8faf9', 'theme_color': '#0f766e',
        'icons': [
            {'src': '/static/members/pwa/icon.svg', 'sizes': 'any', 'type': 'image/svg+xml', 'purpose': 'any'},
            {'src': '/static/members/pwa/icon-maskable.svg', 'sizes': 'any', 'type': 'image/svg+xml', 'purpose': 'maskable'},
        ],
    }, content_type='application/manifest+json')


def service_worker(request):
    response = HttpResponse("""const CACHE='heartconnect-shell-v1';
const FALLBACK='/offline/';
self.addEventListener('install',event=>event.waitUntil(caches.open(CACHE).then(c=>c.add(FALLBACK)).then(()=>self.skipWaiting())));
self.addEventListener('activate',event=>event.waitUntil(caches.keys().then(keys=>Promise.all(keys.filter(k=>k!==CACHE).map(k=>caches.delete(k)))).then(()=>self.clients.claim())));
self.addEventListener('fetch',event=>{const req=event.request,url=new URL(req.url);if(req.method!=='GET'||url.origin!==location.origin)return;if(url.pathname.startsWith('/static/')){event.respondWith(caches.match(req).then(hit=>hit||fetch(req).then(res=>{if(res.ok){const copy=res.clone();caches.open(CACHE).then(c=>c.put(req,copy));}return res;})));return;}if(url.pathname==='/offline/'){event.respondWith(caches.match(FALLBACK).then(r=>r||fetch(req)));return;}if(req.mode==='navigate'){event.respondWith(fetch(req).catch(()=>caches.match(FALLBACK)));}});
""", content_type='application/javascript; charset=utf-8')
    response['Service-Worker-Allowed'] = '/'
    response['Cache-Control'] = 'no-cache'
    return response


def offline_page(request):
    return render(request, 'members/offline.html')


def robots_txt(request):
    content = '\n'.join([
        'User-agent: *',
        'Allow: /',
        'Disallow: /account/',
        'Disallow: /customer/account/',
        'Disallow: /admin/',
        'Disallow: /checkout/',
        'Disallow: /payment/',
        'Disallow: /payments/',
        'Disallow: /bookings/',
        'Disallow: /chat/',
        'Disallow: /inbox/',
        f'Sitemap: {settings.SITE_URL}{reverse("sitemap_xml")}',
        '',
    ])
    return HttpResponse(content, content_type='text/plain; charset=utf-8')


def google_site_verification(request):
    return HttpResponse('google-site-verification: googlef66272eb13f33e10.html', content_type='text/html; charset=utf-8')


def sitemap_xml(request):
    public_paths = ('home', 'signup')
    urls = ''.join(
        f'<url><loc>{escape(settings.SITE_URL + reverse(name))}</loc></url>'
        for name in public_paths
    )
    content = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        f'{urls}</urlset>'
    )
    return HttpResponse(content, content_type='application/xml; charset=utf-8')


def signup(request):
    if request.user.is_authenticated:
        return redirect('account_home')
    return render(request, 'members/signup.html')


def register(request):
    if request.user.is_authenticated:
        return redirect('account_home')
    if request.method == 'POST':
        form = RegistrationForm(request.POST, request.FILES)
        if form.is_valid():
            with transaction.atomic():
                account = get_user_model().objects.create_user(
                    username=form.cleaned_data['email'],
                    email=form.cleaned_data['email'],
                    password=form.cleaned_data['password'],
                )
                applicant = form.save(commit=False)
                applicant.account = account
                applicant.save()
                login(request, account, backend='django.contrib.auth.backends.ModelBackend')
            return redirect('payment', user_id=applicant.id)
    else:
        form = RegistrationForm()
    return render(request, 'members/register.html', {'form': form})


def customer_register(request):
    if request.user.is_authenticated:
        return redirect('customer_dashboard' if hasattr(request.user, 'customer_profile') else 'member_dashboard')
    if request.method == 'POST':
        form = CustomerRegistrationForm(request.POST)
        if form.is_valid():
            with transaction.atomic():
                account = get_user_model().objects.create_user(
                    username=form.cleaned_data['email'], email=form.cleaned_data['email'],
                    password=form.cleaned_data['password'],
                )
                customer = CustomerProfile.objects.create(
                    account=account, full_name=form.cleaned_data['full_name'],
                    country=form.cleaned_data['country'],
                )
                login(request, account, backend='django.contrib.auth.backends.ModelBackend')
                payment = OnlinePayment.objects.create(
                    customer=customer, payment_type='customer_joining', provider='stripe',
                    amount_usd=settings.CUSTOMER_JOINING_FEE_USD,
                )
            return redirect('checkout_options', payment_id=payment.pk)
    else:
        form = CustomerRegistrationForm()
    return render(request, 'members/customer_register.html', {'form': form})


@login_required
def payment(request, user_id):
    applicant = get_object_or_404(Applicant, id=user_id, account=request.user)
    # Existing accounts may retain an earlier pre-payment status. Let any
    # unpaid, non-rejected earner resume checkout rather than forcing signup again.
    if applicant.is_paid or applicant.status == 'rejected':
        return redirect('member_dashboard')
    form = StkPushForm(request.POST or None)
    try:
        amount_kes = int(settings.PROVIDER_JOINING_FEE_KES)
    except (TypeError, ValueError):
        amount_kes = 0
    payhero_enabled = payhero_is_configured()
    if amount_kes < 1 or not payhero_enabled:
        messages.error(request, 'M-Pesa joining payment is not configured yet. Please contact support.')
        return render(request, 'members/payment.html', {'form': form, 'applicant': applicant, 'amount_kes': amount_kes or None, 'payhero_enabled': payhero_enabled})
    if request.method == 'POST' and form.is_valid():
        try:
            payment_record = MpesaPayment.objects.create(
                applicant=applicant,
                phone_number=form.cleaned_data['phone_number'],
                amount=amount_kes,
                status='initiating',
            )
            external_reference = f'HCAPP-{applicant.pk}-{payment_record.pk}'
            result = initiate_payhero_stk_push(
                form.cleaned_data['phone_number'], external_reference, amount_kes,
                request.build_absolute_uri('/payments/payhero/callback/'), applicant.full_name,
            )
            payment_record.merchant_request_id = result['reference']
            payment_record.checkout_request_id = result['CheckoutRequestID']
            payment_record.status = 'initiated'
            payment_record.result_description = 'PayHero STK push sent.'
            payment_record.save(update_fields=['merchant_request_id', 'checkout_request_id', 'status', 'result_description'])
            messages.success(request, f'Check your phone and enter your M-Pesa PIN to pay KES {amount_kes:,}.')
        except Exception:
            if 'payment_record' in locals():
                payment_record.status = 'failed'
                payment_record.result_description = 'Could not start PayHero STK push.'
                payment_record.save(update_fields=['status', 'result_description'])
            logger.exception('Could not initiate PayHero M-Pesa payment')
            messages.error(request, 'Payment could not be started. Please try again later.')
    return render(request, 'members/payment.html', {'form': form, 'applicant': applicant, 'amount_kes': amount_kes, 'payhero_enabled': payhero_enabled})


@csrf_exempt
def payhero_callback(request):
    if request.method != 'POST':
        return JsonResponse({'detail': 'POST required'}, status=405)
    try:
        body = json.loads(request.body)
        callback = body['response']
        payment = MpesaPayment.objects.get(checkout_request_id=callback['CheckoutRequestID'])
        expected_reference = f'HCAPP-{payment.applicant_id}-{payment.pk}'
        if callback.get('ExternalReference') != expected_reference:
            raise ValueError('External reference mismatch')
    except (ValueError, KeyError, TypeError, MpesaPayment.DoesNotExist):
        logger.warning('Invalid or unknown PayHero callback')
        return JsonResponse({'status': True, 'detail': 'Accepted'})

    if payment.status != 'initiated':
        return JsonResponse({'status': True, 'detail': 'Already processed'})

    try:
        verified = get_transaction_status(payment.merchant_request_id)
    except Exception:
        logger.exception('Could not verify PayHero transaction callback')
        return JsonResponse({'status': False, 'detail': 'Verification temporarily unavailable'}, status=503)
    if verified.get('reference') != payment.merchant_request_id:
        logger.warning('PayHero status lookup returned a different transaction reference')
        return JsonResponse({'status': True, 'detail': 'Accepted'})

    with transaction.atomic():
        payment = MpesaPayment.objects.select_for_update().get(pk=payment.pk)
        if payment.status != 'initiated':
            return JsonResponse({'status': True, 'detail': 'Already processed'})
        payment.result_description = str(callback.get('ResultDesc', ''))[:255]
        if (callback.get('Status') == 'Success' and callback.get('ResultCode') == 0
                and verified.get('status') == 'SUCCESS'):
            try:
                amount = int(callback.get('Amount', 0))
            except (TypeError, ValueError):
                amount = 0
            receipt = str(callback.get('MpesaReceiptNumber', ''))
            if amount == payment.amount and receipt:
                payment.status = 'confirmed'
                payment.receipt_number = receipt[:32]
                applicant = payment.applicant
                applicant.is_paid = True
                applicant.status = 'awaiting_confirmation'
                applicant.mpesa_receipt = receipt[:32]
                applicant.save(update_fields=['is_paid', 'status', 'mpesa_receipt'])
                if applicant.account and applicant.account.email:
                    send_mail(
                        'Payment received — awaiting confirmation',
                        f"Hello {applicant.full_name}, we received your one-time M-Pesa joining payment. Your profile is now awaiting confirmation. We’ll email you when it is approved.",
                        settings.DEFAULT_FROM_EMAIL, [applicant.account.email], fail_silently=True,
                    )
            else:
                payment.result_description = 'PayHero payment amount or receipt check failed.'
        elif verified.get('status') == 'FAILED':
            payment.status = 'failed'
        payment.save(update_fields=['status', 'receipt_number', 'result_description'])
    return JsonResponse({'status': True, 'detail': 'Accepted'})


@csrf_exempt
def mpesa_callback(request):
    if request.method != 'POST':
        return JsonResponse({'detail': 'POST required'}, status=405)
    try:
        body = json.loads(request.body)
        callback = body['Body']['stkCallback']
        payment = MpesaPayment.objects.get(checkout_request_id=callback['CheckoutRequestID'])
    except (ValueError, KeyError, TypeError, MpesaPayment.DoesNotExist):
        logger.warning('Invalid or unknown Daraja callback')
        return JsonResponse({'ResultCode': 0, 'ResultDesc': 'Accepted'})

    if payment.status != 'initiated':
        return JsonResponse({'ResultCode': 0, 'ResultDesc': 'Already processed'})
    payment.result_description = callback.get('ResultDesc', '')[:255]
    payment.status = 'failed'
    if callback.get('ResultCode') == 0:
        metadata = {item['Name']: item.get('Value') for item in callback.get('CallbackMetadata', {}).get('Item', [])}
        try:
            amount = int(metadata.get('Amount', 0))
            receipt = str(metadata.get('MpesaReceiptNumber', ''))
        except (TypeError, ValueError):
            amount, receipt = 0, ''
        if amount == payment.amount and receipt:
            payment.status = 'confirmed'
            payment.receipt_number = receipt[:32]
            applicant = payment.applicant
            applicant.is_paid = True
            applicant.status = 'awaiting_confirmation'
            applicant.mpesa_receipt = receipt[:32]
            applicant.save(update_fields=['is_paid', 'status', 'mpesa_receipt'])
            if applicant.account and applicant.account.email:
                send_mail(
                    'Payment received — awaiting confirmation',
                    f"Hello {applicant.full_name}, we received your one-time M-Pesa joining payment. Your profile is now awaiting confirmation. We’ll email you when it is approved.",
                    settings.DEFAULT_FROM_EMAIL, [applicant.account.email], fail_silently=True,
                )
        else:
            payment.result_description = 'Payment amount or receipt did not match the subscription.'
    payment.save(update_fields=['status', 'receipt_number', 'result_description'])
    return JsonResponse({'ResultCode': 0, 'ResultDesc': 'Accepted'})


@login_required
def checkout_options(request, payment_id):
    customer = get_object_or_404(CustomerProfile, account=request.user)
    payment = get_object_or_404(OnlinePayment, pk=payment_id, customer=customer, status='pending')
    return render(request, 'members/checkout_options.html', {
        'payment': payment,
        'stripe_enabled': bool(settings.STRIPE_SECRET_KEY and settings.STRIPE_WEBHOOK_SECRET),
        'paypal_enabled': bool(settings.PAYPAL_CLIENT_ID and settings.PAYPAL_CLIENT_SECRET),
    })


@login_required
def checkout_start(request, payment_id, provider):
    if request.method != 'POST':
        return redirect('checkout_options', payment_id=payment_id)
    customer = get_object_or_404(CustomerProfile, account=request.user)
    payment = get_object_or_404(OnlinePayment, pk=payment_id, customer=customer, status='pending')
    if provider not in ('stripe', 'paypal'):
        return redirect('checkout_options', payment_id=payment.pk)
    if payment.external_id:
        if payment.provider == provider and payment.checkout_url:
            return redirect(payment.checkout_url)
        messages.error(request, 'A checkout is already open for this payment. Complete it or contact support before switching methods.')
        return redirect('checkout_options', payment_id=payment.pk)
    payment.provider = provider
    payment.save(update_fields=['provider'])
    try:
        if provider == 'stripe':
            checkout_url = create_stripe_checkout(
                payment,
                request.build_absolute_uri('/payments/stripe/return/?session_id={CHECKOUT_SESSION_ID}'),
                request.build_absolute_uri('/payments/cancelled/'),
            )
        else:
            checkout_url = create_paypal_order(
                payment,
                request.build_absolute_uri('/payments/paypal/return/'),
                request.build_absolute_uri('/payments/cancelled/'),
            )
        return redirect(checkout_url)
    except Exception:
        logger.exception('Could not start %s checkout', provider)
        messages.error(request, 'Checkout could not be started. Please check back later or contact support.')
        return redirect('checkout_options', payment_id=payment.pk)


def payment_cancelled(request):
    messages.info(request, 'Payment was not completed. You can choose a payment method and try again.')
    if request.user.is_authenticated and hasattr(request.user, 'customer_profile'):
        return redirect('customer_dashboard')
    return redirect('home')


def _confirm_online_payment(payment, external_id):
    with transaction.atomic():
        payment = OnlinePayment.objects.select_for_update().get(pk=payment.pk)
        if payment.status == 'paid':
            return payment
        payment.status = 'paid'
        payment.external_id = external_id or payment.external_id
        payment.paid_at = timezone.now()
        payment.save(update_fields=['status', 'external_id', 'paid_at'])
        if payment.payment_type == 'customer_joining':
            CustomerProfile.objects.filter(pk=payment.customer_id).update(is_paid=True)
        elif payment.booking_id:
            booking = ServiceBooking.objects.select_for_update().get(pk=payment.booking_id)
            booking.status = 'awaiting_confirmation'
            booking.save(update_fields=['status'])
        return payment


@login_required
def paypal_return(request):
    customer = get_object_or_404(CustomerProfile, account=request.user)
    order_id = request.GET.get('token', '')
    payment = get_object_or_404(OnlinePayment, customer=customer, provider='paypal', external_id=order_id)
    if payment.status != 'paid':
        try:
            result = capture_paypal_order(order_id)
            captures = result.get('purchase_units', [{}])[0].get('payments', {}).get('captures', [])
            capture = next((item for item in captures if item.get('status') == 'COMPLETED'), None)
            if result.get('status') == 'COMPLETED' and capture:
                amount = capture.get('amount', {})
                if amount.get('currency_code') != 'USD' or Decimal(amount.get('value', '0')) != payment.amount_usd:
                    logger.error('PayPal capture amount mismatch for payment %s', payment.pk)
                    messages.error(request, 'We could not verify the payment. Please contact support.')
                    return redirect('customer_dashboard')
                _confirm_online_payment(payment, order_id)
                if payment.payment_type == 'service_booking':
                    messages.success(request, 'Payment received. Your booking is pending confirmation by our team.')
                else:
                    messages.success(request, 'Payment received. Your membership is now active.')
            else:
                messages.info(request, 'PayPal has not confirmed this payment yet.')
        except Exception:
            logger.exception('Could not capture PayPal order %s', order_id)
            messages.error(request, 'We could not confirm your PayPal payment yet. Please check your account shortly.')
    return redirect('customer_dashboard')


@login_required
def stripe_return(request):
    customer = get_object_or_404(CustomerProfile, account=request.user)
    session_id = request.GET.get('session_id', '')
    payment = get_object_or_404(OnlinePayment, customer=customer, provider='stripe', external_id=session_id)
    if payment.status == 'paid':
        if payment.payment_type == 'service_booking':
            messages.success(request, 'Payment received. Your booking is pending confirmation by our team.')
        else:
            messages.success(request, 'Payment received. Your membership is now active.')
    else:
        messages.info(request, 'Stripe is confirming your payment. Refresh your account in a moment.')
    return redirect('customer_dashboard')


@csrf_exempt
def stripe_webhook(request):
    if request.method != 'POST':
        return HttpResponse(status=405)
    secret = settings.STRIPE_WEBHOOK_SECRET
    signature = request.headers.get('Stripe-Signature', '')
    if not secret or not signature:
        return HttpResponse(status=400)
    values = {}
    for item in signature.split(','):
        key, _, value = item.partition('=')
        values.setdefault(key, []).append(value)
    try:
        timestamp = int(values['t'][0])
        expected = hmac.new(secret.encode(), str(timestamp).encode() + b'.' + request.body, hashlib.sha256).hexdigest()
    except (KeyError, ValueError, TypeError):
        return HttpResponse(status=400)
    if abs(time.time() - timestamp) > 300 or not any(constant_time_compare(expected, value) for value in values.get('v1', [])):
        return HttpResponse(status=400)
    try:
        event = json.loads(request.body)
        if event.get('type') not in ('checkout.session.completed', 'checkout.session.async_payment_succeeded'):
            return HttpResponse(status=200)
        session = event['data']['object']
        if session.get('payment_status') != 'paid' or session.get('currency') != 'usd':
            return HttpResponse(status=200)
        payment = OnlinePayment.objects.get(pk=int(session['metadata']['payment_id']))
        if payment.provider != 'stripe' or payment.external_id != session.get('id'):
            return HttpResponse(status=400)
        if int(payment.amount_usd * 100) != int(session.get('amount_total', 0)):
            logger.error('Stripe checkout amount mismatch for payment %s', payment.pk)
            return HttpResponse(status=400)
        _confirm_online_payment(payment, session['id'])
    except (ValueError, KeyError, TypeError, OnlinePayment.DoesNotExist):
        logger.exception('Invalid Stripe checkout webhook')
        return HttpResponse(status=400)
    return HttpResponse(status=200)


@login_required
def customer_dashboard(request):
    customer = get_object_or_404(CustomerProfile, account=request.user)
    bookings = customer.bookings.select_related('provider').order_by('-created_at')
    providers = Applicant.objects.filter(status='approved', is_paid=True).filter(Q(offers_paid_chat=True) | Q(teaches_kiswahili=True))
    return render(request, 'members/customer_dashboard.html', {
        'customer': customer, 'bookings': bookings, 'providers': providers,
        'membership_fee_usd': settings.CUSTOMER_JOINING_FEE_USD,
    })


@login_required
def book_service(request, provider_id):
    customer = get_object_or_404(CustomerProfile, account=request.user)
    if not customer.is_paid:
        messages.info(request, 'Complete the $8.50 customer joining payment before booking a service.')
        payment = customer.payments.filter(payment_type='customer_joining', status='pending').order_by('-created_at').first()
        if not payment:
            payment = OnlinePayment.objects.create(
                customer=customer, payment_type='customer_joining', provider='stripe',
                amount_usd=settings.CUSTOMER_JOINING_FEE_USD,
            )
        return redirect('checkout_options', payment_id=payment.pk)
    provider = get_object_or_404(Applicant, pk=provider_id, status='approved', is_paid=True)
    form = ServiceBookingForm(
        request.POST or None,
        provider=provider,
        initial={'service_type': request.GET.get('service', '')},
    )
    if request.method == 'POST' and form.is_valid():
        service = form.cleaned_data['service_type']
        if service == 'chat':
            amount = provider.chat_rate_usd * form.cleaned_data['chat_hours']
        else:
            amount = provider.lesson_rate_usd
        booking = ServiceBooking.objects.create(
            customer=customer, provider=provider, service_type=service,
            scheduled_at=form.cleaned_data['scheduled_at'],
            chat_hours=form.cleaned_data['chat_hours'], amount_usd=amount,
            payout_usd=amount,
        )
        payment = OnlinePayment.objects.create(
            customer=customer, booking=booking, payment_type='service_booking',
            provider='stripe', amount_usd=amount,
        )
        return redirect('checkout_options', payment_id=payment.pk)
    return render(request, 'members/book_service.html', {'form': form, 'provider': provider})


@login_required
def complete_booking(request, booking_id):
    if request.method != 'POST':
        return redirect('member_dashboard')
    provider = get_object_or_404(Applicant, account=request.user)
    booking = get_object_or_404(ServiceBooking, pk=booking_id, provider=provider, status='assigned')
    booking.status = 'completed'
    booking.completed_at = timezone.now()
    booking.save(update_fields=['status', 'completed_at'])
    messages.success(request, 'Booking marked complete. Your payout remains visible in your earnings.')
    return redirect('member_dashboard')


@login_required
def service_chat(request, booking_id):
    booking = get_object_or_404(ServiceBooking.objects.select_related('customer__account', 'provider__account'), pk=booking_id)
    is_customer = booking.customer.account_id == request.user.id
    is_provider = booking.provider_id and booking.provider.account_id == request.user.id
    if not (is_customer or is_provider):
        return redirect('account_home')
    if booking.service_type != 'chat' or booking.status != 'assigned' or not booking.provider_id:
        messages.info(request, 'This paid conversation is not available yet.')
        return redirect('customer_dashboard' if is_customer else 'member_dashboard')
    start = booking.scheduled_at
    end = start + timedelta(hours=booking.chat_hours)
    session_open = start <= timezone.now() < end
    form = ServiceMessageForm(request.POST or None)
    if request.method == 'POST' and session_open and form.is_valid():
        ServiceMessage.objects.create(booking=booking, sender=request.user, body=form.cleaned_data['body'])
        return redirect('service_chat', booking_id=booking.pk)
    return render(request, 'members/service_chat.html', {
        'booking': booking,
        'messages_list': booking.messages.select_related('sender'),
        'form': form,
        'session_open': session_open,
        'session_upcoming': timezone.now() < start,
        'customer_side': is_customer,
        'other_name': booking.provider.full_name if is_customer else booking.customer.full_name,
        'session_end': end,
    })


@login_required
def member_dashboard(request):
    if hasattr(request.user, 'customer_profile'):
        return redirect('customer_dashboard')
    applicant = Applicant.objects.filter(account=request.user).first()
    if applicant is None:
        return render(request, 'members/account_unlinked.html')
    if applicant.can_use_app:
        bookings = applicant.service_bookings.select_related('customer').order_by('-created_at')
        payouts = applicant.payouts.select_related('booking').order_by('-created_at')
        return render(request, 'members/dashboard.html', {'applicant': applicant, 'bookings': bookings, 'payouts': payouts})
    return render(request, 'members/status.html', {'applicant': applicant})


@login_required
def account_home(request):
    if hasattr(request.user, 'customer_profile'):
        return redirect('customer_dashboard')
    return redirect('member_dashboard')


@login_required
def account_setup(request):
    if hasattr(request.user, 'customer_profile'):
        return redirect('customer_dashboard')
    if Applicant.objects.filter(account=request.user).exists():
        return redirect('member_dashboard')
    form = ExistingEarnerProfileForm(request.POST or None, request.FILES or None)
    if request.method == 'POST' and form.is_valid():
        applicant = form.save(commit=False)
        applicant.account = request.user
        applicant.save()
        messages.success(request, 'Your profile is saved. Complete the joining payment to submit it for review.')
        return redirect('payment', user_id=applicant.pk)
    return render(request, 'members/account_setup.html', {'form': form})


def _active_member(request):
    applicant = get_object_or_404(Applicant, account=request.user)
    if not applicant.can_use_app:
        return None
    return applicant


@login_required
def member_directory(request):
    if hasattr(request.user, 'customer_profile'):
        return redirect('customer_dashboard')
    applicant = _active_member(request)
    if applicant is None:
        return redirect('member_dashboard')
    members = Applicant.objects.filter(status='approved', is_paid=True).exclude(pk=applicant.pk)
    members = members.exclude(blocks_received__blocker=applicant).exclude(blocks_made__blocked=applicant)
    search = request.GET.get('q', '').strip()
    if search:
        members = members.filter(
            Q(full_name__icontains=search) | Q(country__icontains=search) |
            Q(introduction__icontains=search) | Q(languages__icontains=search) |
            Q(interests__icontains=search)
        )
    return render(request, 'members/directory.html', {'applicant': applicant, 'members': members.distinct(), 'search': search})


@login_required
def start_conversation(request, member_id):
    if request.method != 'POST':
        return redirect('member_directory')
    applicant = _active_member(request)
    if applicant is None:
        return redirect('member_dashboard')
    other = get_object_or_404(Applicant, pk=member_id, status='approved', is_paid=True)
    if other.pk == applicant.pk:
        return redirect('member_directory')
    blocked = MemberBlock.objects.filter(
        Q(blocker=applicant, blocked=other) | Q(blocker=other, blocked=applicant)
    ).exists()
    if blocked:
        messages.error(request, 'This conversation is unavailable.')
        return redirect('member_directory')
    first, second = sorted((applicant, other), key=lambda member: member.pk)
    conversation, _ = Conversation.objects.get_or_create(member_one=first, member_two=second)
    return redirect('conversation_detail', conversation_id=conversation.pk)


@login_required
def inbox(request):
    applicant = _active_member(request)
    if applicant is None:
        return redirect('member_dashboard')
    conversations = Conversation.objects.filter(Q(member_one=applicant) | Q(member_two=applicant)).select_related('member_one', 'member_two')
    conversations = conversations.exclude(
        Q(member_one__blocks_made__blocked=applicant) | Q(member_two__blocks_made__blocked=applicant) |
        Q(member_one__blocks_received__blocker=applicant) | Q(member_two__blocks_received__blocker=applicant)
    ).distinct()
    items = [{'conversation': conversation, 'other': conversation.other_member(applicant)} for conversation in conversations]
    return render(request, 'members/inbox.html', {'applicant': applicant, 'conversations': items})


@login_required
def conversation_detail(request, conversation_id):
    applicant = _active_member(request)
    if applicant is None:
        return redirect('member_dashboard')
    conversation = get_object_or_404(
        Conversation.objects.select_related('member_one', 'member_two'), pk=conversation_id
    )
    if not conversation.has_member(applicant):
        return redirect('inbox')
    other = conversation.other_member(applicant)
    if not other.can_use_app:
        messages.info(request, 'This member’s account is not currently active.')
        return redirect('inbox')
    blocked = MemberBlock.objects.filter(
        Q(blocker=applicant, blocked=other) | Q(blocker=other, blocked=applicant)
    ).exists()
    if blocked:
        messages.info(request, 'This conversation is unavailable.')
        return redirect('inbox')
    form = ChatMessageForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        ChatMessage.objects.create(conversation=conversation, sender=applicant, body=form.cleaned_data['body'])
        conversation.save(update_fields=['updated_at'])
        return redirect('conversation_detail', conversation_id=conversation.pk)
    return render(request, 'members/conversation.html', {
        'applicant': applicant, 'other': other, 'conversation': conversation,
        'messages_list': conversation.messages.select_related('sender'), 'form': form,
        'report_form': ChatReportForm(),
    })


@login_required
def conversation_updates(request, conversation_id):
    applicant = _active_member(request)
    if applicant is None:
        return JsonResponse({'detail': 'Active membership required.'}, status=403)
    conversation = get_object_or_404(Conversation, pk=conversation_id)
    if not conversation.has_member(applicant):
        return JsonResponse({'detail': 'Conversation unavailable.'}, status=404)
    other = conversation.other_member(applicant)
    if not other.can_use_app or MemberBlock.objects.filter(
        Q(blocker=applicant, blocked=other) | Q(blocker=other, blocked=applicant)
    ).exists():
        return JsonResponse({'detail': 'Conversation unavailable.'}, status=403)
    try:
        after = max(0, int(request.GET.get('after', '0')))
    except (TypeError, ValueError):
        after = 0
    new_messages = conversation.messages.filter(pk__gt=after).select_related('sender')[:100]
    data = [{
        'id': message.pk,
        'body': message.body,
        'created_at': message.created_at.isoformat(),
        'sent_by_you': message.sender_id == applicant.pk,
    } for message in new_messages]
    response = JsonResponse({'messages': data})
    response['Cache-Control'] = 'no-store'
    return response


@login_required
def conversation_safety(request, conversation_id):
    if request.method != 'POST':
        return redirect('inbox')
    applicant = _active_member(request)
    if applicant is None:
        return redirect('member_dashboard')
    conversation = get_object_or_404(Conversation, pk=conversation_id)
    if not conversation.has_member(applicant):
        return redirect('inbox')
    other = conversation.other_member(applicant)
    action = request.POST.get('action')
    if action == 'block':
        MemberBlock.objects.get_or_create(blocker=applicant, blocked=other)
        messages.success(request, 'Member blocked. They can no longer message you.')
    elif action == 'report':
        form = ChatReportForm(request.POST)
        if form.is_valid():
            report = form.save(commit=False)
            report.reporter = applicant
            report.reported = other
            report.conversation = conversation
            report.save()
            messages.success(request, 'Your report was sent to our review team.')
        else:
            messages.error(request, 'Please add a short reason before sending your report.')
    if action == 'block':
        return redirect('inbox')
    return redirect('conversation_detail', conversation_id=conversation.pk)
