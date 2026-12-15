"""Site-local capability gate for the optional Frappe Flow integration."""
import frappe
from packaging.version import Version, InvalidVersion
from importlib.util import find_spec


def flow_supported():
    try:
        if Version(frappe.__version__) < Version("16.6.0"):
            return False
        if not all(frappe.db.exists("DocType", name) for name in
                   ("Flow Agent", "Flow Model", "Flow Session")):
            return False
        return find_spec("frappe.flow.lib.session") is not None
    except (InvalidVersion, ImportError, AttributeError, ValueError):
        return False


def boot_session(bootinfo):
    bootinfo.clefincode_chat_flow_supported = flow_supported()


def sync_flow_profile_fields():
    """Restore native Link metadata only on sites that actually have Flow."""
    if not flow_supported():
        return
    from frappe.custom.doctype.property_setter.property_setter import make_property_setter
    for field, target in (("flow_agent", "Flow Agent"), ("flow_model", "Flow Model")):
        for prop, value, kind in (("options", target, "Text"),
                                  ("fieldtype", "Link", "Select"),
                                  ("hidden", "0", "Check")):
            make_property_setter("ClefinCode Chat Profile", field, prop, value, kind,
                                 validate_fields_for_doctype=False)
    make_property_setter("ClefinCode Chat Profile", "flow_model", "fetch_from",
                         "flow_agent.model", "Small Text", validate_fields_for_doctype=False)
    frappe.clear_cache(doctype="ClefinCode Chat Profile")


def before_migrate():
    # Remove only our Flow metadata overrides when migrating a site without Flow.
    # The underlying Data columns and any saved values are retained.
    if flow_supported():
        return
    for field in ("flow_agent", "flow_model"):
        frappe.db.delete("Property Setter", {"doc_type": "ClefinCode Chat Profile",
                         "field_name": field, "property": ["in", ["options", "fieldtype", "hidden", "fetch_from"]]})
    frappe.clear_cache(doctype="ClefinCode Chat Profile")
