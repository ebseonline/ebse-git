"""Cart, checkout, test payments and the order lifecycle (owner decisions 2026-12-10)."""

from datetime import timedelta
from decimal import Decimal
from io import StringIO

from django.contrib.admin.sites import AdminSite
from django.core import mail
from django.core.management import call_command
from django.test import RequestFactory
from django.urls import reverse
from django.utils import timezone

from apps.catalog.models import ProductDetails
from apps.catalog.tests.helpers import make_creator, make_product, make_service
from apps.core.testing import make_user
from apps.messaging.models import Conversation, Message
from apps.messaging.tests.test_marketplace_flow import LINES, MarketplaceTestBase
from apps.orders import services
from apps.orders.admin import OrderAdmin
from apps.orders.models import Cart, Order
from apps.payments.models import Payment, PlatformFee

ADDRESS = {
    "contact_name": "Ravi Kumar",
    "contact_phone": "98470 12345",
    "address_line": "12 Rose Street",
    "area": "Edappally",
    "city": "Kochi",
    "pincode": "682024",
}


class OrderTestBase(MarketplaceTestBase):
    def setUp(self):
        super().setUp()
        self.teddy = make_product(
            self.creator,
            self.cats["crochet"],
            title="Crochet Teddy",
            price="450",
            offers_courier=True,
            details={"quantity": 3, "delivery_charge": Decimal("60")},
        )

    def checkout(self, **payload):
        return self.client.post(reverse("checkout"), payload, format="json")

    def place(self, **payload):
        return self.client.post(reverse("orders"), payload, format="json")

    def buy_teddy(self, quantity=1, fulfilment="pickup", **extra):
        self.authenticate(self.customer)
        response = self.place(listing=self.teddy.slug, quantity=quantity, fulfilment=fulfilment, **extra)
        self.assertEqual(response.status_code, 201, response.data)
        return response.data

    def pay(self, order_id, outcome="success"):
        self.authenticate(self.customer)
        return self.client.post(reverse("order-pay", args=[order_id]), {"outcome": outcome}, format="json")

    def act(self, user, order_id, action, **payload):
        self.authenticate(user)
        return self.client.post(reverse(f"order-{action}", args=[order_id]), payload, format="json")

    def paid_order(self, **kwargs):
        order = self.buy_teddy(**kwargs)
        self.assertEqual(self.pay(order["id"]).data["status"], "PAID")
        return order

    def stock(self):
        return ProductDetails.objects.get(listing=self.teddy).quantity


