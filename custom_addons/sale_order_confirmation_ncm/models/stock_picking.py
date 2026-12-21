# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import _, fields, models

from odoo.addons.delivery_ncm import const as ncm_const

# The customer's steps after packing, in order. Collect-at-branch parcels have no "out for
# delivery", and their "arrived" reads "ready to collect".
STEPS = ('picked_up', 'in_transit', 'arrived', 'out_for_delivery', 'delivered')
RANK = {step: rank for rank, step in enumerate(STEPS, start=1)}

# The customer notification stage of each step.
STEP_STAGES = {
    'picked_up': 'ncm_picked_up',
    'in_transit': 'ncm_in_transit',
    'arrived': 'ncm_arrived',
    'out_for_delivery': 'ncm_out_for_delivery',
    'delivered': 'ncm_delivered',
    'returning': 'ncm_returning',
}

# Out for delivery, then one of these instead of "Delivered": the attempt failed. NCM shows it
# as the parcel arriving back at the branch, a hold or a return; it has no "failed" status.
FAILED_ATTEMPT_STATES = ('in_transit', 'exception', 'returning', 'returned')


def ncm_step(status, state):
    """The customer's step for an NCM status (and our stage for it), or None for statuses
    that don't move the parcel along (order created, rider sent for pickup, holds...)."""
    if state == 'picked_up':
        return 'picked_up'
    if state == 'in_transit':
        # "Dispatched" leaves the pickup branch, "Arrived" reaches the delivery branch.
        return 'arrived' if 'arriv' in (status or '').lower() else 'in_transit'
    if state in ('out_for_delivery', 'delivered'):
        return state
    if state in ('returning', 'returned'):
        return 'returning'
    return None


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    def _ncm_collect_at_branch(self):
        self.ensure_one()
        return self.carrier_id.ncm_delivery_type in ncm_const.COLLECT_AT_BRANCH_TYPES

    # Notifications -----------------------------------------------------------------------------

    def _ncm_set_current_status(self, status, date=None, **kwargs):
        old_state = self.ncm_state
        old_step = ncm_step(self.ncm_status, old_state)
        res = super()._ncm_set_current_status(status, date=date, **kwargs)
        if self.picking_type_code == 'outgoing' and self.sale_id:
            self._ncm_customer_notify(old_state, old_step)
        return res

    def _ncm_customer_notify(self, old_state, old_step):
        """Tell the customer the parcel moved on: one stage per new step, at most once each
        per parcel (Customer Notifications drops repeats)."""
        self.ensure_one()
        state = self.ncm_state
        step = ncm_step(self.ncm_status, state)
        if old_state == 'out_for_delivery' and state in FAILED_ATTEMPT_STATES:
            self._customer_notify('ncm_failed_attempt')
            if step != 'returning':
                return  # back at the branch: the failed attempt says it all
        if not step or step == old_step:
            return
        code = STEP_STAGES[step]
        if step == 'arrived' and self._ncm_collect_at_branch():
            code = 'ncm_ready_to_collect'
        self._customer_notify(code)

    # Tracking ----------------------------------------------------------------------------------

    def _ncm_customer_progress(self):
        """Where the parcel is, from NCM's status history: (current step or None, {step: date
        it was last reached}, failed attempts since, last NCM state)."""
        self.ensure_one()
        rows = self.ncm_status_ids.filtered(lambda r: r.ncm_order_id == self.ncm_order_id).sorted(lambda r: (r.date, r.id))
        events = [(row.date, row.status, row.ncm_state) for row in rows]
        # The order's own status can be ahead of its history.
        if self.ncm_status and (not events or events[-1][1] != self.ncm_status):
            events.append((self.ncm_status_date or fields.Datetime.now(), self.ncm_status, self.ncm_state))
        current, reached, failed, previous_state = None, {}, 0, None
        for date, status, state in events:
            step = ncm_step(status, state)
            if previous_state == 'out_for_delivery' and state in FAILED_ATTEMPT_STATES:
                failed += 1
            if step in RANK:
                current = step
                reached[step] = date
                if step == 'delivered':
                    failed = 0
            previous_state = state
        return current, reached, failed, self.ncm_state

    def _ncm_customer_steps(self, current=None, reached=None):
        """The NCM steps as the customer reads them, done up to `current`."""
        self.ensure_one()
        reached = reached or {}
        collect = self._ncm_collect_at_branch()
        branch = self.ncm_dest_branch_id
        branch_name = branch.name.title() if branch else False
        same_branch = branch and branch == self.ncm_from_branch_id
        cod = self.ncm_cod_amount if self.ncm_state not in ('delivered', 'returned', 'cancelled') else 0.0
        amount = self.company_id.currency_id.format(cod) if cod else False
        if not amount:
            cod_text = False
        elif collect:
            cod_text = _("To pay when you collect it: %s", amount)
        else:
            cod_text = _("To pay on delivery: %s", amount)
        labels = {
            'picked_up': _("Picked up by Nepal Can Move"),
            'in_transit': _("On the way to %s", branch_name) if branch_name else _("On the way"),
            'arrived': (
                (_("Ready to collect at the %s branch", branch_name) if branch_name else _("Ready to collect at the branch"))
                if collect else
                (_("Arrived at the %s branch", branch_name) if branch_name else _("Arrived at the delivery branch"))
            ),
            'out_for_delivery': _("Out for delivery"),
            'delivered': _("Collected") if collect else _("Delivered"),
        }
        details = {}
        if self.ncm_state == 'pickup':
            details['picked_up'] = _("A Nepal Can Move rider is coming to collect it.")
        if collect and branch:
            where = ', '.join(filter(None, [branch.address, branch.phone and _("phone %s", branch.phone)]))
            details['arrived'] = '. '.join(filter(None, [where, cod_text]))
        elif cod_text:
            details['out_for_delivery'] = cod_text
        steps = []
        current_rank = RANK.get(current, 0)
        for step in STEPS:
            if step == 'out_for_delivery' and collect:
                continue
            if step in ('in_transit', 'arrived') and same_branch and not collect and step not in reached:
                continue  # delivered from the branch it was picked up at: no trip between branches
            steps.append({
                'key': f'ncm_{step}',
                'label': labels[step],
                'done': RANK[step] <= current_rank,
                'date': reached.get(step, False) if RANK[step] <= current_rank else False,
                'detail': details.get(step, False),
            })
        return steps

    def _customer_tracking_courier_steps(self):
        self.ensure_one()
        if self.delivery_type != 'ncm':
            return super()._customer_tracking_courier_steps()
        if not self.ncm_order_id:
            return self._ncm_customer_steps(), None
        current, reached, failed, state = self._ncm_customer_progress()
        notice = None
        if state in ('returning', 'returned'):
            notice = _("This parcel is on its way back to us. We will contact you.")
        elif state == 'cancelled':
            notice = _("The courier booking for this parcel was cancelled. We will contact you.")
        elif failed or state == 'exception':
            notice = _("Nepal Can Move couldn't deliver your parcel on the last attempt. "
                       "They will try again: please keep your phone reachable.")
        return self._ncm_customer_steps(current, reached), notice
