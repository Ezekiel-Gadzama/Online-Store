from __future__ import annotations

import re
from pydantic import BaseModel, EmailStr, Field, field_validator
from typing import Optional, List, Dict, Any
from datetime import datetime, date
import json
from app.models import ProductType, OrderStatus


# Product Schemas
# Products are only synced from Yandex Market, not created manually
# All Yandex data is stored in yandex_full_data JSON field

class ProductBase(BaseModel):
    """Base product schema - only essential local fields"""
    name: str
    description: Optional[str] = None
    product_type: ProductType = ProductType.DIGITAL
    cost_price: float = Field(ge=0, description="Cost to buy from supplier")
    selling_price: float = Field(ge=0, description="Price on Yandex Market")
    supplier_url: Optional[str] = None
    supplier_name: Optional[str] = None
    yandex_market_id: Optional[str] = None
    yandex_market_sku: Optional[str] = None
    email_template_id: Optional[int] = None
    documentation_id: Optional[int] = None
    yandex_purchase_link: Optional[str] = None
    marketplace_purchase_links: Dict[str, str] = Field(default_factory=dict)
    usage_period: Optional[int] = None
    is_active: bool = True
    fulfillment_mode: str = "inventory"
    # All Yandex fields are stored in yandex_full_data JSON, not as individual fields


class ProductUpdate(BaseModel):
    """Update product - only local-only fields and dynamic Yandex JSON updates"""
    # Essential local-only fields (not in Yandex)
    product_type: Optional[ProductType] = None  # Override type when Yandex sync sets it incorrectly
    cost_price: Optional[float] = Field(None, ge=0)
    supplier_url: Optional[str] = None
    supplier_name: Optional[str] = None
    email_template_id: Optional[int] = None
    documentation_id: Optional[int] = None
    yandex_purchase_link: Optional[str] = None
    marketplace_purchase_links: Optional[Dict[str, str]] = None
    usage_period: Optional[int] = Field(None, ge=1, description="Usage period in days for physical products")
    is_active: Optional[bool] = None
    fulfillment_mode: Optional[str] = None
    
    # Dynamic field updates from Yandex JSON (all Yandex fields are edited here)
    yandex_field_updates: Optional[Dict[str, Any]] = None


class Product(ProductBase):
    id: int
    profit: float
    profit_percentage: float
    is_synced: bool
    yandex_full_data: Optional[Dict[str, Any]] = None  # Complete Yandex JSON data
    created_at: datetime
    updated_at: Optional[datetime] = None
    
    class Config:
        from_attributes = True


class ProductCostHistoryCreate(BaseModel):
    amount: float = Field(ge=0, description="Cost per unit")
    start_date: str  # YYYY-MM-DD
    end_date: Optional[str] = None  # YYYY-MM-DD, null = till date / ongoing


class ProductCostHistoryUpdate(BaseModel):
    amount: Optional[float] = Field(None, ge=0)
    start_date: Optional[str] = None  # YYYY-MM-DD
    end_date: Optional[str] = None  # YYYY-MM-DD, null = till date


class ProductCostHistory(BaseModel):
    id: int
    product_id: int
    amount: float
    start_date: date
    end_date: Optional[date] = None
    created_at: datetime

    class Config:
        from_attributes = True


# Email Template Schemas
class EmailTemplateBase(BaseModel):
    name: str
    body: str  # Plain text template body
    random_key: bool = True  # If True, activation key is auto-generated
    required_login: bool = False  # If True, adds "Done! the operator..." text
    activate_till_days: int = 30  # Number of days until activation code expires (for Yandex deliverDigitalGoods)


class EmailTemplateCreate(EmailTemplateBase):
    pass


class EmailTemplateUpdate(BaseModel):
    name: Optional[str] = None
    body: Optional[str] = None
    random_key: Optional[bool] = None
    required_login: Optional[bool] = None
    activate_till_days: Optional[int] = None


class EmailTemplate(EmailTemplateBase):
    id: int
    created_at: datetime
    updated_at: Optional[datetime] = None
    
    class Config:
        from_attributes = True


# Activation Key Schemas
class ActivationKeyBase(BaseModel):
    key: str
    product_id: int


class ActivationKeyCreate(ActivationKeyBase):
    pass