class CheckoutTests(OrderTestBase):
    def test_initial_fee_is_ten_rupees_and_editable(self):
        self.assertEqual(PlatformFee.objects.get().amount, Decimal("10.00"))
        PlatformFee.objects.create(amount=Decimal("15"))
        self.authenticate(self.customer)
        self.assertEqual(self.checkout(listing=self.teddy.slug).data["platform_fee"], "15.00")

    def test_summary_lists_options_and_adds_charges_and_fee(self):
        self.authenticate(self.customer)
        summary = self.checkout(listing=self.teddy.slug, quantity=2).data
        self.assertEqual(summary["fulfilment_options"], ["pickup", "courier"])
        self.assertEqual([line["amount"] for line in summary["lines"]], ["900.00"])
        self.assertEqual((summary["platform_fee"], summary["total"]), ("10.00", "910.00"))
        self.assertFalse(summary["needs_address"])

        courier = self.checkout(listing=self.teddy.slug, quantity=2, fulfilment="courier").data
        self.assertEqual([line["kind"] for line in courier["lines"]], ["ITEM", "DELIVERY"])
        self.assertEqual(courier["total"], "970.00")
        self.assertTrue(courier["needs_address"])

    def test_place_order_waits_for_payment_with_copied_prices(self):
        order = self.buy_teddy(quantity=2, fulfilment="courier", note="Gift wrap please", **ADDRESS)
        self.assertEqual(order["status"], "AWAITING_PAYMENT")
        self.assertTrue(order["number"].startswith("EB"))
        self.assertEqual((order["subtotal"], order["platform_fee"], order["total"]), ("960.00", "10.00", "970.00"))
        self.assertEqual(order["actions"], ["pay", "cancel"])
        self.assertEqual(order["address"]["pincode"], "682024")
        self.assertIsNone(order["contact"])

        # Later price changes don't touch the order.
        self.teddy.price = Decimal("999")
        self.teddy.save()
        line = self.client.get(reverse("order-detail", args=[order["id"]])).data["lines"][0]
        self.assertEqual((line["unit_price"], line["quantity"]), ("450.00", 2))
        # Stock is taken only when paid.
        self.assertEqual(self.stock(), 3)

    def test_rules_for_placing_orders(self):
        self.authenticate(make_user("new", "new@example.com", verified=False))
        response = self.place(listing=self.teddy.slug, fulfilment="pickup")
        self.assertEqual((response.status_code, response.data["code"]), (403, "email_not_verified"))

        self.authenticate(self.creator.user)
        self.assertEqual(self.place(listing=self.teddy.slug, fulfilment="pickup").data["code"], "own_listing")

        self.authenticate(self.customer)
        self.assertIn("fulfilment", self.place(listing=self.teddy.slug).data["errors"])
        self.assertIn("fulfilment", self.place(listing=self.teddy.slug, fulfilment="online").data["errors"])
        too_many = self.place(listing=self.teddy.slug, quantity=4, fulfilment="pickup")
        self.assertEqual(too_many.data["code"], "out_of_stock")
        self.assertIn("Only 3", too_many.data["errors"]["quantity"][0])
        no_address = self.place(listing=self.teddy.slug, fulfilment="courier", contact_phone="123")
        self.assertEqual(set(no_address.data["errors"]), {"contact_name", "contact_phone", "address_line", "city", "pincode"})

        self.creator.is_accepting_orders = False
        self.creator.save()
        self.assertEqual(self.place(listing=self.teddy.slug, fulfilment="pickup").data["code"], "not_accepting_orders")

    def test_book_a_service(self):
        hourly = make_service(
            self.creator,
            self.cats["mehndi"],
            title="Mehndi by the hour",
            price="800",
            details={"pricing_unit": "PER_HOUR", "travel_charge": Decimal("200")},
        )
        self.authenticate(self.customer)
        summary = self.checkout(listing=hourly.slug, quantity=3, fulfilment="creator_travel").data
        self.assertEqual([(l["kind"], l["amount"], l["unit_label"]) for l in summary["lines"]], [("ITEM", "2400.00", "hour"), ("TRAVEL", "200.00", "")])
        self.assertEqual(summary["total"], "2610.00")
        # A fixed-price service is booked once.
        once = self.checkout(listing=self.mehndi.slug, quantity=2)
        self.assertIn("quantity", once.data["errors"])
        # The creator travels to the customer, so the address is needed.
        self.assertIn("address_line", self.place(listing=hourly.slug, quantity=3, fulfilment="creator_travel").data["errors"])


