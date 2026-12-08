from datetime import timedelta
from decimal import Decimal
from unittest import mock

from django.contrib.auth.models import User
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from .models import Address, Category, Coupon, Invoice, Item, OfflineOrder, UserProfile

PHONE = "+91 98765 43210"


class CouponTestBase(TestCase):
    def setUp(self):
        # orders must never send email from tests; offline ones never send it
        patcher = mock.patch("restaurant_app.views.send_order_confirmation_email")
        self.send_email = patcher.start()
        self.addCleanup(patcher.stop)
        self.client = APIClient()
        self.sweets = Category.objects.create(name="SWEETS")
        self.snacks = Category.objects.create(name="SNACKS")
        self.laddu = Item.objects.create(
            name="Laddu", category=self.sweets, price=Decimal("400"),
            price_quarter=Decimal("100"), price_half=Decimal("200"),
        )
        self.barfi = Item.objects.create(
            name="Barfi", category=self.snacks, price=Decimal("600"),
            price_quarter=Decimal("150"), price_half=Decimal("300"),
            discounted_price_quarter=Decimal("120"),
        )

    def coupon(self, code, **kwargs):
        now = timezone.now()
        defaults = dict(
            discount_type="percent", discount_value=Decimal("20"),
            valid_from=now - timedelta(days=1), valid_to=now + timedelta(days=1),
        )
        defaults.update(kwargs)
        return Coupon.objects.create(code=code, **defaults)

    def line(self, item, weight, price):
        return {"item_id": item.id, "name": item.name, "weight": weight, "price": price}

    def bill(self, coupon="", items=None, phone=PHONE, payment_mode="CASH"):
        if items is None:
            items = [
                self.line(self.laddu, "250gm", 100),
                self.line(self.laddu, "250gm", 100),
                self.line(self.laddu, "Sample", 20),
            ]
        return {"customer_name": "Ravi", "phone": phone, "coupon": coupon,
                "payment_mode": payment_mode, "items": items}

    def validate(self, **kwargs):
        return self.client.post("/api/validate-coupon/", self.bill(**kwargs), format="json").data

    def place(self, **kwargs):
        return self.client.post("/api/offline-order/", self.bill(**kwargs), format="json")


