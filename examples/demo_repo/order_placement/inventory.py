"""Simple in-memory inventory store."""


class Inventory:
    def __init__(self):
        self._stock = {}
        self._prices = {}

    def add_item(self, sku, quantity, unit_price):
        self._stock[sku] = self._stock.get(sku, 0) + quantity
        self._prices[sku] = unit_price

    def get_price(self, sku):
        return self._prices[sku]

    def get_stock(self, sku):
        return self._stock.get(sku, 0)

    def reserve(self, sku, quantity):
        available = self._stock.get(sku, 0)
        if available < quantity:
            raise ValueError(
                f"Insufficient stock for {sku}: have {available}, need {quantity}"
            )
        self._stock[sku] = available - quantity

    def release(self, sku, quantity):
        self._stock[sku] = self._stock.get(sku, 0) + quantity
