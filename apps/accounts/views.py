import logging

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.tokens import default_token_generator
from django.db import IntegrityError, transaction
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from drf_spectacular.utils import extend_schema, inline_serializer
from kombu.exceptions import OperationalError
from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.views import TokenObtainPairView

from apps.accounts.serializers import RegisterSerializer
from apps.accounts.tasks import send_user_confirmation_email

User = get_user_model()
logger = logging.getLogger(__name__)


account_message = inline_serializer(
    name="AccountMessage", fields={"message": serializers.CharField()}
)


class CustomTokenObtainPairView(TokenObtainPairView):
    throttle_scope = "auth"


class RegisterView(APIView):
    throttle_scope = "auth"

    @extend_schema(request=RegisterSerializer, responses={201: account_message})
    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        validated = serializer.validated_data

        try:
            with transaction.atomic():
                host = User.objects.create_user(
                    first_name=validated["first_name"],
                    last_name=validated["last_name"],
                    username=validated["username"],
                    email=validated["email"],
                    password=validated["password"],
                    is_active=False,
                )
                uid = urlsafe_base64_encode(force_bytes(host.pk))
                token = default_token_generator.make_token(host)
                verification_link = (
                    f"{settings.FRONTEND_URL}/verify-email/{uid}/{token}"
                )
                send_user_confirmation_email.delay(
                    host.username, host.email, verification_link
                )
        except OperationalError:
            logger.warning("Confirmation email broker unavailable")
            return Response(
                {
                    "error": "We couldn't create your account right now. Please try again in a moment."
                },
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        except IntegrityError:
            # A concurrent registration can pass validation before the first one commits.
            RegisterSerializer(data=request.data).is_valid(raise_exception=True)
            raise

        return Response(
            {
                "message": "Account created. Please check your email to activate your account."
            },
            status=status.HTTP_201_CREATED,
        )


class VerifyEmailView(APIView):
    @extend_schema(responses={200: account_message})
    def get(self, request, uid, token):
        try:
            user_id = force_str(urlsafe_base64_decode(uid))
            host = User.objects.get(id=user_id)
        except (TypeError, ValueError, OverflowError, User.DoesNotExist):
            return Response(
                {"error": "Invalid activation link."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if not default_token_generator.check_token(host, token):
            return Response(
                {"error": "Invalid or expired activation link."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if not host.is_active:
            host.is_active = True
            host.save(update_fields=["is_active"])

        return Response(
            {"message": "Account activated. You can sign in now and play!"},
            status=status.HTTP_200_OK,
        )