class OfflineCouponTests(CouponTestBase):
    """Offline order page: only offline coupons, same rules as online."""

    def test_coupon_defaults_to_online(self):
        self.assertEqual(self.coupon("NEW").order_type, "online")

    def test_percent(self):
        self.coupon("SHOP20", order_type="offline")
        data = self.validate(coupon="SHOP20")
        self.assertTrue(data["valid"], data)
        self.assertEqual(data["discount"], Decimal("44.00"))
        self.assertEqual(data["final_total"], Decimal("176.00"))

    def test_code_is_case_insensitive(self):
        self.coupon("SHOP20", order_type="offline")
        self.assertTrue(self.validate(coupon=" shop20 ")["valid"])

    def test_online_coupon_rejected(self):
        self.coupon("WEB10")
        data = self.validate(coupon="WEB10")
        self.assertFalse(data["valid"])
        self.assertEqual(data["message"], "Invalid coupon")
        self.assertEqual(self.place(coupon="WEB10").status_code, 400)

    def test_unknown_coupon_rejected(self):
        self.assertFalse(self.validate(coupon="NOPE")["valid"])

    def test_fixed_with_min_order(self):
        self.coupon("FLAT50", order_type="offline", discount_type="fixed",
                    discount_value=Decimal("50"), min_order_value=Decimal("300"))
        data = self.validate(coupon="FLAT50")
        self.assertFalse(data["valid"])
        self.assertIn("Minimum order value", data["message"])
        items = [self.line(self.laddu, "1kg", 400)]
        self.assertEqual(self.validate(coupon="FLAT50", items=items)["discount"], Decimal("50.00"))

    def test_max_discount(self):
        self.coupon("CAP", order_type="offline", discount_value=Decimal("50"), max_discount=Decimal("30"))
        self.assertEqual(self.validate(coupon="CAP")["discount"], Decimal("30.00"))

    def test_bogo(self):
        self.coupon("B1G1", order_type="offline", discount_type="bogo", buy_quantity=1, get_quantity=1)
        items = [self.line(self.laddu, "250gm", 100), self.line(self.laddu, "250gm", 100)]
        self.assertEqual(self.validate(coupon="B1G1", items=items)["discount"], Decimal("100.00"))
        data = self.validate(coupon="B1G1", items=items[:1])
        self.assertFalse(data["valid"])

    def test_category_coupon(self):
        c = self.coupon("SNACK", order_type="offline", apply_on="category")
        c.categories.add(self.snacks)
        items = [self.line(self.laddu, "250gm", 100), self.line(self.barfi, "250gm", 120)]
        self.assertEqual(self.validate(coupon="SNACK", items=items)["discount"], Decimal("24.00"))
        data = self.validate(coupon="SNACK", items=items[:1])
        self.assertFalse(data["valid"])

    def test_weight_limited_coupon_skips_samples(self):
        self.coupon("KG", order_type="offline", weights="1000")
        items = [self.line(self.laddu, "1kg", 400), self.line(self.laddu, "Sample", 20)]
        self.assertEqual(self.validate(coupon="KG", items=items)["discount"], Decimal("80.00"))
        data = self.validate(coupon="KG", items=items[1:])
        self.assertFalse(data["valid"])

    def test_mrp_coupon_charges_mrp(self):
        self.coupon("MRP10", order_type="offline", discount_value=Decimal("10"), price_basis="mrp")
        items = [self.line(self.barfi, "250gm", 120)]  # MRP 150
        data = self.validate(coupon="MRP10", items=items)
        self.assertEqual(data["total"], Decimal("150"))
        self.assertEqual(data["discount"], Decimal("15.00"))
        res = self.place(coupon="MRP10", items=items)
        self.assertEqual(Invoice.objects.get(id=res.data["invoice_id"]).net_amount, Decimal("135.00"))

    def test_expired_and_inactive(self):
        now = timezone.now()
        self.coupon("OLD", order_type="offline", valid_to=now - timedelta(hours=1))
        self.coupon("OFF", order_type="offline", is_active=False)
        self.assertEqual(self.validate(coupon="OLD")["message"], "Coupon expired or inactive")
        self.assertEqual(self.validate(coupon="OFF")["message"], "Coupon expired or inactive")

    def test_payment_mode_rule(self):
        self.coupon("UPIONLY", order_type="offline", payment_mode="online")
        self.assertFalse(self.validate(coupon="UPIONLY", payment_mode="CASH")["valid"])
        self.assertTrue(self.validate(coupon="UPIONLY", payment_mode="UPI")["valid"])

    def test_needs_phone_and_items(self):
        self.coupon("SHOP20", order_type="offline")
        self.assertEqual(self.validate(coupon="SHOP20", phone="")["message"], "Enter phone number first")
        self.assertEqual(self.validate(coupon="SHOP20", items=[])["message"], "Add items to the bill first")

    def test_one_use_per_phone(self):
        self.coupon("SHOP20", order_type="offline")
        self.assertEqual(self.place(coupon="SHOP20").status_code, 201)
        # same number written differently
        res = self.place(coupon="SHOP20", phone="9876543210")
        self.assertEqual(res.status_code, 400)
        self.assertEqual(res.data["error"], "Coupon already used")
        self.assertTrue(self.validate(coupon="SHOP20", phone="9123456789")["valid"])

    def test_new_customer_only_counts_online_orders(self):
        self.coupon("FIRST", order_type="offline", is_new_customer_only=True)
        address = Address.objects.create(session_key="s", name="Ravi", address1="x", phone_number="9876543210")
        Invoice.objects.create(payment_mode="CASH", delivery_time=1, session_key="s",
                               net_amount=Decimal("100"), address=address)
        data = self.validate(coupon="FIRST")
        self.assertEqual(data["message"], "Coupon valid only for new customers")