class ActivationKey(ActivationKeyBase):
    id: int
    is_used: bool
    used_at: Optional[datetime] = None
    order_id: Optional[int] = None
    created_at: datetime
    
    class Config:
        from_attributes = True


# Order Schemas
class OrderBase(BaseModel):
    yandex_order_id: str
    product_id: int
    customer_name: Optional[str] = None
    customer_email: Optional[EmailStr] = None
    customer_phone: Optional[str] = None
    buyer_id: Optional[str] = None  # Yandex buyer ID
    quantity: int = 1
    total_amount: float


class OrderCreate(OrderBase):
    pass


class OrderUpdate(BaseModel):
    status: Optional[OrderStatus] = None
    activation_code_sent: Optional[bool] = None
    activation_key_id: Optional[int] = None


class OrderItem(BaseModel):
    """Represents a single product/item in an order"""
    product_id: Optional[int] = None  # None if product not in database
    product_name: str
    quantity: int
    item_price: float  # Price per item
    item_total: float  # Total for this item (item_price * quantity)
    yandex_item_id: Optional[int] = None
    yandex_offer_id: Optional[str] = None
    activation_code_sent: bool = False
    activation_key_id: Optional[int] = None
    email_template_id: Optional[int] = None
    documentation_id: Optional[int] = None
    
    class Config:
        from_attributes = True

class Order(OrderBase):
    id: int
    status: OrderStatus
    yandex_status: Optional[str] = None
    yandex_order_data: Optional[Dict[str, Any]] = None
    activation_code_sent: bool
    activation_code_sent_at: Optional[datetime] = None
    activation_key_id: Optional[int] = None
    profit: float = 0.0
    product_name: Optional[str] = None  # Product name for display (first product)
    items: Optional[List[OrderItem]] = None  # All products/items in this order
    items_count: Optional[int] = None  # Number of products in this order
    delivery_type: Optional[str] = None  # "DIGITAL" or "DELIVERY" from Yandex API
    digital_goods_type: Optional[str] = None  # EMAIL, ACTIVATION_CODE, STEAM_GIFT, CHAT
    steam_link: Optional[str] = None  # STEAM_GIFT buyer friend link
    requires_market_delivered: Optional[bool] = None  # STEAM_GIFT / CHAT need PUT DELIVERED
    has_client: Optional[bool] = False  # Whether a client already exists for this order
    marketplace: Optional[str] = None
    assigned_to_user_id: Optional[int] = None
    assigned_to_name: Optional[str] = None
    has_chat: Optional[bool] = None
    greeting_retrying: bool = False
    greeting_last_error: Optional[str] = None
    next_greeting_retry_at: Optional[datetime] = None
    created_at: datetime
    updated_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    order_created_at: Optional[datetime] = None  # Actual order creation date from Yandex API
    
    class Config:
        from_attributes = True


# Dashboard Schemas
class DashboardStats(BaseModel):
    total_products: int
    active_products: int
    total_orders: int
    pending_orders: int
    processing_orders: int
    completed_orders: int
    cancelled_orders: int
    finished_orders: int
    successful_orders: int  # completed + finished
    total_revenue: float
    total_profit: float
    total_cost: float
    profit_margin: float


class TopProduct(BaseModel):
    product_id: int
    product_name: str
    total_sales: int
    total_revenue: float
    total_profit: float


class ExtraCostCreate(BaseModel):
    description: str
    amount: float
    date: str  # YYYY-MM-DD


class ExtraCostUpdate(BaseModel):
    description: Optional[str] = None
    amount: Optional[float] = None
    date: Optional[str] = None  # YYYY-MM-DD


class ExtraCost(BaseModel):
    id: int
    business_id: int
    description: str
    amount: float
    date: date
    created_at: datetime

    class Config:
        from_attributes = True


class DashboardData(BaseModel):
    stats: DashboardStats
    top_products: List[TopProduct]
    recent_orders: List[Order]
    extra_costs: List[ExtraCost] = []


# Sync Schema
class SyncRequest(BaseModel):
    force: bool = False


class SyncResult(BaseModel):
    success: bool
    products_synced: int
    products_created: int
    products_updated: int
    products_pushed: int = 0  # Number of products pushed to Yandex
    errors: List[str] = []


