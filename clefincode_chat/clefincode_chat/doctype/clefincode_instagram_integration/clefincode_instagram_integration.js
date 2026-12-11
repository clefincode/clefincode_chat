// Copyright (c) 2024, ClefinCode L.L.C-FZ and contributors
// For license information, please see license.txt

frappe.ui.form.on('ClefinCode Instagram Integration', {
	refresh: function(frm) {
		if (!frappe.user.has_role("System Manager")) return;
		frm.add_custom_button(__("Refresh token now"), function() {
			frappe.call({
				method: "clefincode_chat.utils.instagram_token.refresh_instagram_token_now",
				freeze: true,
				callback: function(r) {
					frappe.show_alert({
						message: r.message ? __("Instagram token refreshed") : __("The token could not be renewed, see the Error Log"),
						indicator: r.message ? "green" : "red"
					});
					frm.reload_doc();
				}
			});
		});
	}
});