class OfflineOrderTests(CouponTestBase):
    def test_order_creates_offline_invoice_without_email(self):
        self.coupon("SHOP20", order_type="offline")
        res = self.place(coupon="SHOP20")
        self.assertEqual(res.status_code, 201, res.data)
        self.assertEqual(res.data["order_type"], "offline")
        invoice = Invoice.objects.get(id=res.data["invoice_id"])
        self.assertEqual(invoice.order_type, "offline")
        self.assertEqual(invoice.status, "DELIVERED")
        self.assertEqual(invoice.payment_mode, "CASH")
        self.assertEqual(invoice.coupon_code, "SHOP20")
        self.assertEqual(invoice.items_total, Decimal("220"))
        self.assertEqual(invoice.discount, Decimal("44.00"))
        self.assertEqual(invoice.net_amount, Decimal("176.00"))
        lines = list(invoice.transactions.order_by("id"))
        self.assertEqual([(t.weight, t.quantity) for t in lines], [("250", 2), ("Sample", 1)])
        self.assertEqual(sum(t.final_amount for t in lines), invoice.net_amount)
        order = OfflineOrder.objects.get(invoice=invoice)
        self.assertEqual((order.phone, order.coupon, order.items.count()), ("9876543210", "SHOP20", 3))
        self.send_email.assert_not_called()

    def test_order_without_coupon(self):
        res = self.place(payment_mode="upi")
        self.assertEqual(res.status_code, 201, res.data)
        invoice = Invoice.objects.get(id=res.data["invoice_id"])
        self.assertEqual((invoice.payment_mode, invoice.discount, invoice.net_amount),
                         ("UPI", Decimal("0"), Decimal("220")))

    def test_bad_requests(self):
        self.assertEqual(self.place(items=[]).status_code, 400)
        self.assertEqual(self.place(payment_mode="BITCOIN").status_code, 400)
        self.assertEqual(self.place(items=[{"item_id": 9999, "weight": "1kg", "price": 1}]).status_code, 400)
        self.assertEqual(self.place(items=[self.line(self.laddu, "1kg", -5)]).status_code, 400)
        res = self.client.post("/api/offline-order/", {**self.bill(), "customer_name": ""}, format="json")
        self.assertEqual(res.status_code, 400)
        self.assertEqual(Invoice.objects.count(), 0)

    def test_agent_commission(self):
        agent = User.objects.create_user("agent1")
        UserProfile.objects.update_or_create(user=agent, defaults={"role": "agent", "commission_percent": Decimal("10")})
        self.coupon("AGENT", order_type="offline", agent=agent)
        invoice = Invoice.objects.get(id=self.place(coupon="AGENT").data["invoice_id"])
        self.assertEqual(invoice.agent, agent)
        self.assertEqual(invoice.agent_commission, Decimal("17.60"))

        self.client.force_authenticate(agent)
        self.coupon("AGENTWEB", agent=agent)
        data = self.client.get("/api/agent-dashboard/").data
        self.assertEqual(sorted(data["coupons"]), ["AGENT (offline)", "AGENTWEB"])