# App Settings Schemas
class AppSettingsBase(BaseModel):
    processing_time_min: int = Field(ge=1, description="Minimum processing time in minutes")
    processing_time_max: Optional[int] = Field(None, ge=1, description="Maximum processing time in minutes (optional)")
    maximum_wait_time_value: Optional[int] = Field(None, ge=1, description="Maximum wait time value")
    maximum_wait_time_unit: Optional[str] = Field(None, description="Unit: minutes, hours, days, weeks")
    working_hours_text: Optional[str] = None
    company_email: Optional[str] = None
    
    # Yandex Market Business API - optional overrides for .env
    yandex_api_token: Optional[str] = None
    yandex_business_id: Optional[str] = None  # Primary identifier for Business API
    yandex_campaign_id: Optional[str] = None  # Legacy support
    yandex_api_url: str = Field(default="https://api.partner.market.yandex.ru")
    
    # SMTP - required per business (no .env fallback)
    smtp_host: Optional[str] = None
    smtp_port: Optional[int] = None
    smtp_user: Optional[str] = None
    smtp_password: Optional[str] = None
    from_email: Optional[str] = None
    
    # Security
    secret_key: Optional[str] = None
    
    
    # Order Activation Settings
    auto_activation_enabled: bool = False  # If True, automatically send activation when order comes in
    
    # Client Management Settings
    auto_append_clients: bool = False  # If True, automatically append client orders when customer name matches

    # UI / Localization
    timezone: Optional[str] = None  # IANA timezone name, e.g. Europe/Moscow


class AppSettingsUpdate(BaseModel):
    processing_time_min: Optional[int] = Field(None, ge=1)
    processing_time_max: Optional[int] = Field(None, ge=1)
    maximum_wait_time_value: Optional[int] = Field(None, ge=1)
    maximum_wait_time_unit: Optional[str] = None
    working_hours_text: Optional[str] = None
    company_email: Optional[str] = None
    yandex_api_token: Optional[str] = None
    yandex_business_id: Optional[str] = None
    yandex_campaign_id: Optional[str] = None
    yandex_client_secret: Optional[str] = None
    yandex_api_url: Optional[str] = None
    smtp_host: Optional[str] = None
    smtp_port: Optional[int] = None
    smtp_password: Optional[str] = None
    from_email: Optional[str] = None
    secret_key: Optional[str] = None
    auto_activation_enabled: Optional[bool] = None
    auto_append_clients: Optional[bool] = None
    timezone: Optional[str] = None


class AppSettings(AppSettingsBase):
    id: int
    created_at: datetime
    updated_at: Optional[datetime] = None
    
    class Config:
        from_attributes = True


class YandexIntegrationInfo(BaseModel):
    """URLs and notes for Yandex Partner cabinet (digital orders, push notifications)."""
    push_notifications_url: str
    legacy_orders_webhook_url: str
    digital_orders_doc: str = "https://yandex.ru/dev/market/partner-api/doc/ru/step-by-step/digital"
    push_notifications_doc: str = "https://yandex.ru/dev/market/partner-api/doc/ru/push-notifications/index"


# Client Schemas
class ClientBase(BaseModel):
    name: str
    email: EmailStr

class ClientCreate(ClientBase):
    purchased_product_ids: Optional[List[int]] = []

class ClientUpdate(BaseModel):
    name: Optional[str] = None
    email: Optional[EmailStr] = None
    purchased_product_ids: Optional[List[int]] = None

class Client(ClientBase):
    id: int
    purchased_product_ids: List[int] = []
    product_quantities: Optional[Dict[int, int]] = {}  # Map of product_id -> quantity
    buyer_id: Optional[str] = None  # Yandex buyer ID
    order_ids: List[str] = []  # List of yandex_order_id strings
    created_at: datetime
    updated_at: Optional[datetime] = None
    
    class Config:
        from_attributes = True


# Marketing Email Template Schemas
class MarketingEmailTemplateBase(BaseModel):
    name: str
    subject: str
    body: str  # Rich text body with HTML formatting

class MarketingEmailTemplateCreate(MarketingEmailTemplateBase):
    frequency_days: Optional[int] = Field(None, ge=1, description="Frequency in days for auto-broadcast")
    auto_broadcast_enabled: bool = False
    is_default: bool = False

