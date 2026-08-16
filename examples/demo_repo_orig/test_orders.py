import pytest

from examples.demo_repo_orig.order_placement.inventory import Inventory
from examples.demo_repo_orig.order_placement.orders import calculate_line_total, process_order


@pytest.fixture
def inventory():
    inv = Inventory()
    inv.add_item("WIDGET", quantity=100, unit_price=10.0)
    return inv


def test_no_discount(inventory):
    total = calculate_line_total(inventory, "WIDGET", quantity=2, is_loyalty_member=False)
    assert total == 20.0


def test_bulk_discount_only(inventory):
    total = calculate_line_total(inventory, "WIDGET", quantity=5, is_loyalty_member=False)
    assert total == 45.0  # 5 * 10 * 0.90


def test_loyalty_discount_only(inventory):
    total = calculate_line_total(inventory, "WIDGET", quantity=2, is_loyalty_member=True)
    assert total == 19.0  # 2 * 10 * 0.95


def test_bulk_and_loyalty_stack(inventory):
    # Both discounts should stack multiplicatively: 10 * 5 * 0.90 * 0.95
    total = calculate_line_total(inventory, "WIDGET", quantity=5, is_loyalty_member=True)
    assert total == 42.75


def test_process_order_reserves_stock(inventory):
    process_order(inventory, "WIDGET", quantity=5, is_loyalty_member=True)
    assert inventory.get_stock("WIDGET") == 95


def test_process_order_insufficient_stock(inventory):
    with pytest.raises(ValueError):
        process_order(inventory, "WIDGET", quantity=1000, is_loyalty_member=False)