class OnlineCouponTests(CouponTestBase):
    """Website checkout must ignore offline coupons."""

    def cart(self):
        return [{"id": self.laddu.id, "qty": 1, "price": 400, "original_price": 400,
                 "category_id": self.sweets.id, "weight": "1000"}]

    def test_apply_coupon_online_only(self):
        self.coupon("WEB10", discount_value=Decimal("10"))
        self.coupon("SHOP20", order_type="offline")
        res = self.client.post("/api/apply-coupon/", {"code": "WEB10", "cart_items": self.cart()}, format="json")
        self.assertEqual(res.status_code, 200, res.data)
        self.assertEqual(res.data["discount"], Decimal("40.00"))
        res = self.client.post("/api/apply-coupon/", {"code": "SHOP20", "cart_items": self.cart()}, format="json")
        self.assertEqual(res.status_code, 400)
        self.assertEqual(res.data["error"], "Invalid coupon")

    def order(self, code, payment_mode="CASH"):
        self.client.force_authenticate(User.objects.get_or_create(username="cust")[0])
        return self.client.post("/api/create-order/", {
            "payment_mode": payment_mode, "net_amount": 320, "discount": 80, "coupon_code": code,
            "cart_items": [{"id": self.laddu.id, "quantity": 1, "price": 400, "weight": "1000"}],
        }, format="json")

    def test_create_order_with_online_coupon(self):
        self.coupon("WEB20")
        res = self.order("WEB20")
        self.assertEqual(res.status_code, 201, res.data)
        invoice = Invoice.objects.get(id=res.data["invoice_id"])
        self.assertEqual((invoice.order_type, invoice.coupon_code), ("online", "WEB20"))

    def test_create_order_refuses_offline_coupon(self):
        self.coupon("SHOP20", order_type="offline")
        res = self.order("SHOP20")
        self.assertEqual(res.status_code, 400)
        self.assertIn("offline", res.data["error"])
        self.assertEqual(Invoice.objects.count(), 0)


class BackupDistanceTests(TestCase):
    """When Mapbox cannot be reached the distance is estimated, not left at
    the (much shorter) straight line."""

    @mock.patch("restaurant_app.utils.delivery.requests.get", side_effect=Exception("down"))
    def test_estimate_when_mapbox_down(self, _):
        from django.core.cache import cache
        from restaurant_app.utils import delivery
        cache.clear()
        # Marathahalli store -> Majestic: 14.24 km straight, ~16.4 km by road
        km, source = delivery.road_distance_km(12.9569, 77.7011, 12.9767, 77.5713)
        self.assertEqual(source, "estimated")
        self.assertAlmostEqual(km, 14.24 * delivery.ROAD_FACTOR, places=1)


class RouteSourceTests(TestCase):
    """Google's motorbike route first, then Mapbox, then the estimate."""

    def setUp(self):
        from django.core.cache import cache
        cache.clear()

    def response(self, data, status_code=200):
        res = mock.Mock()
        res.json.return_value = data
        res.raise_for_status.return_value = None
        res.status_code = status_code
        res.ok = status_code < 400
        res.text = str(data)
        return res

    def test_mapbox_when_google_refuses_or_has_no_route(self):
        from restaurant_app.utils import delivery
        for google in (self.response({"error": {"message": "API key not authorized"}}, 403),
                       self.response({})):
            from django.core.cache import cache
            cache.clear()
            with self.settings(GOOGLE_MAPS_API_KEY="k"), \
                    mock.patch("restaurant_app.utils.delivery.requests.post", return_value=google), \
                    mock.patch("restaurant_app.utils.delivery.requests.get",
                               return_value=self.response({"routes": [{"distance": 5430}]})):
                self.assertEqual(delivery.road_distance_km(12.9569, 77.7011, 12.92907, 77.67767), (5.43, "mapbox"))

    def test_google_bike_route_used_when_key_set(self):
        from restaurant_app.utils import delivery
        with self.settings(GOOGLE_MAPS_API_KEY="k"), \
                mock.patch("restaurant_app.utils.delivery.requests.post",
                           return_value=self.response({"routes": [{"distanceMeters": 5800}]})) as post, \
                mock.patch("restaurant_app.utils.delivery.requests.get") as get:
            km, source = delivery.road_distance_km(12.9569, 77.7011, 12.92907, 77.67767)
        self.assertEqual((km, source), (5.8, "google"))
        self.assertEqual(post.call_args.kwargs["json"]["travelMode"], "TWO_WHEELER")
        get.assert_not_called()

    def test_mapbox_when_google_down(self):
        from restaurant_app.utils import delivery
        with self.settings(GOOGLE_MAPS_API_KEY="k"), \
                mock.patch("restaurant_app.utils.delivery.requests.post", side_effect=Exception("down")), \
                mock.patch("restaurant_app.utils.delivery.requests.get",
                           return_value=self.response({"routes": [{"distance": 5430}]})):
            self.assertEqual(delivery.road_distance_km(12.9569, 77.7011, 12.92907, 77.67767), (5.43, "mapbox"))

    def test_no_key_skips_google(self):
        from restaurant_app.utils import delivery
        with self.settings(GOOGLE_MAPS_API_KEY=""), \
                mock.patch("restaurant_app.utils.delivery.requests.post") as post, \
                mock.patch("restaurant_app.utils.delivery.requests.get",
                           return_value=self.response({"routes": [{"distance": 5430}]})):
            self.assertEqual(delivery.road_distance_km(12.9569, 77.7011, 12.92907, 77.67767)[1], "mapbox")
        post.assert_not_called()


