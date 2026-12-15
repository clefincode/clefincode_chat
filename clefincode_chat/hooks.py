from . import __version__ as app_version
from frappe import __version__ as frappe_version

app_name = "clefincode_chat"
app_title = "ClefinCode Chat"
app_publisher = "ClefinCode L.L.C-FZ"
app_description = """ERPNext & Frappe Business Chat: A self-hosted communication solution."""
app_email = "info@clefincode.com"
app_license = "GNU General Public License (v3)"
guest_title = app_title
is_frappe_above_v13 = int(frappe_version.split('.')[0]) > 13

# Includes in <head>
# ------------------

# include js, css files in header of desk.html
# app_include_css = "/assets/clefincode_chat/css/clefincode_chat.css"
# app_include_js = "/assets/clefincode_chat/js/clefincode_chat.js"

# include js, css files in header of web template
web_include_css = ['clefincode_chat.bundle.css'] if is_frappe_above_v13 else [
    '/assets/css/clefincode_chat.css']

web_include_js = ['clefincode_chat.bundle.js'] if is_frappe_above_v13 else [
    '/assets/js/clefincode_chat.js']

# include js, css files in header of desk.html
app_include_css = ['clefincode_chat.bundle.css'] if is_frappe_above_v13 else [
    '/assets/css/clefincode_chat.css']

app_include_js = [
    "clefincode_chat.bundle.js",
    "override.bundle.js",
   "/assets/clefincode_chat/js/recording_context_menu.js",
] if is_frappe_above_v13 else [
    "/assets/clefincode_chat/js/clefincode_chat.js",

    "/assets/clefincode_chat/js/override.js",
]

# web_include_css = "/assets/clefincode_chat/css/clefincode_chat.css"
# web_include_js = "/assets/clefincode_chat/js/clefincode_chat.js"

# include custom scss in every website theme (without file extension ".scss")
# website_theme_scss = "clefincode_chat/public/scss/website"

# include js, css files in header of web form
# webform_include_js = {"doctype": "public/js/doctype.js"}
# webform_include_css = {"doctype": "public/css/doctype.css"}

# include js in page
# page_js = {"page" : "public/js/file.js"}
page_js ={"chat-portal" : "public/js/chat_portal/chat_portal.js"}

# include js in doctype views
# doctype_js = {"doctype" : "public/js/doctype.js"}
# doctype_list_js = {"doctype" : "public/js/doctype_list.js"}
# doctype_tree_js = {"doctype" : "public/js/doctype_tree.js"}
# doctype_calendar_js = {"doctype" : "public/js/doctype_calendar.js"}

# Home Pages
# ----------

# application home page (will override Website Settings)
# home_page = "login"

# website user home page (by Role)
# role_home_page = {
#	"Role": "home_page"
# }

# Generators
# ----------

# automatically create page for each record of this doctype
# website_generators = ["Web Page"]

# Jinja
# ----------

# add methods and filters to jinja environment
# jinja = {
#	"methods": "clefincode_chat.utils.jinja_methods",
#	"filters": "clefincode_chat.utils.jinja_filters"
# }

# Installation
# ------------

# before_install = "clefincode_chat.install.before_install"
after_install = "clefincode_chat.setup.install.after_install"
after_migrate  = "clefincode_chat.setup.after_migrate.after_migrate"
# Uninstallation
# ------------

# before_uninstall = "clefincode_chat.uninstall.before_uninstall"
# after_uninstall = "clefincode_chat.uninstall.after_uninstall"

# Desk Notifications
# ------------------
# See frappe.core.notifications.get_notification_config

# notification_config = "clefincode_chat.notifications.get_notification_config"

# Permissions
# -----------
# Permissions evaluated in scripted ways

# permission_query_conditions = {
#	"Event": "frappe.desk.doctype.event.event.get_permission_query_conditions",
# }
#
# has_permission = {
#	"Event": "frappe.desk.doctype.event.event.has_permission",
# }

# DocType Class
# ---------------
# Override standard doctype classes

# override_doctype_class = {
#	"ToDo": "custom_app.overrides.CustomToDo"
# }

# Document Events
# ---------------
# Hook on document methods and events

# doc_events = {
#	"*": {
#		"on_update": "method",
#		"on_cancel": "method",
#		"on_trash": "method"
#	}
# }

