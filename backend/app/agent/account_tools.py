"""Customer actions for Genie, run through the REST API with the customer's own token.

This list is the whole allowlist: nothing here can edit restaurants, dishes or prices.
These are agent-only tools, so the public MCP server keeps exactly its eight tools.
"""
from types import SimpleNamespace
from urllib.parse import quote, urljoin

from app.services.safety import normalize_allergen

TEXT = {"type": "string", "maxLength": 500}
MONEY = {"type": "number", "exclusiveMinimum": 0}
ADDRESS = {name: TEXT for name in (
    "label", "recipient_name", "phone_number", "address_line_1", "address_line_2", "area",
    "city", "state", "postal_code", "delivery_instructions")} | {"is_default": {"type": "boolean"}}
REQUIRED = ["label", "recipient_name", "phone_number", "address_line_1", "city", "state",
            "postal_code"]


def _tool(name: str, description: str, properties: dict | None = None,
          required: list[str] | None = None) -> SimpleNamespace:
    return SimpleNamespace(name=name, description=description, input_schema={
        "type": "object", "properties": properties or {}, "required": required or []})


ACCOUNT_TOOLS = {t.name: t for t in (
    _tool("get_account", "Read the customer's profile and saved addresses with their IDs."),
    _tool("list_orders", "List the customer's recent orders with their IDs and statuses."),
    _tool("set_cart_quantity", "Set the quantity of a dish in the cart. 0 removes it.",
          {"dish_id": TEXT, "quantity": {"type": "integer", "minimum": 0, "maximum": 99}},
          ["dish_id", "quantity"]),
    _tool("clear_cart", "Remove everything from the cart."),
    _tool("set_order_budget", "Change the budget for the current cart only.",
          {"budget": MONEY}, ["budget"]),
    _tool("update_profile", "Change diet, the full list of allergens, or the usual budget.",
          {"diet": {"enum": ["veg", "jain", "eggetarian", "nonveg"]},
           "allergens": {"type": "array", "items": TEXT}, "default_budget": MONEY}),
    _tool("add_address", "Save a new delivery address.", ADDRESS, REQUIRED),
    _tool("update_address", "Edit a saved address or make it the default.",
          {"address_id": TEXT} | ADDRESS, ["address_id"]),
    _tool("delete_address", "Delete a saved address.", {"address_id": TEXT}, ["address_id"]),
)}

# A change runs only if the customer's own recent messages mention it.
WORDS = {
    "set_cart_quantity": ("remove", "delete", "change", "replace", "reduce", "make", "set",
                          "less", "more", "only", "instead", "quantity", "want", "wnt", "item",
                          "iteam"),
    "clear_cart": ("clear", "empty", "remove", "delete", "replace"),
    "set_order_budget": ("budget", "limit", "pay"),
    "update_profile": ("diet", "veg", "jain", "egg", "allerg", "budget", "limit"),
    "add_address": ("address",),
    "update_address": ("address",),
    "delete_address": ("address",),
}


STRICTNESS = {"nonveg": 0, "eggetarian": 1, "veg": 2, "jain": 3}


def only_tightens(current: dict[str, object], change: dict[str, object]) -> bool:
    """Chat may add restrictions. Relaxing them is done on the account page."""
    if "allergens" in change:
        def names(values: object) -> set[str] | None:
            if not isinstance(values, list) or any(not isinstance(value, str) for value in values):
                return None
            return {name for value in values for name in normalize_allergen(value)}

        current_names = names(current.get("allergens", []))
        requested_names = names(change["allergens"])
        if (current_names is None or requested_names is None
                or not current_names <= requested_names):
            return False
    if "diet" in change:
        requested_diet = change["diet"]
        current_diet = current.get("diet")
        if current_diet is None:
            return isinstance(requested_diet, str) and requested_diet in STRICTNESS
        if (not isinstance(current_diet, str) or not isinstance(requested_diet, str)
                or current_diet not in STRICTNESS or requested_diet not in STRICTNESS):
            return False
        return STRICTNESS[requested_diet] >= STRICTNESS[current_diet]
    return True


def allowed(name: str, history: list[dict], message: str) -> bool:
    said = [m.get("content") or "" for m in history if m.get("role") == "user"]
    recent = " ".join([*said[-3:], message]).lower()
    return name not in WORDS or any(word in recent for word in WORDS[name])


async def run_account_tool(http, mcp_url: str, name: str, args: dict) -> tuple[dict, bool]:
    body = dict(args)
    if name == "get_account":
        method, path, body = "GET", "profile", None
    elif name == "list_orders":
        method, path, body = "GET", "orders?page_size=5", None
    elif name == "clear_cart":
        method, path, body = "DELETE", "cart", None
    elif name == "set_cart_quantity":
        path = "cart/items/" + quote(body.pop("dish_id"), safe="")
        method = "PATCH" if body["quantity"] else "DELETE"
        body = body if body["quantity"] else None
    elif name == "set_order_budget":
        method, path = "PUT", "cart/budget"
    elif name == "update_profile":
        method, path = "PATCH", "profile"
    elif name == "add_address":
        method, path = "POST", "addresses"
    else:
        path = "addresses/" + quote(body.pop("address_id"), safe="")
        method = "PATCH" if name == "update_address" else "DELETE"
        body = body if name == "update_address" else None
    if name == "update_profile":
        current = await http.get(urljoin(mcp_url, "/api/profile"))
        current.raise_for_status()
        if not only_tightens(current.json(), body):
            return {"error": {"code": "REJECTED", "message":
                    "Remove allergies or relax your diet on the account page"}}, True
    response = await http.request(method, urljoin(mcp_url, "/api/" + path), json=body)
    data = response.json() if response.content else {}
    if response.is_success:
        return data or {"ok": True}, False
    return {"error": {"code": "REQUEST_FAILED", "message": str(data.get("detail"))}}, True