class HiddenTests(CouponTestBase):
    """Hidden items, and every item of a hidden category, are left out of the
    website."""

    def ids(self, url):
        res = self.client.get(url)
        self.assertEqual(res.status_code, 200, res.data)
        return {row["id"] for row in res.data}

    def test_hidden_item(self):
        self.laddu.is_hidden = True
        self.laddu.save()
        self.assertEqual(self.ids("/api/items/"), {self.barfi.id})
        self.assertEqual(self.ids("/api/category/SWEETS"), set())
        self.assertEqual(self.ids("/api/search/?q=laddu"), set())
        self.assertEqual(self.client.get(f"/api/items/{self.laddu.id}/").status_code, 404)

    def test_hidden_category(self):
        self.sweets.is_hidden = True
        self.sweets.save()
        self.assertNotIn(self.sweets.id, self.ids("/api/categories/"))
        self.assertEqual(self.ids("/api/items/"), {self.barfi.id})
        self.assertEqual(self.client.get("/api/category/SWEETS").status_code, 404)

    def test_hidden_item_leaves_cart(self):
        headers = {"HTTP_X_SESSION_KEY": "s1"}
        res = self.client.post("/api/cart/", {"item": self.laddu.id, "quantity": 1, "weight": "1000"}, **headers)
        self.assertIn(res.status_code, (200, 201), res.data)
        self.laddu.is_hidden = True
        self.laddu.save()
        self.assertEqual(len(self.client.get("/api/cart/", **headers).data), 0)
        res = self.client.post("/api/cart/", {"item": self.laddu.id, "quantity": 1, "weight": "1000"}, **headers)
        self.assertEqual(res.status_code, 400)


