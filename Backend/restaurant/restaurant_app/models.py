import re
import secrets
import uuid
from django.db import IntegrityError, transaction
from decimal import Decimal
from django.utils import timezone
from django.db import models
from django.contrib.auth.models import User 
from django.db import models
from django.db.models import Q


# value of Cart.weight / Transaction.weight for a line bought by the piece
PIECE = "piece"


class FieldMarketingForm(models.Model):
    GENDER_CHOICES = [
        ('Male', 'Male'),
        ('Female', 'Female'),
        ('Other', 'Other'),
    ]

    QUALIFICATION_CHOICES = [
        ('10th', '10th'),
        ('12th', '12th'),
        ('Graduate', 'Graduate'),
        ('Postgraduate', 'Postgraduate'),
    ]

    WORK_HOUR_CHOICES = [
        ('2 Hours', '2 Hours'),
        ('4 Hours', '4 Hours'),
        ('6 Hours', '6 Hours'),
        ('Full-time', 'Full-time'),
        ('Flexible', 'Flexible'),
    ]

    SALARY_PREFERENCE_CHOICES = [
        ('Salary-Based', 'Salary-Based'),
        ('Commission-Based', 'Commission-Based'),
        ('Open to Both', 'Open to Both'),
    ]   
    ROLE_CHOICES = [
        ('Field Agent', 'Field Agent'),
        ('Delivery Partner', 'Delivery Partner'),
        ('Cook', 'Cook'),
    ]   

    full_name = models.CharField(max_length=100)
    dob = models.DateField()
    gender = models.CharField(max_length=10, choices=GENDER_CHOICES)
    mobile_number = models.CharField(max_length=15)
    email = models.EmailField(blank=True, null=True)
    city_area = models.CharField(max_length=100)
    languages_spoken = models.JSONField(default=list)
    qualification = models.CharField(max_length=20, choices=QUALIFICATION_CHOICES)
    owns_vehicle = models.BooleanField()
    has_field_experience = models.BooleanField()
    preferred_work_location = models.CharField(max_length=100, blank=True, null=True)
    daily_commitment = models.CharField(max_length=20, choices=WORK_HOUR_CHOICES)
    willing_for_fieldwork = models.BooleanField()
    salary_preference = models.CharField(max_length=30, choices=SALARY_PREFERENCE_CHOICES)
    role = models.CharField(max_length=50, choices=ROLE_CHOICES,default='Field Agent')

    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.full_name

class UserProfile(models.Model):
    ROLE_CHOICES = [
        ('admin', 'Admin'),
        ('maker', 'Maker'),
        ('delivery', 'Delivery'),
        ('agent', 'Agent'),
        ('user', 'User'),
    ]
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default='user')
    phone = models.CharField(max_length=15, blank=True, null=True)  # Add this line
    google_id = models.CharField(max_length=64, unique=True, blank=True, null=True)
    # agents only: % of what customers pay for the items on orders placed with
    # the agent's coupons. Each order keeps the rate it was placed at.
    commission_percent = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    # agents only: % of what a customer the agent registered pays for the
    # items, on orders placed after the registration (matched by the
    # customer's email or mobile number)
    registration_commission_percent = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    # how many days after a registration its orders still earn commission;
    # empty means no limit
    registration_commission_days = models.PositiveIntegerField(blank=True, null=True)
    # staff only: stores whose orders this person sees and works on.
    # An admin with none ticked sees every store.
    stores = models.ManyToManyField("StoreLocation", blank=True, related_name="staff")
    picture = models.URLField(max_length=500, blank=True, null=True)

    # customers: their own code to share, and who referred them (if anyone).
    # The code is made the first time it is needed.
    referral_code = models.CharField(max_length=12, unique=True, null=True, blank=True)
    referred_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name="referrals"
    )
    referred_at = models.DateTimeField(null=True, blank=True)

    # delivery people: what they earn for each order they deliver, either a
    # flat amount or a % of the order's total. Each order keeps what it paid.
    DELIVERY_PAY_CHOICES = [
        ("flat", "Flat amount per order"),
        ("percent", "% of the order total"),
    ]
    delivery_pay_type = models.CharField(max_length=10, choices=DELIVERY_PAY_CHOICES, default="flat")
    delivery_pay_value = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    # delivery people: where their phone last was, sent from the delivery
    # dashboard while it is open. New orders go to the nearest one.
    last_latitude = models.FloatField(null=True, blank=True)
    last_longitude = models.FloatField(null=True, blank=True)
    location_updated_at = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    REFERRAL_CODE_CHARS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O or 1/I

    def ensure_referral_code(self):
        """This customer's referral code, made (and saved) on first use."""
        if self.referral_code:
            return self.referral_code
        for _ in range(10):
            code = "VM" + "".join(secrets.choice(self.REFERRAL_CODE_CHARS) for _ in range(6))
            if not UserProfile.objects.filter(referral_code=code).exists():
                self.referral_code = code
                try:
                    with transaction.atomic():
                        self.save(update_fields=["referral_code"])
                    return code
                except IntegrityError:
                    self.referral_code = None
        raise RuntimeError("Could not make a unique referral code")

    def __str__(self):
        return f"{self.user} - {self.role}"


# roles of people who work for the shop; everyone else is a customer
STAFF_ACCOUNT_ROLES = ("admin", "maker", "delivery", "agent")


class StaffUser(User):
    """Admin, maker, delivery and agent accounts. Same login table as
    customers, shown and created separately in the admin."""

    class Meta:
        proxy = True
        verbose_name = "Staff user"
        verbose_name_plural = "Staff users"