doc_events = {
    "File": {
        
        "before_save": "clefincode_chat.utils.utils.save_original_filename"
    },
    "Contact": {
        "after_insert": [
            "clefincode_chat.api.api_1_3_1.api.sync_with_chat_profile",
            "clefincode_chat.api.api_1_3_1.api.auto_fill_contact_platform"
        ],
        "on_update": [
            "clefincode_chat.api.api_1_3_1.api.sync_with_chat_profile",
        ],
        "on_trash": "clefincode_chat.utils.deleted_accounts.on_contact_trash",
    },
    
    "Supplier": {
        "on_trash": "clefincode_chat.utils.deleted_accounts.on_party_trash",
    },
    "Customer": {
        "on_trash": "clefincode_chat.utils.deleted_accounts.on_party_trash",
    },
    "Notification Log": {
    "after_insert": [
        "clefincode_chat.api.api_1_3_1.api.after_insert_notification"
    ]},
     "*": {
        "before_insert": "clefincode_chat.utils.whatsapp_notification.run_server_script_for_doc_event",
        "after_insert": "clefincode_chat.utils.whatsapp_notification.run_server_script_for_doc_event",
        "before_validate": "clefincode_chat.utils.whatsapp_notification.run_server_script_for_doc_event",
        "validate": "clefincode_chat.utils.whatsapp_notification.run_server_script_for_doc_event",
        "before_save": "clefincode_chat.utils.whatsapp_notification.capture_old_snapshot",
        "after_save": "clefincode_chat.utils.whatsapp_notification.run_server_script_for_doc_event",

        "on_update": "clefincode_chat.utils.whatsapp_notification.run_server_script_for_doc_event",
        "on_update_after_submit": "clefincode_chat.utils.whatsapp_notification.run_server_script_for_doc_event",

        "on_change": "clefincode_chat.utils.whatsapp_notification.run_server_script_for_doc_event",

        "before_submit": "clefincode_chat.utils.whatsapp_notification.capture_old_snapshot",
        "on_submit":"clefincode_chat.utils.whatsapp_notification.run_server_script_for_doc_event",
        "before_cancel": "clefincode_chat.utils.whatsapp_notification.run_server_script_for_doc_event",
        "on_cancel": "clefincode_chat.utils.whatsapp_notification.run_server_script_for_doc_event",

        "on_trash": "clefincode_chat.utils.whatsapp_notification.run_server_script_for_doc_event",
        "after_delete": "clefincode_chat.utils.whatsapp_notification.run_server_script_for_doc_event",
        "before_update_after_submit": "clefincode_chat.utils.whatsapp_notification.capture_old_snapshot",
    }

}



# Scheduled Tasks
# ---------------

scheduler_events = {
	# "all": [
	# 	"clefincode_chat.utils.utils.check_twilio_template_status"
	# ],
#	"daily": [
#		"clefincode_chat.tasks.daily"
#	],
    "hourly": [
		"clefincode_chat.utils.utils.check_twilio_template_status"
	]
#	"weekly": [
#		"clefincode_chat.tasks.weekly"
#	],
#	"monthly": [
#		"clefincode_chat.tasks.monthly"
#	],
 
}

# Testing
# -------

# before_tests = "clefincode_chat.install.before_tests"

# Overriding Methods
# ------------------------------
override_whitelisted_methods = {
        "frappe.desk.form.load.getdoc": "clefincode_chat.desk.custom_load.getdoc",
        "frappe.desk.form.load.get_docinfo": "clefincode_chat.desk.custom_load.get_docinfo",
        "whatsapp_twillio": "clefincode_chat.webhook.whatsapp_twillio_webhook"

    }
#
# override_whitelisted_methods = {
#	"frappe.desk.doctype.event.event.get_events": "clefincode_chat.event.get_events"
# }
#
# each overriding function accepts a `data` argument;
# generated from the base implementation of the doctype dashboard,
# along with any modifications made in other Frappe apps
# override_doctype_dashboards = {
#	"Task": "clefincode_chat.task.get_dashboard_data"
# }

# exempt linked doctypes from being automatically cancelled
#
# auto_cancel_exempted_doctypes = ["Auto Repeat"]

# Ignore links to specified DocTypes when deleting documents
# -----------------------------------------------------------

# ignore_links_on_delete = ["Communication", "ToDo"]


# User Data Protection
# --------------------

# user_data_fields = [
#	{
#		"doctype": "{doctype_1}",
#		"filter_by": "{filter_by}",
#		"redact_fields": ["{field_1}", "{field_2}"],
#		"partial": 1,
#	},
#	{
#		"doctype": "{doctype_2}",
#		"filter_by": "{filter_by}",
#		"partial": 1,
#	},
#	{
#		"doctype": "{doctype_3}",
#		"strict": False,
#	},
#	{
#		"doctype": "{doctype_4}"
#	}
# ]

# Authentication and authorization
# --------------------------------

# auth_hooks = [
#	"clefincode_chat.auth.validate"
# ]

sounds = [
    {'name': 'chat-notification', 'src': '/assets/clefincode_chat/sounds/new-chat-notification.mp3', 'volume': 0.01},
    {'name': 'chat-message-send', 'src': '/assets/clefincode_chat/sounds/chat-message-send.mp3', 'volume': 0.2},
    {'name': 'chat-message-receive', 'src': '/assets/clefincode_chat/sounds/chat-message-receive.mp3', 'volume': 0.5}
]


webhooks = [
    {"from_route": "/telegram/webhook", "to_method": "clefincode_chat.webhook.telegram_webhook"}
]
fixtures = [
    {
        "dt": "Desktop Icon",
        "filters": [
            ["name", "in", ["ClefinChat"]]
        ]
    }
]
extend_bootinfo = "clefincode_chat.utils.flow_compat.boot_session"
before_migrate = "clefincode_chat.utils.flow_compat.before_migrate"
