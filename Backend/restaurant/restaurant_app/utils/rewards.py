"""Wallet, referral rewards, gift vouchers and delivery pay.

- Wallet balance: money from gift vouchers and from cancelled orders, spent
  on anything at checkout (WalletEntry rows with an amount).
- Referral rewards: when a referred customer's first order is delivered,
  the referrer gets the reward of the campaign running then (free sweets or
  money off the items the campaign allows). Claimed once, at checkout.
- Delivery pay: what the delivery person earns for an order, worked out
  when it is delivered at their rate then.
"""
import math
from datetime import timedelta
from decimal import Decimal

from django.db import IntegrityError, transaction
from django.utils import timezone

CENT = Decimal("0.01")
# a delivery person counts as on duty while their phone sent a location this recently
LOCATION_FRESH_MINUTES = 15


class RewardError(Exception):
    """Something the customer asked for cannot be done; the message says why."""


# ---- delivery pay ----------------------------------------------------------

def delivery_pay_for(profile, invoice):
    if profile.delivery_pay_type == "percent":
        base = invoice.net_amount or Decimal("0")
        return (base * profile.delivery_pay_value / Decimal("100")).quantize(CENT)
    return Decimal(profile.delivery_pay_value or 0).quantize(CENT)


def record_delivery_pay(invoice):
    from ..models import Invoice, UserProfile

    # the delivery person who delivered it; when someone else (an admin)
    # closed the order, the delivery person it was assigned to
    profile = None
    for person_id in (invoice.delivered_by_id, invoice.assigned_to_id):
        if person_id:
            profile = UserProfile.objects.filter(user_id=person_id, role="delivery").first()
            if profile:
                break
    if profile is None:
        return
    invoice.delivery_paid_to_id = profile.user_id
    invoice.delivery_pay = delivery_pay_for(profile, invoice)
    invoice.delivery_pay_type = profile.delivery_pay_type
    invoice.delivery_pay_rate = profile.delivery_pay_value
    # update() so Invoice.save (and this hook) does not run again
    Invoice.objects.filter(pk=invoice.pk).update(
        delivery_paid_to_id=invoice.delivery_paid_to_id,
        delivery_pay=invoice.delivery_pay,
        delivery_pay_type=invoice.delivery_pay_type,
        delivery_pay_rate=invoice.delivery_pay_rate,
    )


# ---- order hooks (called from Invoice.save) ---------------------------------

def on_order_delivered(invoice):
    record_delivery_pay(invoice)
    grant_referral_reward(invoice)


def on_order_cancelled(invoice):
    """Give back what the order took from the wallet. Safe to call again."""
    from ..models import WalletEntry

    with transaction.atomic():
        if invoice.user_id and invoice.wallet_amount and invoice.wallet_amount > 0:
            if not WalletEntry.objects.filter(invoice=invoice, kind="refund").exists():
                WalletEntry.objects.create(
                    user_id=invoice.user_id, kind="refund", amount=invoice.wallet_amount,
                    invoice=invoice, note=f"Returned from cancelled order {invoice.order_number}",
                )
        WalletEntry.objects.filter(claimed_invoice=invoice).update(claimed_invoice=None, claimed_at=None)


# ---- referrals ----------------------------------------------------------------

def grant_referral_reward(invoice):
    """The referrer's reward, once the referred customer's first order is
    delivered. Never twice for one referred customer."""
    from ..models import Invoice, ReferralCampaign, UserProfile, WalletEntry

    if not invoice.user_id:
        return None
    profile = UserProfile.objects.filter(user_id=invoice.user_id).first()
    if not profile or not profile.referred_by_id:
        return None
    if WalletEntry.objects.filter(referral_for_id=invoice.user_id).exists():
        return None
    # only the friend's first delivered order counts
    if Invoice.objects.filter(user_id=invoice.user_id, status="DELIVERED").exclude(pk=invoice.pk).exists():
        return None
    campaign = ReferralCampaign.current()
    if campaign is None:
        return None
    try:
        with transaction.atomic():
            return WalletEntry.objects.create(
                user_id=profile.referred_by_id,
                kind="referral",
                campaign=campaign,
                reward_type=campaign.reward_type,
                reward_value=campaign.reward_amount if campaign.reward_type == "money" else None,
                reward_weight=campaign.reward_weight if campaign.reward_type == "product" else "",
                referral_for_id=invoice.user_id,
                invoice=invoice,
                note=f"Referral: {profile.user.get_full_name() or 'a friend'}'s first order",
            )
    except IntegrityError:
        return None  # paid by a parallel request


def can_enter_referral(user):
    """A customer can enter a referral code until they have one or have
    placed an order."""
    from ..models import Invoice, UserProfile

    profile = UserProfile.objects.filter(user=user).first()
    if profile is None or profile.role != "user" or profile.referred_by_id:
        return False
    return not Invoice.objects.filter(user=user).exclude(status="CANCELLED").exists()


def apply_referral_code(user, code):
    from ..models import UserProfile

    code = (code or "").strip().upper()
    if not code:
        raise RewardError("Enter a referral code")
    referrer = UserProfile.objects.filter(referral_code=code).select_related("user").first()
    if referrer is None:
        raise RewardError("This referral code is not valid")
    if referrer.user_id == user.id:
        raise RewardError("You can't use your own referral code")
    with transaction.atomic():
        profile, _ = UserProfile.objects.select_for_update().get_or_create(user=user, defaults={"role": "user"})
        if profile.referred_by_id:
            raise RewardError("A referral code is already added to your account")
        if not can_enter_referral(user):
            raise RewardError("Referral codes can only be added before your first order")
        profile.referred_by_id = referrer.user_id
        profile.referred_at = timezone.now()
        profile.save(update_fields=["referred_by", "referred_at"])
    return referrer