class PaymentAndLifecycleTests(OrderTestBase):
    def test_test_payment_success_takes_stock_and_notifies(self):
        order = self.buy_teddy(quantity=2)
        self.assertEqual(self.act(self.creator.user, order["id"], "start").status_code, 404)  # unpaid: not visible
        mail.outbox.clear()

        paid = self.pay(order["id"]).data
        self.assertEqual(paid["status"], "PAID")
        self.assertEqual(paid["payment"]["status"], "SUCCEEDED")
        self.assertTrue(paid["payment"]["is_test"])
        self.assertEqual(paid["actions"], ["cancel"])
        self.assertEqual(paid["contact"]["email"], self.creator.user.email)
        self.assertEqual(self.stock(), 1)
        self.assertEqual(sorted(m.to[0] for m in mail.outbox), ["asha@example.com", "ravi@example.com"])
        self.assertEqual(self.pay(order["id"]).status_code, 409)

        self.authenticate(self.creator.user)
        received = self.client.get(reverse("orders-received")).data
        self.assertEqual([o["number"] for o in received], [order["number"]])
        self.assertEqual(received[0]["actions"], ["start", "cancel"])
        self.assertEqual(received[0]["customer_name"], "Ravi K.")
        self.assertEqual(received[0]["contact"]["email"], "ravi@example.com")

    def test_failed_payment_can_be_retried(self):
        order = self.buy_teddy()
        failed = self.pay(order["id"], "failure").data
        self.assertEqual((failed["status"], failed["payment"]["status"]), ("AWAITING_PAYMENT", "FAILED"))
        self.assertEqual(self.stock(), 3)
        self.assertEqual(self.pay(order["id"]).data["status"], "PAID")

    def test_sold_out_before_payment(self):
        order = self.buy_teddy(quantity=2)
        ProductDetails.objects.filter(listing=self.teddy).update(quantity=1)
        result = self.pay(order["id"]).data
        self.assertEqual(result["status"], "AWAITING_PAYMENT")
        self.assertIn("sold out", result["payment"]["failure_reason"])
        self.assertEqual(self.stock(), 1)

    def test_full_lifecycle(self):
        order = self.paid_order()
        creator = self.creator.user
        self.assertEqual(self.act(self.customer, order["id"], "start").status_code, 404)
        self.assertEqual(self.act(creator, order["id"], "deliver").status_code, 409)
        self.assertEqual(self.act(creator, order["id"], "start").data["status"], "IN_PROGRESS")
        self.assertEqual(self.act(self.customer, order["id"], "complete").status_code, 409)
        delivered = self.act(creator, order["id"], "deliver").data
        self.assertEqual(delivered["status"], "DELIVERED")
        self.assertIsNotNone(delivered["auto_complete_at"])

        mail.outbox.clear()
        done = self.act(self.customer, order["id"], "complete").data
        self.assertEqual((done["status"], done["actions"]), ("COMPLETED", []))
        self.assertEqual([m.to[0] for m in mail.outbox], ["asha@example.com"])
        self.assertEqual(
            [(e["to_status"], e["by"]) for e in done["events"]],
            [
                ("AWAITING_PAYMENT", "customer"),
                ("PAID", "customer"),
                ("IN_PROGRESS", "creator"),
                ("DELIVERED", "creator"),
                ("COMPLETED", "customer"),
            ],
        )

    def test_cancel_before_work_refunds_and_restores_stock(self):
        unpaid = self.buy_teddy()
        self.assertEqual(self.act(self.customer, unpaid["id"], "cancel").data["status"], "CANCELLED")

        order = self.paid_order(quantity=2)
        self.assertEqual(self.stock(), 1)
        mail.outbox.clear()
        cancelled = self.act(self.creator.user, order["id"], "cancel", reason="Out of yarn").data
        self.assertEqual((cancelled["status"], cancelled["cancel_reason"]), ("CANCELLED", "Out of yarn"))
        self.assertEqual(cancelled["payment"]["status"], "REFUNDED")
        self.assertIsNone(cancelled["contact"])
        self.assertEqual(self.stock(), 3)
        self.assertEqual([m.to[0] for m in mail.outbox], ["ravi@example.com"])

        started = self.paid_order()
        self.act(self.creator.user, started["id"], "start")
        self.assertEqual(self.act(self.customer, started["id"], "cancel").status_code, 409)

    def test_problem_report_and_staff_resolution(self):
        staff = make_user("staff", "staff@example.com", is_staff=True)
        order = self.paid_order()
        self.assertEqual(self.act(self.customer, order["id"], "report-problem", note="x").status_code, 409)
        self.act(self.creator.user, order["id"], "start")
        self.assertIn("note", self.act(self.customer, order["id"], "report-problem").data["errors"])
        mail.outbox.clear()
        reported = self.act(self.customer, order["id"], "report-problem", note="Wrong colour").data
        self.assertEqual((reported["status"], reported["actions"]), ("PROBLEM_REPORTED", []))
        self.assertEqual(sorted(m.to[0] for m in mail.outbox), ["asha@example.com", "staff@example.com"])

        admin = OrderAdmin(Order, AdminSite())
        request = RequestFactory().post("/")
        request.user = staff
        admin.message_user = lambda *args, **kwargs: None
        admin.resolve_cancel_and_refund(request, Order.objects.filter(pk=order["id"]))
        resolved = Order.objects.get(pk=order["id"])
        self.assertEqual(resolved.status, "CANCELLED")
        self.assertEqual(resolved.payments.get().status, Payment.Status.REFUNDED)
        self.assertEqual(resolved.events.last().actor, staff)

    def test_delivered_orders_complete_automatically(self):
        order = self.paid_order()
        self.act(self.creator.user, order["id"], "start")
        self.act(self.creator.user, order["id"], "deliver")
        Order.objects.filter(pk=order["id"]).update(delivered_at=timezone.now() - timedelta(days=4))
        out = StringIO()
        call_command("complete_overdue_orders", stdout=out)
        self.assertIn("Completed 0", out.getvalue())

        Order.objects.filter(pk=order["id"]).update(delivered_at=timezone.now() - timedelta(days=5, minutes=1))
        self.authenticate(self.customer)
        detail = self.client.get(reverse("order-detail", args=[order["id"]])).data
        self.assertEqual(detail["status"], "COMPLETED")
        self.assertEqual(detail["events"][-1]["by"], "ebse")

    def test_other_users_cannot_see_orders(self):
        order = self.buy_teddy()
        self.authenticate(make_user("eve", "eve@example.com"))
        self.assertEqual(self.client.get(reverse("order-detail", args=[order["id"]])).status_code, 404)
        self.assertEqual(self.client.get(reverse("orders")).data, [])
        self.assertEqual(self.client.post(reverse("order-pay", args=[order["id"]]), {"outcome": "success"}).status_code, 404)