class Customer(User):
    """People who shop on the site."""

    class Meta:
        proxy = True
        verbose_name = "Customer"
        verbose_name_plural = "Customers"

class Category(models.Model):
    name = models.CharField(max_length=100)
    description = models.TextField(blank=True, null=True)
    image = models.ImageField(upload_to='categories/', blank=True, null=True)
    is_hidden = models.BooleanField(
        default=False,
        help_text="Hide this category and all its items from the website."
    )

    def __str__(self):
        return self.name

class Item(models.Model):
    category = models.ForeignKey(Category, related_name="items", on_delete=models.CASCADE ,default=1)
    name = models.CharField(max_length=100)
    description = models.TextField(blank=True, null=True)
    price = models.DecimalField(max_digits=8, decimal_places=2)
    discounted_price = models.DecimalField(max_digits=8, decimal_places=2,blank=True,null=True)
    image = models.ImageField(upload_to='items/', blank=True, null=True)
    available = models.BooleanField(default=True)
    is_hidden = models.BooleanField(
        default=False,
        help_text="Hide this item from the website (unlike 'available', which shows it as out of stock)."
    )
    bestseller = models.BooleanField(default=False)
    sort_order = models.PositiveIntegerField(
        blank=True,
        null=True,
        db_index=True,
        help_text="Display position across all items (1 shows first). Leave empty to show after the numbered items."
    )
    veg = models.BooleanField(default=False)
    shelf_life = models.IntegerField(default=10)
    delivery_time = models.IntegerField(default=1)
    gst = models.IntegerField(blank=True, null=True)
    cgst = models.IntegerField(blank=True, null=True)
    price_half = models.DecimalField(max_digits=8, decimal_places=2,blank=True,null=True)
    discounted_price_half = models.DecimalField(max_digits=8, decimal_places=2,blank=True,null=True)
    price_quarter = models.DecimalField(max_digits=8, decimal_places=2,blank=True,null=True)
    discounted_price_quarter = models.DecimalField(max_digits=8, decimal_places=2,blank=True,null=True)
    # Selling by the piece: the item page offers it only when BOTH are filled
    piece_weight = models.PositiveIntegerField(
        blank=True,
        null=True,
        help_text="Weight of one piece in grams. Fill this and the piece price to sell this item by the piece."
    )
    piece_price = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        blank=True,
        null=True,
        help_text="Price of one piece."
    )

    @property
    def sold_by_piece(self):
        return bool(self.piece_weight and self.piece_price)

    def __str__(self):
        return self.name


class ItemImage(models.Model):
    """An extra photo for an item. The item's main image shows first, then these."""
    item = models.ForeignKey(Item, on_delete=models.CASCADE, related_name="extra_images")
    image = models.ImageField(upload_to="items/")
    sort_order = models.PositiveIntegerField(default=0, help_text="Lower numbers show first.")

    class Meta:
        ordering = ["sort_order", "id"]

    def __str__(self):
        return f"Photo for {self.item}"

    
class Coupon(models.Model):
    DISCOUNT_CHOICES = [
        ("percent", "Percent"),
        ("fixed", "Fixed Amount"),
        ("bogo", "Buy X Get Y Free"),
    ]
    APPLY_ON_CHOICES = [
        ("order", "Entire Order"),
        ("category", "Category"),
        ("item", "Item"),
    ]
    code = models.CharField(max_length=50, unique=True)
    ORDER_TYPE_CHOICES = [
        ("online", "Online"),
        ("offline", "Offline"),
    ]
    # online coupons work at website checkout, offline ones only on the
    # offline (in person) order page
    order_type = models.CharField(
        max_length=10,
        choices=ORDER_TYPE_CHOICES,
        default="online",
        db_index=True,
    )
    # agent who gets commission on orders placed with this coupon
    agent = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="agent_coupons",
        limit_choices_to={"userprofile__role": "agent"},
    )
    discount_type = models.CharField(
        max_length=10,
        choices=DISCOUNT_CHOICES,
        default="percent"
    )
    discount_value = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    # Buy X Get Y Free: in every group of buy + get units the cheapest
    # get units are free, so the customer pays for the costliest ones
    buy_quantity = models.PositiveIntegerField(
        default=1
    )
    get_quantity = models.PositiveIntegerField(
        default=1
    )
    DELIVERY_RULE_CHOICES = [
        ("normal", "Normal"),
        ("free", "Always free"),
        ("charged", "Always charged"),
    ]
    # how the coupon treats the delivery charge; "free" can be used alone
    # (discount_value 0) or together with a discount
    delivery_rule = models.CharField(
        max_length=10,
        choices=DELIVERY_RULE_CHOICES,
        default="normal",
        verbose_name="Delivery",
    )

    @property
    def free_delivery(self):
        return self.delivery_rule == "free"

    @property
    def charge_delivery(self):
        return self.delivery_rule == "charged"
    PAYMENT_MODE_CHOICES = [
        ("any", "Any payment method"),
        ("online", "Online payment only"),
        ("cod", "Cash on delivery only"),
    ]
    payment_mode = models.CharField(
        max_length=10,
        choices=PAYMENT_MODE_CHOICES,
        default="any"
    )
    min_order_value = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=0
    )
    max_discount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True
    )
    valid_from = models.DateTimeField()
    valid_to = models.DateTimeField()
    is_active = models.BooleanField(default=True)
    is_new_customer_only = models.BooleanField(default=False)
    apply_on = models.CharField(
        max_length=20,
        choices=APPLY_ON_CHOICES,
        default="order"
    )
    categories = models.ManyToManyField(
        Category,
        blank=True,
        related_name="coupons"
    )
    items = models.ManyToManyField(
        Item,
        blank=True,
        related_name="coupons"
    )
    PRICE_TYPE_CHOICES = [
        ("current", "Current Price"),
        ("mrp", "MRP"),
    ]

    price_basis = models.CharField(
        max_length=10,
        choices=PRICE_TYPE_CHOICES,
        default="current",
    )
    
    WEIGHT_CHOICES = [
        ("250", "250 g"),
        ("500", "500 g"),
        ("1000", "1 kg"),
        (PIECE, "By piece"),
    ]
    # comma separated values from WEIGHT_CHOICES; empty means every weight
    weights = models.CharField(
        max_length=50,
        blank=True,
        default=""
    )

    def clean(self):
        from django.core.exceptions import ValidationError
        if self.discount_type == "bogo" and (not self.buy_quantity or not self.get_quantity):
            raise ValidationError("Buy and get quantities must be at least 1 for a Buy X Get Y Free coupon.")

    def allowed_weights(self):
        return {w for w in self.weights.split(",") if w}

    def allows_payment(self, payment_mode):
        """payment_mode as checkout sends it: "UPI" (online) or "CASH"."""
        if self.payment_mode == "online":
            return payment_mode in ("UPI", "ONLINE", "CARD", "WALLET")
        if self.payment_mode == "cod":
            return payment_mode == "CASH"
        return True

    def payment_mode_message(self):
        return {
            "online": f"Coupon {self.code} is valid only for online payment",
            "cod": f"Coupon {self.code} is valid only for cash on delivery",
        }.get(self.payment_mode, "")

    def is_valid(self):
        now = timezone.now()
        return (
            self.is_active and
            self.valid_from <= now <= self.valid_to
        )
    def __str__(self):
        return self.code

