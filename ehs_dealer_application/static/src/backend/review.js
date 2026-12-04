/** @odoo-module */
import { Component, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

export class DealerReview extends Component {
    static template = "ehs_dealer_application.Review";
    static props = { record: Object, readonly: { type: Boolean, optional: true } };

    setup() {
        this.orm = useService("orm");
        this.state = useState({ busy: false, error: "", note: "" });
    }

    async decide(decision) {
        if (this.state.busy) { return; }
        if (decision === "rejected" && !this.state.note.trim()) {
            this.state.error = "Enter a reason before rejecting the application.";
            return;
        }
        this.state.busy = true;
        this.state.error = "";
        try {
            await this.orm.call("ehs.dealer.application", "action_review",
                [[this.props.record.resId], decision, this.state.note]);
            await this.props.record.load();
        } catch (error) {
            this.state.error = error.data?.message || error.message || "Could not record the decision. Try again.";
        } finally {
            this.state.busy = false;
        }
    }
}
registry.category("view_widgets").add("ehs_dealer_review", { component: DealerReview });
