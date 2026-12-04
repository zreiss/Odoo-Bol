/** @odoo-module */
import { registry } from "@web/core/registry";

registry.category("web_tour.tours").add("ehs_dealer_application_public", {
    steps: () => [
        { trigger: '#ehs-dealer-form input[name="name"]', run: "edit Tour Dealer" },
        { trigger: '#ehs-dealer-form input[name="trucks"]', run: "edit 4" },
        { trigger: '#ehs-dealer-form input[name="technicians"]', run: "edit 7" },
        { trigger: '#application_signature canvas', run() {
            const form = document.querySelector('#ehs-dealer-form');
            if (form.querySelector('[name="ssn"]') || form.innerText.includes('Social Security')) {
                throw new Error('SSN must not be collected');
            }
            if (form.querySelector('option[value="export"]') || !form.querySelector('option[value="hvac_contractor"]')) {
                throw new Error('Business type options are incorrect');
            }
            const epa = [...form.querySelectorAll('input,select')].map(el => el.name);
            if (epa.indexOf('epa_type') !== epa.indexOf('epa_certified') + 1) {
                throw new Error('EPA Type must follow EPA certified');
            }
        } },
        { trigger: '#guarantee_signature canvas', async run() {
            const form = document.querySelector('#ehs-dealer-form');
            for (const el of form.querySelectorAll('[required]')) {
                if (el.type === 'checkbox') { el.checked = true; }
                else if (el.tagName === 'SELECT') { el.selectedIndex = 1; }
                else if (el.type === 'date') { el.value = '2026-01-01'; }
                else if (el.type === 'email') { el.value = 'tour@example.com'; }
                else if (el.type === 'number') { el.value = '4'; }
                else { el.value = 'Tour answer'; }
                el.dispatchEvent(new Event('change', { bubbles: true }));
            }
            form.querySelector('[name="name"]').value = 'Browser Tour Dealer';
            form.querySelector('[name="epa_certified"]').value = 'no';
            form.querySelector('[name="bankrupt"]').value = 'no';
            // Exercise missing-signature feedback before completing both native pads.
            form.requestSubmit();
            await new Promise(resolve => setTimeout(resolve, 100));
            if (!form.querySelector('.ehs-signature [role="alert"]')) {
                throw new Error('Missing signature must show feedback');
            }
            for (const canvas of form.querySelectorAll('.ehs-signature canvas')) {
                canvas.scrollIntoView({ block: 'center' });
                const rect = canvas.getBoundingClientRect();
                const emit = (type, x, y, buttons) => canvas.dispatchEvent(new PointerEvent(type, {
                    bubbles: true, cancelable: true, isPrimary: true, pointerId: 1,
                    pointerType: 'mouse', button: 0, buttons,
                    clientX: rect.left + x, clientY: rect.top + y,
                }));
                emit('pointerdown', 20, 35, 1);
                emit('pointermove', 80, 65, 1);
                emit('pointermove', 140, 30, 1);
                emit('pointerup', 170, 60, 0);
            }
            await new Promise(resolve => setTimeout(resolve, 100));
        } },
        { trigger: '#ehs-dealer-form button[type="submit"]', run: 'click', expectUnloadPage: true },
        { trigger: 'h1:contains("Application received")' },
    ],
});

registry.category("web_tour.tours").add("ehs_dealer_application_review", {
    steps: () => [
        { trigger: '.ehs-reject', run: 'click' },
        { trigger: '.ehs-review [role="alert"]:contains("Enter a reason")' },
        { trigger: '#ehs-review-note', run: 'edit Documents reviewed' },
        { trigger: '.ehs-approve', run: 'click' },
        { trigger: '.o_field_widget[name="state"] button[data-value="approved"].o_arrow_button_current' },
        { trigger: '.o_breadcrumb a', run: 'click' },
        { trigger: '.o_list_view' },
    ],
});
