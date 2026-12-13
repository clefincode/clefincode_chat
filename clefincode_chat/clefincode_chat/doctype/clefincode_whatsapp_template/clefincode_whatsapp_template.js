// Copyright (c) 2024, ClefinCode L.L.C-FZ and contributors
// For license information, please see license.txt

frappe.ui.form.on('ClefinCode WhatsApp Template', {
	refresh: function(frm) {
		if (frm.doc.docstatus === 1 && frm.doc.whatsapp_business_account_id) {
			frm.add_custom_button(__('Sync status'), function() {
				frappe.call({
					method: 'clefincode_chat.utils.meta_template.sync_template_status',
					args: { template: frm.doc.name },
					freeze: true,
					callback: function() { frm.reload_doc(); }
				});
			});
		}
	}
});