class MarketingEmailTemplateUpdate(BaseModel):
    name: Optional[str] = None
    subject: Optional[str] = None
    body: Optional[str] = None
    attachments: Optional[List[Dict[str, Any]]] = None  # Unified attachments: [{"url": "...", "type": "image|video|file", "name": "..."}, ...]
    frequency_days: Optional[int] = Field(None, ge=1, description="Frequency in days for auto-broadcast")
    auto_broadcast_enabled: Optional[bool] = None
    is_default: Optional[bool] = None

class MarketingEmailTemplate(MarketingEmailTemplateBase):
    id: int
    store_id: Optional[int] = None
    attachments: Optional[List[Dict[str, Any]]] = []  # Unified attachments: [{"url": "...", "type": "image|video|file", "name": "..."}, ...]
    frequency_days: Optional[int] = None
    auto_broadcast_enabled: bool = False
    is_default: bool = False
    created_at: datetime
    updated_at: Optional[datetime] = None
    
    class Config:
        from_attributes = True


# Documentation Schemas
class DocumentationBase(BaseModel):
    name: str
    description: Optional[str] = Field(None, max_length=120, description="Description with a maximum of 120 characters")
    file_url: Optional[str] = None
    link_url: Optional[str] = None
    content: Optional[str] = None  # Rich text content (HTML)
    type: str = 'file'  # 'file', 'link', or 'text'


class DocumentationCreate(DocumentationBase):
    pass


class DocumentationUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = Field(None, max_length=120, description="Description with a maximum of 120 characters")
    file_url: Optional[str] = None
    link_url: Optional[str] = None
    content: Optional[str] = None
    type: Optional[str] = None


class Documentation(DocumentationBase):
    id: int
    created_at: datetime
    updated_at: Optional[datetime] = None
    
    class Config:
        from_attributes = True


# Product Analytics Schemas
class ProductAnalytics(BaseModel):
    product_id: int
    product_name: str
    total_orders: int
    completed_orders: int
    total_revenue: float
    total_profit: float
    profit_margin: float
    average_order_value: float
    period_start: Optional[datetime] = None
    period_end: Optional[datetime] = None
    
    class Config:
        from_attributes = True


# User and Authentication Schemas
class UserBase(BaseModel):
    email: EmailStr


class UserCreate(UserBase):
    password: str = Field(..., min_length=8)


def _validate_business_username(v: str) -> str:
    """Username format: @Goal_sale - starts with @, only alphanumeric and underscore."""
    if not v or not v.strip():
        return v
    v = v.strip()
    if not re.match(r"^@[a-zA-Z0-9_]+$", v):
        raise ValueError("Business username must start with @ and contain only letters, numbers, and underscores (e.g. @Goal_sale)")
    if len(v) < 2:
        raise ValueError("Business username must have at least one character after @")
    return v


class UserSignup(UserCreate):
    business_name: Optional[str] = None  # Display name for the business (first user = admin)
    business_username: Optional[str] = None  # Login identifier e.g. @Goal_sale

    @field_validator("business_username", mode="before")
    @classmethod
    def validate_business_username(cls, v):
        if v is None or (isinstance(v, str) and not v.strip()):
            return None
        return _validate_business_username(str(v).strip())


class UserLogin(BaseModel):
    """Login with business email or username (required) + staff/admin email + password."""
    business_identifier: str  # Admin email OR business username (e.g. @Goal_sale) - identifies the business
    email: str  # Staff email (or same as business_identifier for owner - can be username)
    password: str
    remember_me: bool = False


class ChangePassword(BaseModel):
    """Change password when logged in - no business email needed."""
    previous_password: str
    new_password: str = Field(..., min_length=8)


class PasswordResetRequest(BaseModel):
    identifier: str  # Admin email OR business username (e.g. @Goal_sale)


class PasswordReset(BaseModel):
    token: str
    new_password: str = Field(..., min_length=8)


class PasswordResetWithPrevious(BaseModel):
    """Staff reset password using business email/username, staff email, and previous password."""
    business_identifier: str  # Admin email OR business username (e.g. @Goal_sale)
    staff_email: EmailStr
    previous_password: str
    new_password: str = Field(..., min_length=8)


class UserPermissions(BaseModel):
    view_staff: bool = False
    view_settings: bool = False
    client_right: bool = False  # Includes: delete_client, edit_client, subtract_client_order, add_client (from clients page)
    view_marketing_emails: bool = False
    dashboard_right: bool = False  # Includes: view revenue, profit margin, top products charts, revenue/profit in top selling products
    view_product_prices: bool = True  # Default: True
    create_store: bool = False
    delete_store: bool = False


