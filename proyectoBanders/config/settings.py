import os
import sys
from pathlib import Path
from dotenv import load_dotenv
from django.contrib.messages import constants as messages
from django.core.exceptions import ImproperlyConfigured

# ==========================================
# 1. RUTAS BÁSICAS Y CARGA DE ENTORNO
# ==========================================
BASE_DIR = Path(__file__).resolve().parent.parent.parent

# Vital para que Django encuentre los módulos en la estructura de Contabo
sys.path.insert(0, str(BASE_DIR))
sys.path.insert(0, os.path.join(BASE_DIR, 'proyectoBanders'))

load_dotenv(os.path.join(BASE_DIR, '.env'))

# ==========================================
# 2. SEGURIDAD
# ==========================================
SECRET_KEY = os.getenv('SECRET_KEY')
if not SECRET_KEY:
    raise ImproperlyConfigured('SECRET_KEY must be configured in the environment.')

GEMINI_API_KEY = os.getenv('GEMINI_API_KEY')
GEMINI_CREDENTIAL_ENCRYPTION_KEY = os.getenv('GEMINI_CREDENTIAL_ENCRYPTION_KEY')
DEBUG = os.getenv('DEBUG', 'False').strip().lower() in {'1', 'true', 'yes'}
ALLOWED_HOSTS = [
    host.strip()
    for host in os.getenv(
        'ALLOWED_HOSTS',
        'app.abgbanders.com,www.app.abgbanders.com,217.216.92.156,localhost,127.0.0.1',
    ).split(',')
    if host.strip()
]
if '*' in ALLOWED_HOSTS:
    raise ImproperlyConfigured("ALLOWED_HOSTS must not contain '*'.")

SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG

# ==========================================
# 3. APLICACIONES (MFA NATIVO ALLAUTH V6)
# ==========================================
INSTALLED_APPS = [
    'whitenoise.runserver_nostatic',
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'django.contrib.humanize',
    'django.contrib.sites',

    # Allauth Core & MFA Nativo
    'allauth',
    'allauth.account',
    'allauth.socialaccount',
    'allauth.mfa',

    # UI & Herramientas
    'widget_tweaks',
    'crispy_forms',
    'crispy_bootstrap5',
    'simple_history',

    # Apps del Proyecto
    'proyectoBanders.usuarios',
    'proyectoBanders.dashboard',
    'proyectoBanders.abogados',
    'proyectoBanders.clientes',
    'proyectoBanders.expedientes',
    'proyectoBanders.audiencias',
    'proyectoBanders.pages',
    'proyectoBanders.pagos',
    'proyectoBanders.busqueda',
    'proyectoBanders.asistente_ia',
    'proyectoBanders.backoffice',
]

SITE_ID = 1

# ==========================================
# 4. MIDDLEWARE (ORDEN CRÍTICO)
# ==========================================
MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware', # Manejo de estáticos en producción
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'allauth.account.middleware.AccountMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
    'simple_history.middleware.HistoryRequestMiddleware',
    'proyectoBanders.usuarios.middleware.ProtegerMFAMiddleware', # Tu bloqueo de QR
]

ROOT_URLCONF = 'proyectoBanders.config.urls'

# ==========================================
# 5. TEMPLATES
# ==========================================
TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [os.path.join(BASE_DIR, 'templates')],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                'proyectoBanders.audiencias.context_processors.notificaciones_audiencias',
            ],
        },
    },
]

WSGI_APPLICATION = 'proyectoBanders.config.wsgi.application'

# ==========================================
# 6. BASE DE DATOS (POSTGRESQL)
# ==========================================
DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.postgresql',
        'NAME': os.getenv('DB_NAME', 'config'),
        'USER': os.getenv('DB_USER', 'postgres'),
        'PASSWORD': os.getenv('DB_PASSWORD', os.getenv('POSTGRES_PASSWORD', '')),
        'HOST': os.getenv('DB_HOST', 'localhost'),
        'PORT': os.getenv('DB_PORT', '5432'),
    }
}

# ==========================================
# 7. AUTENTICACIÓN
# ==========================================
AUTH_USER_MODEL = 'usuarios.UsuarioCustom'
AUTHENTICATION_BACKENDS = [
    'django.contrib.auth.backends.ModelBackend',
    'allauth.account.auth_backends.AuthenticationBackend',
]

# ==========================================
# 8. ALLAUTH v6 CONFIG (SIN WARNINGS)
# ==========================================
ACCOUNT_ADAPTER = 'proyectoBanders.usuarios.adapter.AprobacionAdminAdapter'
ACCOUNT_LOGIN_METHODS = {'email'}
ACCOUNT_SIGNUP_FIELDS = ['email*', 'password1*', 'password2*']
ACCOUNT_EMAIL_VERIFICATION = "mandatory"
ACCOUNT_CONFIRM_EMAIL_ON_GET = False
ACCOUNT_LOGIN_ON_SIGNUP = False