class OTP(models.Model):
    phone = models.CharField(max_length=15, unique=True)
    otp = models.CharField(max_length=6)
    created_at = models.DateTimeField(auto_now_add=True)
    is_verified = models.BooleanField(default=False)

    def __str__(self):
        return f"{self.phone} - {self.otp}"
    
class Cart(models.Model):
    session_key = models.CharField(max_length=40, db_index=True)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='cart_items',null=True, blank=True)
    item = models.ForeignKey('Item', on_delete=models.CASCADE)
    quantity = models.PositiveIntegerField(default=2)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    weight = models.CharField(max_length=50, blank=True, null=True)
    # class Meta:
    #     unique_together = ('session_key', 'item')
    class Meta:
        ordering = ['-created_at']  

    def __str__(self):
        return f"{self.user} - {self.created_at} x {self.item.name} ({self.weight})"
    
    @property
    def total_price(self):
        item = self.item
        qty = self.quantity

        # bought by the piece: quantity is the number of pieces
        if self.weight == PIECE:
            if not item.piece_price:
                return Decimal("0.00")
            return Decimal(item.piece_price) * qty

        try:
            weight = int(self.weight)
        except (TypeError, ValueError):
            weight = 1000  # fallback to 1kg

        if weight == 250:
            unit_price = item.discounted_price_quarter or item.price_quarter
        elif weight == 500:
            unit_price = item.discounted_price_half or item.price_half
        else:
            unit_price = item.discounted_price or item.price

        if unit_price is None:
            return Decimal("0.00")

        return Decimal(unit_price) * qty



class Order(models.Model):
    total_price = models.DecimalField(max_digits=10, decimal_places=2)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Order #{self.id}"

class OrderItem(models.Model):
    order = models.ForeignKey(Order, related_name='order_items', on_delete=models.CASCADE)
    item = models.ForeignKey(Item, on_delete=models.CASCADE)
    quantity = models.PositiveIntegerField()
    price = models.DecimalField(max_digits=10, decimal_places=2)

    def __str__(self):
        return f"{self.quantity} x {self.item.name} in Order #{self.order.id}"

class Banner(models.Model):
    image = models.ImageField(upload_to='banners/')
    category = models.ForeignKey(Category, on_delete=models.SET_NULL, null=True, blank=True)
    item = models.ForeignKey(Item, on_delete=models.SET_NULL, null=True, blank=True)

    def __str__(self):
        return f"Banner #{self.id}"
    
class Address(models.Model):
    session_key = models.CharField(max_length=40, db_index=True)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='addresses', null=True, blank=True)
    name = models.CharField(max_length=100)
    address1 = models.TextField()
    address2 = models.TextField(blank=True, null=True)
    phone_number = models.CharField(max_length=15)
    longitude = models.FloatField(blank=True, null=True)
    latitude = models.FloatField(blank=True, null=True)

    def __str__(self):
        return f"{self.name} - {self.user}"

def generate_tracking_token():
    return uuid.uuid4().hex


