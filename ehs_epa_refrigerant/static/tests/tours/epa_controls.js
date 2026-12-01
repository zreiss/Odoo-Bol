/** @odoo-module */
import { registry } from "@web/core/registry";

registry.category("web_tour.tours").add("ehs_epa_controls", {
    steps: () => [
        { trigger: '.o_form_view' },
        { trigger: '.o_field_widget[name="epa_status"]:contains("verified EPA 608")' },
        { trigger: 'button[name="action_confirm"]', run: 'click' },
        { trigger: '.o_dialog .modal-body:contains("verified EPA 608")' },
        { trigger: '.o_dialog .modal-footer button', run: 'click' },
        { trigger: '.o_form_view .o_statusbar_status button[data-value="draft"], .o_form_view .o_statusbar_status .o_arrow_button_current:contains("Quotation")' },
    ],
});
registry.category("web_tour.tours").add("ehs_epa_export", {
    steps: () => [
        { trigger: '.o_form_view .o_field_widget[name="date_from"]' },
        { trigger: '.o_field_widget[name="export_format"] input[value="xlsx"]', run: 'click' },
        { trigger: 'button[name="action_export"]', run: 'click' },
        { trigger: '.o_form_view .o_field_widget[name="date_from"]' },
    ],
});
