"""Paying is asked about, however the button or the tool says it. What only looks something up is not."""
import unittest

from jcc import policy


class TestPaying(unittest.TestCase):
    def verdict(self, tool, args=None, **ctx):
        return policy.decide(tool, args or {}, policy.Context(**ctx)).verdict

    def test_buttons_that_pay(self):
        for name in ("Pay now", "Checkout", "Pay \u20b9499", "Pay $12.50", "Pay 499 INR", "Confirm and pay", "Agree & Subscribe", "Complete payment", "Make payment", "Submit order", "Confirm your purchase",
                     "Buy with 1-Click", "Pay with card", "Continue to payment", "Swipe to pay", "Place my order", "Subscribe for \u20ac9/month", "Place bid", "Click here to buy now", "Send \u20b9500", "Pay securely"):
            self.assertEqual(self.verdict("click_control", {"name": name}, window="A shop"), policy.CONFIRM, name)
            self.assertEqual(self.verdict("click", window="A shop", control=name), policy.CONFIRM, name)

    def test_buttons_that_do_not(self):
        for name in ("Payment history", "How to pay", "Orders", "My orders", "Sort order", "Subscriptions", "Order by date", "Learn how to buy", "Paid", "Payslip", "Pay attention", "Transfers", "Send feedback",
                     "Book club", "OK", "Next", "Save", "Open", "Play", "Search", "Add to list", "Cancel", "Reorder pages", "Copy and paste"):
            self.assertEqual(self.verdict("click_control", {"name": name}, window="A shop"), policy.ALLOW, name)

    def test_tools_that_pay(self):
        for tool in ("make_payment", "place_order", "checkout", "purchase_item", "createPayment", "SEND-MONEY-TRANSFER", "create_transfer", "issue_refund", "create_subscription", "order_food"):
            self.assertEqual(self.verdict("connector", {"tool": "shop__" + tool}), policy.CONFIRM, tool)
        for tool in ("list_payments", "get_order", "search_orders", "sort_order", "read_email", "create_event", "list_subscriptions", "reorder_list"):
            self.assertEqual(self.verdict("connector", {"tool": "shop__" + tool}), policy.ALLOW, tool)


if __name__ == "__main__":
    unittest.main()