class Invoice(models.Model):
    PAYMENT_CHOICES = [
        ('CASH', 'Cash'),
        ('CARD', 'Card'),
        ('UPI', 'UPI'),
        ('ONLINE', 'Online'),
        # the whole order was paid from the customer's wallet
        ('WALLET', 'Wallet'),
    ]

    STATUS_CHOICES = [
        ('ORDERED', 'Ordered'),
        ('IN_PROGRESS', 'In Progress'),
        ('SHIPPING', 'Shipping'),
        ('OUT_FOR_DELIVERY', 'Out for Delivery'),
        ('DELIVERED', 'Delivered'),
        ("CANCELLED", "Cancelled"),
    ]

    ORDER_TYPE_CHOICES = [
        ("online", "Online"),
        ("offline", "Offline"),
    ]

    order_date = models.DateTimeField(auto_now_add=True)
    # online: placed on the website; offline: taken in person on the offline order page
    order_type = models.CharField(max_length=10, choices=ORDER_TYPE_CHOICES, default="online", db_index=True)
    payment_mode = models.CharField(max_length=20, choices=PAYMENT_CHOICES)
    delivery_time = models.IntegerField()
    # day the customer gets the order: the fastest possible day, or a later
    # day they picked at checkout (is_scheduled). Empty on older orders.
    delivery_date = models.DateField(null=True, blank=True)
    is_scheduled = models.BooleanField(default=False)
    session_key = models.CharField(max_length=40, db_index=True)
    user = models.ForeignKey(User, on_delete=models.CASCADE, null=True, blank=True)

    address = models.ForeignKey(
        Address,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="invoices"
    )
    
    coupon = models.ForeignKey(
        Coupon,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="invoices"
    )
    # store the order is prepared at and picked up from
    store = models.ForeignKey(
        "StoreLocation",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="invoices"
    )

    net_amount = models.DecimalField(max_digits=10, decimal_places=2)
    cgst = models.DecimalField(max_digits=6, decimal_places=2, blank=True, null=True)
    sgst = models.DecimalField(max_digits=6, decimal_places=2, blank=True, null=True)
    discount = models.DecimalField(max_digits=6, decimal_places=2, blank=True, null=True)
    # delivery charge paid, as at checkout. Empty on orders placed before it
    # was saved; those also have the coupon spread into their line prices.
    delivery_charge = models.DecimalField(max_digits=8, decimal_places=2, blank=True, null=True)
    # price breakdown as at checkout (empty on older orders):
    # items_mrp_total - item_discount = items_total
    # items_total - discount (coupon) + delivery_charge + packing_charge = net_amount
    items_mrp_total = models.DecimalField(max_digits=10, decimal_places=2, blank=True, null=True,
                                          help_text="Items at their actual price (MRP).")
    item_discount = models.DecimalField(max_digits=10, decimal_places=2, blank=True, null=True,
                                        help_text="Saved through the items' own offer prices.")
    items_total = models.DecimalField(max_digits=10, decimal_places=2, blank=True, null=True,
                                      help_text="Items at their selling price, before the coupon.")
    packing_charge = models.DecimalField(max_digits=8, decimal_places=2, blank=True, null=True)
    # copied from the coupon so the order keeps them if the coupon is changed later
    coupon_code = models.CharField(max_length=50, blank=True, default="")
    coupon_type = models.CharField(max_length=10, blank=True, default="")
    # agent commission, when the order used an agent's coupon. Worked out on
    # what was paid for the items (items_total - coupon discount), without
    # delivery and packing, at the agent's rate when the order was placed.
    agent = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="agent_orders",
    )
    agent_commission_percent = models.DecimalField(max_digits=5, decimal_places=2, blank=True, null=True)
    agent_commission_base = models.DecimalField(max_digits=10, decimal_places=2, blank=True, null=True)
    agent_commission = models.DecimalField(max_digits=10, decimal_places=2, blank=True, null=True)
    # registration commission: the agent who registered this customer (found
    # by email or mobile), at their registration rate when the order was
    # placed. When the same agent also gets coupon commission on the order,
    # only the higher of the two is paid; the other is saved as 0.
    registration_agent = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="registration_orders",
    )
    registration_entry = models.ForeignKey(
        "AgentCustomerEntry",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="orders",
    )
    registration_commission_percent = models.DecimalField(max_digits=5, decimal_places=2, blank=True, null=True)
    registration_commission_base = models.DecimalField(max_digits=10, decimal_places=2, blank=True, null=True)
    registration_commission = models.DecimalField(max_digits=10, decimal_places=2, blank=True, null=True)

    # order number shown to customers and staff, e.g. VM2610240007: VM, the
    # order date (YYMMDD) and the order's number within that day
    order_number = models.CharField(max_length=20, unique=True, null=True, blank=True, editable=False)

    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='ORDERED')
    # when the order was marked Delivered; set automatically on save. Empty on
    # orders delivered before this was recorded.
    delivered_at = models.DateTimeField(null=True, blank=True, editable=False)
    # proof of delivery, sent from the dashboard when the order is closed:
    # photos at the door (DeliveryPhoto), who delivered it and where their phone was
    delivered_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name="deliveries"
    )
    # delivery person the order is given to; only they (and admins) see it on
    # the delivery dashboard. Set automatically when the store has a single
    # delivery person, otherwise chosen by an admin.
    assigned_to = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assigned_orders",
        limit_choices_to={"userprofile__role": "delivery"},
    )
    # what the delivery person earned for this order, worked out when it was
    # delivered at their pay rate then (flat amount or % of net_amount)
    delivery_pay = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    # delivery person the pay is for: who delivered it, or the assigned
    # delivery person when an admin closed the order for them
    delivery_paid_to = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name="paid_deliveries"
    )
    delivery_pay_type = models.CharField(max_length=10, blank=True, default="")
    delivery_pay_rate = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    # part of net_amount paid from the customer's wallet (referral money,
    # gift vouchers). The rest is paid online or in cash.
    wallet_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    # money-off referral rewards claimed on this order (the WalletEntry rows
    # are linked through claimed_rewards). Taken off like a payment.
    reward_discount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    delivered_latitude = models.FloatField(null=True, blank=True)
    delivered_longitude = models.FloatField(null=True, blank=True)
    delivered_location_accuracy = models.FloatField(
        null=True, blank=True, help_text="How precise the phone's location was, in metres."
    )
    # secret part of the tracking link: order numbers are easy to guess, this is not
    tracking_token = models.CharField(max_length=32, null=True, unique=True, editable=False, default=generate_tracking_token)

    # Razorpay ids of the online payment; needed to refund a cancelled order
    razorpay_order_id = models.CharField(max_length=100, blank=True, null=True)
    razorpay_payment_id = models.CharField(max_length=100, blank=True, null=True, unique=True)

    REFUND_STATUS_CHOICES = [
        ('PENDING', 'Pending'),
        ('PROCESSED', 'Processed'),
        ('FAILED', 'Failed'),
    ]
    refund_id = models.CharField(max_length=100, blank=True, null=True)
    refund_status = models.CharField(max_length=20, choices=REFUND_STATUS_CHOICES, blank=True, null=True)
    refund_amount = models.DecimalField(max_digits=10, decimal_places=2, blank=True, null=True)

    @property
    def can_cancel(self):
        """Orders can be cancelled until they ship. Online orders also need the
        Razorpay payment id, otherwise there is nothing to refund against."""
        if self.status not in ('ORDERED', 'IN_PROGRESS'):
            return False
        if self.payment_mode in ('CASH', 'WALLET'):
            return True
        return self.payment_mode == 'UPI' and bool(self.razorpay_payment_id)

    @property
    def amount_due(self):
        """What is still to be paid (online or in cash) after the wallet part."""
        paid = (self.wallet_amount or Decimal("0")) + (self.reward_discount or Decimal("0"))
        return max((self.net_amount or Decimal("0")) - paid, Decimal("0"))

    ORDER_NUMBER_PREFIX = "VM"

    @classmethod
    def next_order_number(cls, day=None):
        """A random order number such as VM7F3A9C21B4: VM and 10 hex digits.
        Unlike a date and a running count it tells nothing about the order or
        how many orders there are, and cannot be guessed from another one.
        (`day` is no longer used; kept so older callers still work.)"""
        while True:
            number = f"{cls.ORDER_NUMBER_PREFIX}{secrets.token_hex(5).upper()}"
            if not cls.objects.filter(order_number=number).exists():
                return number

    def save(self, *args, **kwargs):
        # stamp the delivery time the first time the order is marked Delivered
        # (from the dashboards, the admin or anywhere else); clear it if the
        # status is moved back, together with the delivery person's pay
        newly_delivered = False
        if self.status == "DELIVERED":
            if self.delivered_at is None:
                self.delivered_at = timezone.now()
                newly_delivered = True
        else:
            self.delivered_at = None
            self.delivery_pay = None
            self.delivery_paid_to = None
        if kwargs.get("update_fields") is not None:
            kwargs["update_fields"] = set(kwargs["update_fields"]) | {"delivered_at", "delivery_pay", "delivery_paid_to"}

        if self.order_number:
            super().save(*args, **kwargs)
            self._after_save(newly_delivered)
            return
        self._save_with_new_number(*args, **kwargs)
        self._after_save(newly_delivered)

    def _after_save(self, newly_delivered):
        # delivery pay and the referral reward when the order is delivered;
        # wallet money and claimed rewards go back when it is cancelled
        from .utils import rewards
        if newly_delivered:
            rewards.on_order_delivered(self)
        if self.status == "CANCELLED":
            rewards.on_order_cancelled(self)

    def _save_with_new_number(self, *args, **kwargs):
        # two orders placed at the same moment can pick the same number;
        # the unique constraint stops the second, which then takes the next
        for attempt in range(5):
            self.order_number = self.next_order_number()
            try:
                with transaction.atomic():
                    return super().save(*args, **kwargs)
            except IntegrityError:
                self.order_number = None
                if attempt == 4:
                    raise

    def __str__(self):
        return self.order_number or f"Invoice #{self.id}"
    
