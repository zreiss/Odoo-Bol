/** @odoo-module */
import { Component, onMounted, onWillUnmount, useRef, useState } from "@odoo/owl";
import { NameAndSignature } from "@web/core/signature/name_and_signature";
import { registry } from "@web/core/registry";

export class DealerSignature extends Component {
    static template = "ehs_dealer_application.Signature";
    static components = { NameAndSignature };
    static props = { fieldName: String };

    setup() {
        this.root = useRef("root");
        this.state = useState({ error: "" });
        this.signature = useState({
            name: "", isSignatureEmpty: true, getSignatureImage: () => "",
            resetSignature: () => {},
        });
        this.onSubmit = (event) => {
            if (this.signature.isSignatureEmpty) {
                event.preventDefault();
                event.stopImmediatePropagation();
                this.state.error = "Please draw your signature before submitting.";
                this.root.el.scrollIntoView({ block: "center" });
            } else {
                this.state.error = "";
                this.root.el.querySelector("input[type=hidden]").value =
                    this.signature.getSignatureImage().split(",")[1] || "";
            }
        };
        onMounted(() => {
            this.form = this.root.el.closest("form");
            this.form.addEventListener("submit", this.onSubmit, true);
        });
        onWillUnmount(() => this.form?.removeEventListener("submit", this.onSubmit, true));
    }
}
registry.category("public_components").add("ehs_dealer_application.Signature", DealerSignature);
