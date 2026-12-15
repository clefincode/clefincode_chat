// Copyright (c) 2023, ClefinCode and contributors
// For license information, please see license.txt

frappe.ui.form.on('ClefinCode Chat Profile', {
	flow_agent(frm) {
		if (!frappe.boot?.clefincode_chat_flow_supported) return;
		// Choosing a Flow Agent turns the profile into a Flow-backed AI bot.
		if (frm.doc.flow_agent) {
			frm.set_value('is_ai_bot', 1);
			if (!frm.doc.full_name) frm.set_value('full_name', frm.doc.flow_agent);
		}
	},
	refresh(frm) {
		if (!frappe.boot?.clefincode_chat_flow_supported) {
			frm.toggle_display(["flow_agent", "flow_model"], false);
			return;
		}
		if (frm.doc.is_ai_bot && frm.doc.flow_agent) {
			frm.dashboard.set_headline_alert(
				__('Flow-backed bot: only the user who added this bot can generate a response manually.'),
				'blue'
			);
		}
	}
});