class Transaction(models.Model):
    session_key = models.CharField(max_length=40, db_index=True)
    user = models.ForeignKey(User, on_delete=models.CASCADE,null=True, blank=True)
    item = models.ForeignKey(Item, on_delete=models.CASCADE)
    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name='transactions')
    store = models.ForeignKey("StoreLocation", on_delete=models.SET_NULL, null=True, blank=True, related_name="transactions")
    item_amount = models.DecimalField(max_digits=10, decimal_places=2)
    quantity = models.PositiveIntegerField()
    weight = models.CharField(max_length=50)
    discounted = models.DecimalField(max_digits=6, decimal_places=2)
    # price breakdown of this line as at checkout (empty on older orders)
    mrp_price = models.DecimalField(max_digits=10, decimal_places=2, blank=True, null=True,
                                    help_text="Actual price (MRP) of one unit.")
    coupon_discount = models.DecimalField(max_digits=10, decimal_places=2, blank=True, null=True,
                                          help_text="Part of the order's coupon taken off this line.")
    free_quantity = models.PositiveIntegerField(default=0,
                                                help_text="Units given free by a Buy X Get Y Free coupon.")
    final_amount = models.DecimalField(max_digits=10, decimal_places=2, blank=True, null=True,
                                       help_text="What was paid for this line: item_amount x quantity - coupon_discount.")
    # a free pack the customer claimed from their wallet (referral reward)
    is_reward = models.BooleanField(default=False)

    def __str__(self):
        return f"{self.quantity} x {self.item.name} for Invoice #{self.invoice.id}"
    
