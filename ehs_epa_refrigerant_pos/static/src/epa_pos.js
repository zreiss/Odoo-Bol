/** @odoo-module */
import { patch } from "@web/core/utils/patch";
import { AlertDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { _t } from "@web/core/l10n/translation";
import OrderPaymentValidation from "@point_of_sale/app/utils/order_payment_validation";
import { PaymentScreen } from "@point_of_sale/app/screens/payment_screen/payment_screen";

function blocked(order) {
    return order.getOrderlines().some((line) => line.getQuantity() > 0 && line.getProduct().epa_pos_restricted !== false);
}
function warn(pos) {
    pos.dialog.add(AlertDialog, {
        title: _t("Use Sales for refrigerant"),
        body: _t("Refrigerant requires a Sales order with a verified EPA account. If this is an ordinary product, refresh this Point of Sale session before taking payment."),
    });
}
patch(OrderPaymentValidation.prototype, {
    async isOrderValid(isForceValidate) {
        if (blocked(this.order)) { warn(this.pos); return false; }
        return super.isOrderValid(isForceValidate);
    },
});
patch(PaymentScreen.prototype, {
    async addNewPaymentLine(paymentMethod) {
        if (blocked(this.currentOrder)) { warn(this.pos); return false; }
        return super.addNewPaymentLine(paymentMethod);
    },
    async sendPaymentRequest(line) {
        if (blocked(this.currentOrder)) { warn(this.pos); return false; }
        return super.sendPaymentRequest(line);
    },
});