# ---- gift vouchers --------------------------------------------------------------

def redeem_voucher(user, code, pin):
    """Adds a gift card to the user's wallet. Needs its code and PIN; a card
    locks after too many wrong PINs."""
    from django.utils.crypto import constant_time_compare
    from ..models import GiftVoucher, WalletEntry, normalize_voucher_code

    code = normalize_voucher_code(code)
    pin = str(pin or "").strip()
    if not code or not pin:
        raise RewardError("Enter the gift card code and PIN")
    error = None
    with transaction.atomic():
        voucher = GiftVoucher.objects.select_for_update().filter(code=code).first()
        if voucher is None or not voucher.is_active:
            raise RewardError("This gift card code is not valid")
        if voucher.is_locked:
            raise RewardError("This gift card is locked after too many wrong PINs. Please contact us.")
        if not constant_time_compare(pin, voucher.pin):
            # the wrong try is saved, so no exception inside this block
            voucher.failed_attempts += 1
            voucher.save(update_fields=["failed_attempts"])
            left = voucher.MAX_PIN_ATTEMPTS - voucher.failed_attempts
            error = (f"Wrong PIN. {left} {'try' if left == 1 else 'tries'} left."
                     if left > 0 else "Wrong PIN. This gift card is now locked. Please contact us.")
        elif voucher.redeemed_by_id:
            error = "This gift card has already been used"
        elif voucher.is_expired:
            error = "This gift card has expired"
        else:
            voucher.redeemed_by = user
            voucher.redeemed_at = timezone.now()
            voucher.save(update_fields=["redeemed_by", "redeemed_at"])
            return WalletEntry.objects.create(
                user=user, kind="voucher", amount=voucher.amount, voucher=voucher,
                note=f"Gift card {voucher.display_code}",
            )
    raise RewardError(error)


# ---- spending at checkout --------------------------------------------------------

def lock_wallet(user):
    """Lock the customer's profile row so two orders cannot spend the same
    money. Call inside transaction.atomic()."""
    from ..models import UserProfile

    UserProfile.objects.select_for_update().filter(user=user).first()


def available_rewards(user):
    from ..models import WalletEntry

    return (WalletEntry.objects.filter(user=user, kind="referral", claimed_invoice__isnull=True)
            .exclude(reward_type="").select_related("campaign").order_by("created_at"))


def reward_line(entry, item_id):
    """A free sweets reward turned into an order line: (item, weight, mrp)."""
    from ..models import Item
    from ..views import unit_prices

    if entry.reward_type != "product":
        raise RewardError("This reward is money off, not a free item")
    item = Item.objects.filter(id=item_id, is_hidden=False, category__is_hidden=False).first()
    if item is None or not item.available:
        raise RewardError("Pick an available item for your free reward")
    if entry.campaign and not entry.campaign.allows_item(item):
        raise RewardError(f"{item.name} is not part of this reward")
    mrp, _ = unit_prices(item, entry.reward_weight)
    if not mrp:
        raise RewardError(f"{item.name} is not sold in this weight")
    return item, entry.reward_weight, mrp


def money_reward_value(entry, lines):
    """How much a money-off reward takes off: its value, up to what the
    items it allows cost. lines: dicts with item and price (line total)."""
    if entry.reward_type != "money":
        raise RewardError("This reward is a free item, not money off")
    eligible = sum(
        (Decimal(str(line["price"])) for line in lines
         if entry.campaign is None or entry.campaign.allows_item(line["item"])),
        Decimal("0"),
    )
    if eligible <= 0:
        raise RewardError("None of the items in your cart can use this reward")
    return min(Decimal(entry.reward_value or 0), eligible).quantize(CENT)


# ---- earnings by month -----------------------------------------------------------------

def local_now():
    return timezone.localtime() if timezone.is_aware(timezone.now()) else timezone.now()


def week_bounds():
    """(start of this week, start of last week), local time; weeks start on Monday."""
    today = local_now().replace(hour=0, minute=0, second=0, microsecond=0)
    this_week = today - timedelta(days=today.weekday())
    return this_week, this_week - timedelta(days=7)


def month_bounds():
    """(start of this month, start of last month), local time."""
    now = local_now()
    this_month = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    last_month = (this_month - timedelta(days=1)).replace(day=1)
    return this_month, last_month


# ---- nearest delivery person -----------------------------------------------------------------

def km_between(lat1, lng1, lat2, lng2):
    lat1, lng1, lat2, lng2 = map(math.radians, [lat1, lng1, lat2, lng2])
    a = (math.sin((lat2 - lat1) / 2) ** 2
         + math.cos(lat1) * math.cos(lat2) * math.sin((lng2 - lng1) / 2) ** 2)
    return 6371 * 2 * math.asin(math.sqrt(a))


def nearest_on_duty(people, store):
    """Of these delivery people, the one closest to the store among those
    whose phone sent a location in the last few minutes; on a tie, the one
    with fewer orders still to deliver. None when nobody is on duty."""
    from ..models import UserProfile

    if store is None or store.latitude is None:
        return None
    fresh_since = timezone.now() - timedelta(minutes=LOCATION_FRESH_MINUTES)
    best = None
    for person in people:
        profile = UserProfile.objects.filter(user=person).first()
        if (not profile or profile.last_latitude is None or not profile.location_updated_at
                or profile.location_updated_at < fresh_since):
            continue
        distance = km_between(profile.last_latitude, profile.last_longitude, store.latitude, store.longitude)
        open_orders = person.assigned_orders.exclude(status__in=["DELIVERED", "CANCELLED"]).count()
        key = (round(distance, 1), open_orders)
        if best is None or key < best[0]:
            best = (key, person)
    return best[1] if best else None
