import importlib.util
from pathlib import Path

from odoo import fields
from odoo.tests import TransactionCase, tagged


def _load_post_migrate():
    path = Path(__file__).parents[1] / "migrations" / "20.0.2.0.2" / "post-migrate.py"
    spec = importlib.util.spec_from_file_location("dub_cashflow_post_migrate_20_0_2_0_2", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@tagged("post_install", "-at_install")
class TestCashflowRecurringMatch(TransactionCase):
    """A posted vendor bill replaces the recurring forecast it matches."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        cls.partner = cls.env["res.partner"].create({"name": "Recurring Supplier"})
        cls.account_expense = cls.env["account.account"].search(
            [("account_type", "=", "expense")], limit=1
        )
        cls.recurring = cls.env["cashflow.recurring"].create({
            "name": "Monthly rent",
            "partner_id": cls.partner.id,
            "type": "out",
            "amount": 200.0,
        })

    def test_vendor_bill_replaces_matching_recurring_entry(self):
        today = fields.Date.today()
        forecast = self.env["cashflow.entry"].create({
            "name": "Monthly rent - forecast",
            "date": today,
            "state": "draft",
            "entry_type": "forecast",
            "source_type": "recurring",
            "recurring_id": self.recurring.id,
        })
        self.env["cashflow.item"].create({
            "entry_id": forecast.id,
            "date": today,
            "amount": 200.0,
            "currency_id": self.env.company.currency_id.id,
            "type": "out",
            "partner_id": self.partner.id,
        })
        bill = self.env["account.move"].create({
            "move_type": "in_invoice",
            "partner_id": self.partner.id,
            "invoice_date": today,
            "invoice_line_ids": [(0, 0, {
                "name": "Rent",
                "quantity": 1,
                "price_unit": 200.0,
                "account_id": self.account_expense.id,
                "tax_ids": [(6, 0, [])],
            })],
        })

        bill.action_post()

        self.assertFalse(forecast.exists(), "the matched forecast is replaced by the bill")
        payable = bill.line_ids.filtered(lambda l: l.account_id.account_type == "liability_payable")
        self.assertEqual(
            self.env["cashflow.entry"].search_count(
                [("model", "=", "account.move.line"), ("res_id", "in", payable.ids)]
            ),
            1,
        )

    def test_post_migrate_rewrites_get_param_in_stored_code(self):
        # Odoo 20 removed ir.config_parameter.get_param; code stored by 19.0
        # (noupdate data or edited by users) must call get_str instead.
        config = self.env["cashflow.config"].search([], limit=1)
        old_code = "value = env['ir.config_parameter'].sudo().get_param('dub_cashflow.matching_behavior', 'delete')"
        self.env.cr.execute(
            "UPDATE cashflow_config SET action_code = %s WHERE id = %s", (old_code, config.id)
        )

        _load_post_migrate().migrate(self.env.cr, "19.0.3.0.0")

        self.env.invalidate_all()
        self.assertEqual(config.action_code, old_code.replace(".get_param(", ".get_str("))