class DeliveryAssignmentTests(TestCase):
    """Orders go to one delivery person; only they see the order."""

    def setUp(self):
        from .models import StoreLocation
        self.client = APIClient()
        self.store = StoreLocation.objects.create(name="Marathahalli", latitude=12.95, longitude=77.70)
        self.admin = self.staff("boss", "admin")
        self.ravi = self.staff("ravi", "delivery")
        self.order = Invoice.objects.create(payment_mode="CASH", delivery_time=1,
                                            net_amount=Decimal("100"), store=self.store)

    def staff(self, name, role, store=True):
        user = User.objects.create(username=name)
        profile = UserProfile.objects.create(user=user, role=role)
        if store:
            profile.stores.add(self.store)
        return user

    def dashboard_ids(self, user):
        self.client.force_authenticate(user)
        return {row["id"] for row in self.client.get("/api/all-transactions-invoices/").data}

    def test_single_delivery_person_gets_new_orders(self):
        from .views import auto_assign_delivery
        auto_assign_delivery(self.order)
        self.assertEqual(self.order.assigned_to, self.ravi)

    def test_several_delivery_people_wait_for_admin(self):
        from .views import auto_assign_delivery
        self.staff("suresh", "delivery")
        auto_assign_delivery(self.order)
        self.assertIsNone(self.order.assigned_to)

    def test_only_assignee_sees_order(self):
        suresh = self.staff("suresh", "delivery")
        self.assertEqual(self.dashboard_ids(self.ravi), set())
        self.client.force_authenticate(self.admin)
        res = self.client.post(f"/api/order-detail/{self.order.id}/assign/",
                               {"delivery_user_id": self.ravi.id}, format="json")
        self.assertEqual(res.status_code, 200, res.data)
        self.assertEqual(res.data["assigned_to"]["id"], self.ravi.id)
        self.assertEqual(self.dashboard_ids(self.ravi), {self.order.id})
        self.assertEqual(self.dashboard_ids(suresh), set())
        self.client.force_authenticate(suresh)
        res = self.client.patch(f"/api/order-detail/{self.order.id}/", {"status": "OUT_FOR_DELIVERY"}, format="json")
        self.assertEqual(res.status_code, 404)

    def test_only_admin_assigns_and_only_store_staff(self):
        self.client.force_authenticate(self.ravi)
        res = self.client.post(f"/api/order-detail/{self.order.id}/assign/",
                               {"delivery_user_id": self.ravi.id}, format="json")
        self.assertEqual(res.status_code, 403)
        elsewhere = self.staff("far", "delivery", store=False)
        self.client.force_authenticate(self.admin)
        res = self.client.post(f"/api/order-detail/{self.order.id}/assign/",
                               {"delivery_user_id": elsewhere.id}, format="json")
        self.assertEqual(res.status_code, 400)


class DistanceMinOrderTests(CouponTestBase):
    """Farther addresses can need a bigger order; an empty or 0 minimum means
    none."""

    def setUp(self):
        super().setUp()
        from .models import DeliveryCharge, StoreLocation
        StoreLocation.objects.create(latitude=12.95, longitude=77.70, max_delivery_km=40)
        DeliveryCharge.objects.create(up_to_km=Decimal("12"), charge=Decimal("40"))  # default 0
        DeliveryCharge.objects.create(up_to_km=Decimal("20"), charge=Decimal("60"),
                                      min_order_value=Decimal("500"))
        DeliveryCharge.objects.create(up_to_km=Decimal("40"), charge=Decimal("80"),
                                      min_order_value=None)
        self.address = Address.objects.create(
            session_key="s", name="Ravi", address1="x", phone_number="9876543210",
            latitude=12.97, longitude=77.60,
        )

    def km(self, km):
        return mock.patch("restaurant_app.utils.delivery.road_distance_km",
                          return_value=(km, "mapbox"))

    def order(self, price):
        self.client.force_authenticate(User.objects.get_or_create(username="cust")[0])
        data = {
            "payment_mode": "CASH", "net_amount": price, "address_id": self.address.id,
            "cart_items": [{"id": self.laddu.id, "quantity": 1, "price": price, "weight": "1000"}],
        }
        return self.client.post("/api/create-order/", data, format="json")

    def test_quote_minimums(self):
        from restaurant_app.utils.delivery import delivery_quote
        for km, minimum in [(8, 0), (15, 500), (30, 0)]:
            with self.km(km):
                self.assertEqual(delivery_quote(12.97, 77.60)["min_order_value"], Decimal(minimum), km)

    def test_cash_order_below_minimum_refused(self):
        with self.km(15):
            res = self.order(400)
        self.assertEqual(res.status_code, 400, res.data)
        self.assertIn("Rs.500", res.data["error"])
        self.assertEqual(Invoice.objects.count(), 0)

    def test_order_at_minimum_accepted(self):
        with self.km(15):
            res = self.order(500)
        self.assertEqual(res.status_code, 201, res.data)

    def test_near_address_has_no_minimum(self):
        with self.km(8):
            res = self.order(100)
        self.assertEqual(res.status_code, 201, res.data)
