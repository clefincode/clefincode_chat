// Copyright (c) 2023, ClefinCode and contributors
// Keep the Settings selectors aligned with Guest Support AI configuration.
frappe.ui.form.on("ClefinCode Chat Settings", {
    setup(frm) {
        frm.set_query("default_support_ai_bot", () => ({
            query: "clefincode_chat.api.api_1_4_1.support_ai.search_support_ai_bots",
        }));
        frm.set_query("default_support_ai_execution_user", () => ({
            filters: {
                enabled: 1,
                user_type: "System User",
            },
        }));
    },
});