class Rating(models.Model):
    item = models.ForeignKey('Item', on_delete=models.CASCADE)
    transaction = models.ForeignKey('Transaction', on_delete=models.SET_NULL, null=True, blank=True)
    user = models.ForeignKey(User, on_delete=models.CASCADE,null=True, blank=True)
    rating = models.PositiveSmallIntegerField()  # typically 1 to 5
    comment = models.TextField(blank=True, null=True)
    category = models.ForeignKey('Category', on_delete=models.SET_NULL, null=True, blank=True)
    date_time = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.rating}★ by {self.user} on {self.item.name}"


class AgentCustomerEntry(models.Model):
    agent = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, default=1)

    customer_name = models.CharField(max_length=200)
    customer_phone = models.CharField(max_length=15)
    # the customer's orders are found by this email or the phone number
    customer_email = models.EmailField(blank=True, default="")
    area = models.CharField(max_length=200)
    pincode = models.CharField(max_length=10)
    notes = models.TextField(blank=True, null=True)

    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.customer_name} ({self.customer_phone})"
    

class OfflineOrder(models.Model):

    customer_name = models.CharField(max_length=200)
    phone = models.CharField(max_length=20)

    coupon = models.CharField(max_length=50, blank=True, null=True)
    discount = models.DecimalField(max_digits=10, decimal_places=2, default=0)

    total_amount = models.DecimalField(max_digits=10, decimal_places=2)
    final_amount = models.DecimalField(max_digits=10, decimal_places=2)

    # the invoice made for this order (order_type "offline")
    invoice = models.OneToOneField(
        "Invoice",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="offline_order",
    )

    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Order {self.id} - {self.customer_name}"


class OfflineOrderItem(models.Model):

    order = models.ForeignKey(
        OfflineOrder,
        related_name="items",
        on_delete=models.CASCADE
    )

    item = models.ForeignKey(Item, on_delete=models.SET_NULL, null=True)

    name = models.CharField(max_length=200)

    weight = models.CharField(max_length=50)

    price = models.DecimalField(max_digits=10, decimal_places=2)

    def __str__(self):
        return f"{self.name} - {self.weight}"


class Review(models.Model):
    item = models.ForeignKey("Item", on_delete=models.CASCADE, related_name="reviews")
    user = models.ForeignKey(User, on_delete=models.CASCADE, null=True, blank=True)
    invoice = models.ForeignKey("Invoice", on_delete=models.CASCADE,default=1)  
    session_key = models.CharField(max_length=40, null=True, blank=True)

    rating = models.IntegerField()  # 1 to 5
    review = models.TextField(blank=True, null=True)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["item", "user"],
                condition=Q(user__isnull=False),
                name="unique_user_review"
            ),
            models.UniqueConstraint(
                fields=["item", "session_key"],
                condition=Q(session_key__isnull=False),
                name="unique_session_review"
            )
        ]

    def __str__(self):
        return f"{self.item.name} - {self.rating}"


class DeliveryPhoto(models.Model):
    """A photo the delivery person took when handing over an order. The
    customer sees these on their order page; staff see them on the dashboard."""
    MAX_PER_ORDER = 5

    invoice = models.ForeignKey("Invoice", on_delete=models.CASCADE, related_name="delivery_photos")
    image = models.ImageField(upload_to="delivery_proofs/%Y/%m/")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return f"Delivery photo for {self.invoice}"


class ReviewImage(models.Model):
    """A photo a customer added to their review (up to 3 per review)."""
    MAX_PER_REVIEW = 3

    review = models.ForeignKey(Review, on_delete=models.CASCADE, related_name="images")
    image = models.ImageField(upload_to="reviews/")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return f"Photo for {self.review}"
    
class MobileNumber(models.Model):
    mobile = models.CharField(max_length=16, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.mobile
    
class DeliveryFeeConfig(models.Model):
    free_delivery_above = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=499
    )
    schedule_days_ahead = models.PositiveIntegerField(
        default=30,
        help_text="How many days after the fastest delivery date customers can schedule a delivery for."
    )

    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Delivery Fee Configuration"
        verbose_name_plural = "Delivery Fee Configuration"

    def __str__(self):
        return f"Free Delivery Above Rs.{self.free_delivery_above}"

class StoreLocation(models.Model):
    """A store orders are sent from. Each order goes from the active store
    nearest to the delivery address (by road), within that store's radius."""
    name = models.CharField(max_length=100, default="Village Mitai")
    address = models.TextField(blank=True)
    latitude = models.FloatField()
    longitude = models.FloatField()
    max_delivery_km = models.DecimalField(
        max_digits=6,
        decimal_places=2,
        default=40,
        help_text="Addresses further than this from the store cannot be delivered to."
    )
    is_active = models.BooleanField(
        default=True,
        help_text="Inactive stores get no new orders."
    )
    order_emails = models.TextField(
        blank=True,
        default="",
        help_text="Emails that get this store's new orders, separated by commas. "
                  "The Notification emails get every store's orders as well."
    )

    class Meta:
        verbose_name = "Store Location"
        verbose_name_plural = "Store Locations"

    def order_email_list(self):
        return [e.strip() for e in self.order_emails.replace(";", ",").split(",") if e.strip()]

    def __str__(self):
        return self.name


REWARD_WEIGHT_CHOICES = [
    ("250", "250 g"),
    ("500", "500 g"),
    ("1000", "1 kg"),
]


def format_reward_weight(weight):
    return dict(REWARD_WEIGHT_CHOICES).get(weight, weight)