ACCOUNT_FORMS = {
    'signup': 'proyectoBanders.usuarios.forms.UsuarioRegistroForm',
    'login': 'proyectoBanders.usuarios.forms.UsuarioLoginForm',
}

ACCOUNT_SESSION_REMEMBER = True

# ==========================================
# 9. MFA (MULTI-FACTOR AUTHENTICATION)
# ==========================================
MFA_SUPPORTED_TYPES = ['totp']
MFA_TOTP_ISSUER = 'Consorcio Banders'
MFA_PASSWORDS_REQUIRED = True
MFA_REAUTHENTICATE_TIMEOUT = 1800

MFA_TOTP_ACTIVATION_REDIRECT_URL = 'dashboard:index'
MFA_LOGIN_REDIRECT_URL = 'dashboard:index'

# ==========================================
# 10. ESTÁTICOS Y MULTIMEDIA
# ==========================================
STATIC_URL = '/static/'
STATIC_ROOT = os.path.join(BASE_DIR, 'staticfiles_production')
STATICFILES_DIRS = [os.path.join(BASE_DIR, 'proyectoBanders', 'static')]

MEDIA_URL = '/media/'
MEDIA_ROOT = os.path.join(BASE_DIR, 'media')
PRIVATE_ASSISTANT_MEDIA_ROOT = os.getenv(
    'PRIVATE_ASSISTANT_MEDIA_ROOT',
    os.path.join(BASE_DIR, 'private_media'),
)
DATA_UPLOAD_MAX_MEMORY_SIZE = 25 * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024

# ==========================================
# 11. REDIRECCIONES Y MENSAJES
# ==========================================
LOGIN_REDIRECT_URL = 'dashboard:index'
LOGOUT_REDIRECT_URL = 'account_login'
ACCOUNT_LOGOUT_REDIRECT_URL = 'account_login'

MESSAGE_TAGS = {
    messages.DEBUG: 'secondary',
    messages.INFO: 'info',
    messages.SUCCESS: 'success',
    messages.WARNING: 'warning',
    messages.ERROR: 'danger',
}
# ==========================================
# 12. CORREO ELECTRÓNICO (SMTP GMAIL)
# ==========================================
EMAIL_BACKEND = 'django.core.mail.backends.smtp.EmailBackend'
EMAIL_HOST = os.getenv('EMAIL_HOST', 'smtp.gmail.com')
EMAIL_PORT = int(os.getenv('EMAIL_PORT', '465'))
EMAIL_USE_TLS = os.getenv('EMAIL_USE_TLS', 'False').strip().lower() in {'1', 'true', 'yes'}
EMAIL_USE_SSL = os.getenv('EMAIL_USE_SSL', 'True').strip().lower() in {'1', 'true', 'yes'}
if EMAIL_USE_TLS and EMAIL_USE_SSL:
    raise ImproperlyConfigured('EMAIL_USE_TLS and EMAIL_USE_SSL cannot both be enabled.')

EMAIL_HOST_USER = (
    os.getenv('EMAIL_HOST_USER')
    or os.getenv('EMAIL_USER')
    or 'consorciojuridicobanders@gmail.com'
)
EMAIL_HOST_PASSWORD = os.getenv('EMAIL_HOST_PASSWORD') or os.getenv('EMAIL_PASS')
DEFAULT_FROM_EMAIL = os.getenv('DEFAULT_FROM_EMAIL', EMAIL_HOST_USER)
EMAIL_TIMEOUT = int(os.getenv('EMAIL_TIMEOUT', '10'))
ACCOUNT_EMAIL_SUBJECT_PREFIX = '[Banders Law] '

# ==========================================
# 13. SEGURIDAD DE RED Y SSL (PRO)
# ==========================================
if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
    SECURE_SSL_REDIRECT = os.getenv('SECURE_SSL_REDIRECT', 'True').strip().lower() in {
        '1', 'true', 'yes',
    }
    SECURE_HSTS_SECONDS = int(os.getenv('SECURE_HSTS_SECONDS', '0'))
    SECURE_HSTS_INCLUDE_SUBDOMAINS = (
        os.getenv('SECURE_HSTS_INCLUDE_SUBDOMAINS', 'False').strip().lower()
        in {'1', 'true', 'yes'}
    )
    SECURE_HSTS_PRELOAD = (
        os.getenv('SECURE_HSTS_PRELOAD', 'False').strip().lower()
        in {'1', 'true', 'yes'}
    )
    SECURE_CONTENT_TYPE_NOSNIFF = True
    CSRF_TRUSTED_ORIGINS = [
        origin.strip()
        for origin in os.getenv(
            'CSRF_TRUSTED_ORIGINS',
            'https://app.abgbanders.com,https://www.app.abgbanders.com',
        ).split(',')
        if origin.strip()
    ]

# Configuración UI
CRISPY_ALLOWED_TEMPLATE_PACKS = "bootstrap5"
CRISPY_TEMPLATE_PACK = "bootstrap5"
