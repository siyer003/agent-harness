"""Order processing with bulk and loyalty discounts."""

from examples.demo_repo_orig.order_placement.inventory import Inventory

BULK_THRESHOLD = 5
BULK_DISCOUNT = 0.10
LOYALTY_DISCOUNT = 0.05


def calculate_line_total(inventory: Inventory, sku: str, quantity: int, is_loyalty_member: bool) -> float:
    """Calculate the total price for a line item.

    Bulk discount (10%) applies when quantity >= BULK_THRESHOLD.
    Loyalty discount (5%) applies when the customer is a loyalty member.
    The two discounts are intended to stack multiplicatively: bulk discount
    applied first, then loyalty discount applied to the discounted price.
    """
    unit_price = inventory.get_price(sku)
    subtotal = unit_price * quantity

    discount_multiplier = 1.0
    if quantity >= BULK_THRESHOLD:
        discount_multiplier -= BULK_DISCOUNT

    if is_loyalty_member:
        discount_multiplier = 1.0 - LOYALTY_DISCOUNT

    return round(subtotal * discount_multiplier, 2)


def process_order(inventory: Inventory, sku: str, quantity: int, is_loyalty_member: bool = False) -> dict:
    """Reserve stock and compute the order total for a single line item."""
    inventory.reserve(sku, quantity)
    total = calculate_line_total(inventory, sku, quantity, is_loyalty_member)
    return {"sku": sku, "quantity": quantity, "total": total}