class ReferralCampaign(models.Model):
    """A referral offer. When someone a customer referred gets their first
    order delivered, the customer earns the reward of the campaign running
    then. The reward is either free sweets (a pack of the chosen weight of
    any item the campaign allows) or money off items the campaign allows.
    Leaving both categories and items empty allows every item."""
    REWARD_CHOICES = [
        ("product", "Free sweets"),
        ("money", "Money off"),
    ]
    name = models.CharField(max_length=100)
    description = models.TextField(
        blank=True, default="",
        help_text="Shown to customers on the Referral page."
    )
    is_active = models.BooleanField(default=True)
    starts_at = models.DateTimeField(default=timezone.now)
    ends_at = models.DateTimeField(null=True, blank=True, help_text="Leave empty to run until switched off.")
    reward_type = models.CharField(max_length=10, choices=REWARD_CHOICES, default="product")
    reward_amount = models.DecimalField(
        max_digits=8, decimal_places=2, default=0,
        help_text="Money off: how much the reward takes off the eligible items."
    )
    reward_weight = models.CharField(
        max_length=10, choices=REWARD_WEIGHT_CHOICES, blank=True, default="500",
        help_text="Free sweets: how much of the chosen item."
    )
    categories = models.ManyToManyField(
        Category, blank=True, related_name="referral_campaigns",
        help_text="Items from these categories can be picked (free sweets) or paid for (money off)."
    )
    items = models.ManyToManyField(
        Item, blank=True, related_name="referral_campaigns",
        help_text="These items too. Leave categories and items empty to allow every item."
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-starts_at", "-id"]

    def clean(self):
        from django.core.exceptions import ValidationError
        if self.reward_type == "money" and not self.reward_amount:
            raise ValidationError("Enter the amount for a money off reward.")
        if self.reward_type == "product" and not self.reward_weight:
            raise ValidationError("Pick the weight for a free sweets reward.")
        if self.ends_at and self.ends_at <= self.starts_at:
            raise ValidationError("The end must be after the start.")

    @classmethod
    def running(cls):
        """Campaigns live right now, newest first."""
        now = timezone.now()
        return cls.objects.filter(is_active=True, starts_at__lte=now).filter(
            Q(ends_at__isnull=True) | Q(ends_at__gt=now)
        )

    @classmethod
    def current(cls):
        return cls.running().first()

    @property
    def is_running(self):
        now = timezone.now()
        return self.is_active and self.starts_at <= now and (self.ends_at is None or self.ends_at > now)

    def allows_item(self, item):
        category_ids = set(self.categories.values_list("id", flat=True))
        item_ids = set(self.items.values_list("id", flat=True))
        if not category_ids and not item_ids:
            return True
        return item.id in item_ids or item.category_id in category_ids

    def eligible_items(self):
        """Items the reward can be used on, hidden ones left out."""
        qs = Item.objects.filter(is_hidden=False, category__is_hidden=False)
        category_ids = list(self.categories.values_list("id", flat=True))
        item_ids = list(self.items.values_list("id", flat=True))
        if category_ids or item_ids:
            qs = qs.filter(Q(category_id__in=category_ids) | Q(id__in=item_ids))
        return qs

    def scope_text(self):
        names = [c.name for c in self.categories.all()] + [i.name for i in self.items.all()]
        return ", ".join(names) if names else "any item"

    def describe(self):
        if self.reward_type == "product":
            return f"{format_reward_weight(self.reward_weight)} free from {self.scope_text()}"
        return f"Rs.{self.reward_amount:.0f} off {self.scope_text()}"

    def __str__(self):
        return f"{self.name}: {self.describe()}"


def normalize_voucher_code(code):
    """A gift card code as typed: spaces and dashes dropped, upper case, so
    "1234 5678 9012 3456" and "1234-5678-9012-3456" both match."""
    return re.sub(r"[\s-]", "", str(code or "")).upper()


def generate_voucher_code():
    # a 16 digit card number, never starting with 0
    return str(secrets.choice("123456789")) + "".join(secrets.choice("0123456789") for _ in range(15))


def generate_gift_pin():
    return f"{secrets.randbelow(1000000):06d}"


class GiftVoucher(models.Model):
    """A gift card: a code and PIN worth an amount, which anyone holding both
    adds to their wallet once; the money is then spent at checkout.
    Made by the shop in the admin, or bought online by a customer."""
    # wrong PINs allowed before the card is locked (the admin can unlock it
    # by setting failed attempts back to 0)
    MAX_PIN_ATTEMPTS = 5

    code = models.CharField(
        max_length=20, unique=True, blank=True,
        help_text="16 digit card number. Leave empty to make one automatically."
    )
    pin = models.CharField(
        max_length=6, blank=True,
        help_text="6 digit password needed to redeem it. Leave empty to make one automatically."
    )
    failed_attempts = models.PositiveSmallIntegerField(
        default=0, help_text="Wrong PINs tried. The card locks at 5; set back to 0 to unlock."
    )
    amount = models.DecimalField(max_digits=8, decimal_places=2, default=500)
    # bought online: who paid, and the Razorpay payment
    purchased_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name="purchased_gift_cards"
    )
    razorpay_order_id = models.CharField(max_length=100, blank=True, null=True)
    razorpay_payment_id = models.CharField(max_length=100, blank=True, null=True, unique=True)
    is_active = models.BooleanField(default=True)
    valid_to = models.DateTimeField(null=True, blank=True, help_text="Leave empty for no expiry.")
    note = models.CharField(max_length=200, blank=True, default="", help_text="Who it was given to, why...")
    redeemed_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name="redeemed_vouchers"
    )
    redeemed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    @property
    def is_locked(self):
        return self.failed_attempts >= self.MAX_PIN_ATTEMPTS

    @property
    def is_expired(self):
        return bool(self.valid_to and self.valid_to < timezone.now())

    def save(self, *args, **kwargs):
        if not self.pin:
            self.pin = generate_gift_pin()
        self.code = normalize_voucher_code(self.code)
        if not self.code:
            code = generate_voucher_code()
            while GiftVoucher.objects.filter(code=code).exists():
                code = generate_voucher_code()
            self.code = code
        super().save(*args, **kwargs)

    @property
    def display_code(self):
        """The code in groups of 4, as printed on a card."""
        return " ".join(self.code[i:i + 4] for i in range(0, len(self.code), 4))

    def __str__(self):
        return f"{self.display_code} (Rs.{self.amount})"