class StoreMarketAccess(BaseModel):
    all_stores: bool = False
    stores: Dict[str, List[str]] = Field(default_factory=dict)


class OwnerRestrictions(BaseModel):
    permissions: Dict[str, bool] = Field(default_factory=dict)
    store_market_access: bool = False
    password_change: bool = False


class StaffCreate(BaseModel):
    email: EmailStr
    name: Optional[str] = None  # Display name for staff (optional)
    password: Optional[str] = Field(None, min_length=8)  # Optional. If set, staff uses this to login or reset at /reset-password
    store_market_access: Optional[StoreMarketAccess] = None
    is_business_admin: bool = True
    business_admin_all_stores: bool = False

    @field_validator("password", mode="before")
    @classmethod
    def empty_to_none(cls, v):
        if v == "" or v is None:
            return None
        return v


class StaffCreateResponse(BaseModel):
    """Response when creating a staff member. User is always returned; invitation_email_sent is False if SMTP failed."""
    user: User
    invitation_email_sent: bool


class UserUpdate(BaseModel):
    permissions: Optional[UserPermissions] = None
    is_active: Optional[bool] = None
    name: Optional[str] = None  # Display name for staff (optional)
    new_password: Optional[str] = Field(None, min_length=8)  # Admin can set staff password directly
    store_market_access: Optional[StoreMarketAccess] = None
    apply_permissions_to_all_stores: bool = False
    permissions_store_id: Optional[int] = None
    is_business_admin: Optional[bool] = None
    business_admin_all_stores: Optional[bool] = None
    owner_restrictions: Optional[OwnerRestrictions] = None

    @field_validator("new_password", mode="before")
    @classmethod
    def empty_to_none(cls, v):
        if v == "" or v is None:
            return None
        return v


class UserProfileUpdate(BaseModel):
    name: Optional[str] = None
    timezone: Optional[str] = None
    store_ui_preferences: Optional[Dict[str, Any]] = None


class User(UserBase):
    id: int
    is_admin: bool
    is_business_admin: bool = False
    business_admin_all_stores: bool = True
    owner_restrictions: Optional[OwnerRestrictions] = None
    created_by_id: Optional[int] = None
    permissions: UserPermissions
    is_active: bool
    name: Optional[str] = None  # Staff display name (optional)
    business_name: Optional[str] = None  # Business display name (admin's business or staff's business)
    business_username: Optional[str] = None  # Admin login identifier e.g. @Goal_sale
    timezone: Optional[str] = None
    store_market_access: Optional[Dict[str, Any]] = None
    store_permissions: Optional[Dict[str, Any]] = None
    store_ui_preferences: Optional[Dict[str, Any]] = None
    created_at: datetime
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class StoreAccessOption(BaseModel):
    store_id: int
    store_name: str
    marketplaces: List[Dict[str, str]]


class BusinessAccountUpdate(BaseModel):
    """Update business admin email, password, business name, and/or business username. Used by staff with view_staff or admin."""
    new_email: Optional[EmailStr] = None
    new_password: Optional[str] = Field(None, min_length=8)
    name: Optional[str] = None
    business_name: Optional[str] = None
    new_business_username: Optional[str] = None

    @field_validator("new_password", mode="before")
    @classmethod
    def empty_to_none(cls, v):
        if v == "" or v is None:
            return None
        return v

    @field_validator("new_business_username", mode="before")
    @classmethod
    def validate_business_username(cls, v):
        if v is None or (isinstance(v, str) and not v.strip()):
            return None
        return _validate_business_username(str(v).strip())


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: User


_types_ns = {
    "Optional": Optional,
    "List": List,
    "Dict": Dict,
    "Any": Any,
    "User": User,
    "UserPermissions": UserPermissions,
    "StoreMarketAccess": StoreMarketAccess,
}
StaffCreate.model_rebuild(_types_namespace=_types_ns)
UserUpdate.model_rebuild(_types_namespace=_types_ns)
StaffCreateResponse.model_rebuild(_types_namespace=_types_ns)
Token.model_rebuild(_types_namespace=_types_ns)