class CartTests(OrderTestBase):
    def test_cart_groups_by_creator_and_checks_out_one_creator(self):
        other = make_creator("meera")
        vase = make_product(other, self.cats["crochet"], title="Crochet Vase", price="300")
        self.authenticate(self.customer)
        self.client.post(reverse("cart-items"), {"listing": self.teddy.slug, "quantity": 1}, format="json")
        self.client.post(reverse("cart-items"), {"listing": self.teddy.slug, "quantity": 1}, format="json")
        cart = self.client.post(reverse("cart-items"), {"listing": vase.slug}, format="json").data
        self.assertEqual(cart["item_count"], 3)
        self.assertEqual([g["creator"]["slug"] for g in cart["groups"]], [self.creator.slug, other.slug])
        self.assertEqual(cart["groups"][0]["items"][0]["quantity"], 2)
        self.assertEqual(cart["groups"][0]["subtotal"], "900.00")

        too_many = self.client.post(reverse("cart-items"), {"listing": self.teddy.slug, "quantity": 2}, format="json")
        self.assertEqual(too_many.data["code"], "out_of_stock")
        service = self.client.post(reverse("cart-items"), {"listing": self.mehndi.slug}, format="json")
        self.assertEqual(service.data["code"], "not_a_product")

        order = self.place(creator=self.creator.slug, fulfilment="pickup").data
        self.assertEqual(order["total"], "910.00")
        left = self.client.get(reverse("cart")).data
        self.assertEqual([g["creator"]["slug"] for g in left["groups"]], [other.slug])

        item = left["groups"][0]["items"][0]
        self.assertEqual(self.client.patch(reverse("cart-item", args=[item["id"]]), {"quantity": 1}, format="json").status_code, 200)
        self.assertEqual(self.client.delete(reverse("cart-item", args=[item["id"]])).data["groups"], [])
        self.assertEqual(self.place(creator=other.slug, fulfilment="pickup").data["code"], "cart_empty")
        self.assertEqual(Cart.objects.count(), 1)


class QuotationOrderTests(OrderTestBase):
    def accepted_quotation(self):
        requirement = self.make_request()
        quote = self.send_quote(requirement).data
        self.authenticate(self.customer)
        self.client.post(reverse("quotation-accept", args=[quote["id"]]))
        return quote

    def test_order_an_accepted_quotation(self):
        quote = self.accepted_quotation()
        summary = self.checkout(quotation=quote["id"]).data
        self.assertEqual([l["kind"] for l in summary["lines"]], ["BASE", "CUSTOMISATION", "TRAVEL", "DELIVERY"])
        self.assertEqual((summary["subtotal"], summary["total"]), ("4950.00", "4960.00"))
        self.assertEqual(summary["quotation"]["title"], "Bridal mehndi for 12 March")

        order = self.place(quotation=quote["id"], fulfilment=summary["fulfilment_options"][0], **ADDRESS)
        self.assertEqual(order.status_code, 201, order.data)
        self.assertEqual(order.data["quotation"]["id"], quote["id"])
        again = self.place(quotation=quote["id"], fulfilment=summary["fulfilment_options"][0], **ADDRESS)
        self.assertEqual((again.status_code, again.data["code"]), (409, "already_ordered"))

        # Cancelled before payment: the quotation can be ordered again.
        self.client.post(reverse("order-cancel", args=[order.data["id"]]))
        self.assertEqual(self.place(quotation=quote["id"], fulfilment=summary["fulfilment_options"][0], **ADDRESS).status_code, 201)

    def test_only_accepted_quotations_of_my_requests(self):
        requirement = self.make_request()
        quote = self.send_quote(requirement).data
        self.authenticate(self.customer)
        self.assertEqual(self.checkout(quotation=quote["id"]).status_code, 409)
        self.authenticate(make_user("eve", "eve@example.com"))
        self.assertEqual(self.checkout(quotation=quote["id"]).status_code, 404)


class ContactSharingTests(OrderTestBase):
    def test_messages_show_contact_details_once_paid(self):
        self.authenticate(self.customer)
        self.client.post(
            reverse("conversations"),
            {"creator": self.creator.slug, "body": "Call me on 98470 12345"},
            format="json",
        )
        conversation = Conversation.objects.get()

        def bodies():
            self.authenticate(self.creator.user)
            return [m["body"] for m in self.client.get(reverse("conversation-messages", args=[conversation.pk])).data]

        self.assertEqual(bodies(), ["Call me on [contact details hidden]"])
        order = self.paid_order()
        self.assertIn("Call me on 98470 12345", bodies())
        events = Message.objects.filter(kind=Message.Kind.ORDER, order_id=order["id"])
        self.assertEqual(events.count(), 1)  # "paid" (placing an order isn't posted)

        self.act(self.customer, order["id"], "cancel")
        self.assertEqual(bodies()[0], "Call me on [contact details hidden]")

    def test_complete_overdue_ignores_other_states(self):
        self.paid_order()
        self.assertEqual(services.complete_overdue(), 0)