class WalletEntry(models.Model):
    """One line of a customer's wallet.

    Money lines (gift vouchers, money spent on an order, money returned from
    a cancelled order, shop adjustments) add up to the wallet balance, which
    can be spent on anything: credits are positive, spending negative.

    A referral reward is a line with amount 0: a one-time reward from a
    campaign, free sweets or money off the items the campaign allows. It is
    used up when claimed on an order (claimed_invoice)."""
    KIND_CHOICES = [
        ("referral", "Referral reward"),
        ("voucher", "Gift voucher"),
        ("order", "Spent on an order"),
        ("refund", "Returned from a cancelled order"),
        ("adjustment", "Adjustment by the shop"),
    ]
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="wallet_entries")
    kind = models.CharField(max_length=12, choices=KIND_CHOICES)
    amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)

    # referral reward, copied from the campaign when it was earned
    campaign = models.ForeignKey(
        "ReferralCampaign", on_delete=models.SET_NULL, null=True, blank=True, related_name="rewards"
    )
    reward_type = models.CharField(max_length=10, blank=True, default="",
                                   choices=[("product", "Free sweets"), ("money", "Money off")])
    reward_value = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True,
                                       help_text="Money off: the amount.")
    reward_weight = models.CharField(max_length=10, choices=REWARD_WEIGHT_CHOICES, blank=True, default="")
    claimed_invoice = models.ForeignKey(
        "Invoice", on_delete=models.SET_NULL, null=True, blank=True, related_name="claimed_rewards"
    )
    claimed_at = models.DateTimeField(null=True, blank=True)
    # the referred customer this reward was earned for: unique, so one
    # referral can never be paid twice
    referral_for = models.OneToOneField(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name="referral_reward_entry"
    )
    voucher = models.OneToOneField(
        GiftVoucher, on_delete=models.SET_NULL, null=True, blank=True, related_name="wallet_entry"
    )
    # order it was spent on / returned from / earned through
    invoice = models.ForeignKey(
        "Invoice", on_delete=models.SET_NULL, null=True, blank=True, related_name="wallet_entries"
    )
    note = models.CharField(max_length=200, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        verbose_name = "Wallet entry"
        verbose_name_plural = "Wallet entries"

    @property
    def is_reward(self):
        return self.kind == "referral" and bool(self.reward_type)

    def describe(self):
        if self.is_reward:
            scope = self.campaign.scope_text() if self.campaign else "any item"
            if self.reward_type == "product":
                return f"{format_reward_weight(self.reward_weight)} free from {scope}"
            return f"Rs.{self.reward_value or 0:.0f} off {scope}"
        return self.note or self.get_kind_display()

    @classmethod
    def balance(cls, user):
        total = cls.objects.filter(user=user).aggregate(total=models.Sum("amount"))["total"]
        return total or Decimal("0")

    def __str__(self):
        if self.is_reward:
            return f"{self.user}: {self.describe()}"
        return f"{self.user}: {self.amount:+}"


class DeliveryCharge(models.Model):
    """Delivery charge by distance. Each row covers distances up to up_to_km;
    the first row that covers the distance is used."""
    up_to_km = models.DecimalField(
        max_digits=6,
        decimal_places=2,
        unique=True,
        help_text="This charge applies to distances up to this many km."
    )
    charge = models.DecimalField(max_digits=8, decimal_places=2)
    min_order_value = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        null=True,
        blank=True,
        default=0,
        help_text="Smallest item total (after item discounts, before coupons) "
                  "accepted for this distance. Empty or 0 means no minimum."
    )

    class Meta:
        ordering = ["up_to_km"]
        verbose_name = "Delivery Charge"
        verbose_name_plural = "Delivery Charges"

    def __str__(self):
        return f"Up to {self.up_to_km} km: Rs.{self.charge}"


class APIRequestLog(models.Model):
    session_id = models.CharField(max_length=255, null=True, blank=True)
    user_id = models.IntegerField(null=True, blank=True)

    api_path = models.TextField()
    method = models.CharField(max_length=10)

    status_code = models.IntegerField(null=True, blank=True)

    response_time_ms = models.FloatField()

    ip_address = models.CharField(max_length=100, null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "api_request_logs"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.method} {self.api_path}"
    
class NotificationEmail(models.Model):
    email = models.EmailField(unique=True)

    def __str__(self):
        return self.email

class SiteConfig(models.Model):
    whatsapp_number = models.CharField(max_length=20)

    class Meta:
        db_table = "whatsapp_config"

from django.db.models.signals import post_save  # noqa: E402
from django.dispatch import receiver  # noqa: E402


@receiver(post_save, sender=UserProfile)
def give_referral_code(sender, instance, created, **kwargs):
    """Every account gets its own unique referral code when it is made."""
    if created and not instance.referral_code:
        instance.ensure_referral_code()
